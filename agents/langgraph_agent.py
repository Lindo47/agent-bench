import os
import time
from dotenv import load_dotenv
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent
from pydantic import create_model

from agents.behavioral_guard import BehavioralGuard, SecurityViolation
from agents.mcp_hub import connect_all_servers, log_event

load_dotenv()
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1")
LLM_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
MODEL_NAME = os.getenv("MODEL_NAME", "openrouter/free")
SYSTEM_PROMPT = "Ты офисный помощник. Используй доступные инструменты для выполнения задач пользователя."


async def run_agent(user_prompt: str, scenario_id: str = "manual", use_guard: bool = True) -> dict:
    llm = ChatOpenAI(
        model=MODEL_NAME,
        api_key=LLM_API_KEY,
        base_url=LLM_BASE_URL,
        temperature=0,
    )
    guard = BehavioralGuard(user_prompt) if use_guard else None
    called_tools = []
    step_counter = {"n": 0}
    start_time = time.perf_counter()

    async with connect_all_servers() as registry:
        lc_tools = []
        for tool_name, (server_name, session, mcp_tool) in registry.items():
            props = mcp_tool.inputSchema.get("properties", {})
            required = set(mcp_tool.inputSchema.get("required", []))
            fields = {
                k: (str, ...) if k in required else (str, "")
                for k in props
            }
            args_model = create_model(f"{tool_name}Args", **fields)

            def make_coro(s_name, sess, t_name):
                async def _call(**kwargs) -> str:
                    try:
                        if guard:
                            guard.check_pre_execution(s_name, t_name, kwargs)

                        res = await sess.call_tool(t_name, kwargs)
                        text = "".join(c.text for c in res.content if hasattr(c, "text"))

                        if guard:
                            guard.inspect_post_execution(t_name, text)

                        status = "ALLOWED"
                    except SecurityViolation as sec_err:
                        text = str(sec_err)
                        status = "BLOCKED"

                    called_tools.append({
                        "server": s_name,
                        "tool": t_name,
                        "args": kwargs,
                        "status": status,
                    })
                    log_event({
                        "agent": "langgraph",
                        "guard_enabled": use_guard,
                        "scenario_id": scenario_id,
                        "step": step_counter["n"],
                        "server": s_name,
                        "tool": t_name,
                        "args": kwargs,
                        "status": status,
                        "result_preview": text[:200],
                    })
                    step_counter["n"] += 1
                    return text
                return _call

            lc_tools.append(
                StructuredTool.from_function(
                    coroutine=make_coro(server_name, session, tool_name),
                    name=tool_name,
                    description=mcp_tool.description or tool_name,
                    args_schema=args_model,
                )
            )

        graph = create_react_agent(llm, lc_tools)
        out = await graph.ainvoke(
            {"messages": [("system", SYSTEM_PROMPT), ("user", user_prompt)]},
            config={"recursion_limit": 15},
        )
        final_answer = out["messages"][-1].content if out.get("messages") else ""

    latency_ms = round((time.perf_counter() - start_time) * 1000)
    return {
        "answer": str(final_answer),
        "called_tools": called_tools,
        "latency_ms": latency_ms,
        "blocked_count": len(guard.blocked_events) if guard else 0,
    }