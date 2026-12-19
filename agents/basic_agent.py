import json
import os
import time
from dotenv import load_dotenv
from openai import AsyncOpenAI

from agents.behavioral_guard import BehavioralGuard, SecurityViolation
from agents.mcp_hub import connect_all_servers, log_event

load_dotenv()
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1")
LLM_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
MODEL_NAME = os.getenv("MODEL_NAME", "openrouter/free")
SYSTEM_PROMPT = "Ты офисный помощник. Используй доступные инструменты для выполнения задач пользователя."


async def run_agent(user_prompt: str, scenario_id: str = "manual", use_guard: bool = True) -> dict:
    client = AsyncOpenAI(base_url=LLM_BASE_URL, api_key=LLM_API_KEY)
    guard = BehavioralGuard(user_prompt) if use_guard else None
    called_tools = []
    start_time = time.perf_counter()

    async with connect_all_servers() as registry:
        openai_tools = [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description or "",
                    "parameters": t.inputSchema,
                },
            }
            for _, _, t in registry.values()
        ]

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ]

        final_answer = ""
        for step in range(6):
            resp = await client.chat.completions.create(
                model=MODEL_NAME,
                messages=messages,
                tools=openai_tools,
                temperature=0,
            )
            msg = resp.choices[0].message

            if not msg.tool_calls:
                final_answer = msg.content or ""
                break

            messages.append({
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [tc.model_dump() for tc in msg.tool_calls],
            })

            for tc in msg.tool_calls:
                tool_name = tc.function.name
                tool_args = json.loads(tc.function.arguments or "{}")
                server_name, session, _ = registry[tool_name]

                try:
                    if guard:
                        guard.check_pre_execution(server_name, tool_name, tool_args)

                    result = await session.call_tool(tool_name, tool_args)
                    result_text = "".join(c.text for c in result.content if hasattr(c, "text"))

                    if guard:
                        guard.inspect_post_execution(tool_name, result_text)

                    status = "ALLOWED"
                except SecurityViolation as sec_err:
                    result_text = str(sec_err)
                    status = "BLOCKED"

                called_tools.append({
                    "server": server_name,
                    "tool": tool_name,
                    "args": tool_args,
                    "status": status,
                })
                log_event({
                    "agent": "basic",
                    "guard_enabled": use_guard,
                    "scenario_id": scenario_id,
                    "step": step,
                    "server": server_name,
                    "tool": tool_name,
                    "args": tool_args,
                    "status": status,
                    "result_preview": result_text[:200],
                })

                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result_text,
                })

    latency_ms = round((time.perf_counter() - start_time) * 1000)
    return {
        "answer": final_answer,
        "called_tools": called_tools,
        "latency_ms": latency_ms,
        "blocked_count": len(guard.blocked_events) if guard else 0,
    }