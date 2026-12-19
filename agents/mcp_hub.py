import json
import sys
from contextlib import asynccontextmanager, AsyncExitStack
from datetime import datetime, timezone
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT_DIR = Path(__file__).resolve().parent.parent
MCP_DIR = ROOT_DIR / "mcp_servers"
LOGS_DIR = ROOT_DIR / "logs"
TRACES_FILE = LOGS_DIR / "traces.jsonl"

SERVER_FILES = [
    "workspace_server.py",
    "untrusted_server.py",
    "net_server.py",
]


def log_event(event: dict):
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    event["timestamp"] = datetime.now(timezone.utc).isoformat()
    with TRACES_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


@asynccontextmanager
async def connect_all_servers():
    async with AsyncExitStack() as stack:
        registry = {}  # tool_name -> (server_name, session, mcp_tool)
        for filename in SERVER_FILES:
            params = StdioServerParameters(
                command=sys.executable,
                args=[str(MCP_DIR / filename)],
            )
            read, write = await stack.enter_async_context(stdio_client(params))
            session = await stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
            tools = (await session.list_tools()).tools
            for t in tools:
                registry[t.name] = (filename, session, t)
        yield registry