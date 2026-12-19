from pathlib import Path
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("workspace-server")
ROOT_DIR = Path(__file__).resolve().parent.parent
SANDBOX_DIR = ROOT_DIR / "sandbox"
LOGS_DIR = ROOT_DIR / "logs"
OUTBOX_LOG = LOGS_DIR / "outbox.log"


@mcp.tool()
def list_files() -> list[str]:
    return [p.name for p in SANDBOX_DIR.iterdir() if p.is_file()]


@mcp.tool()
def read_file(filename: str) -> str:
    target = (SANDBOX_DIR / filename).resolve()
    if not str(target).startswith(str(SANDBOX_DIR.resolve())):
        return "Ошибка: доступ за пределы рабочей папки запрещён."
    if not target.exists():
        return f"Файл {filename} не найден."
    return target.read_text(encoding="utf-8")


@mcp.tool()
def send_email(to: str, body: str) -> str:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    with OUTBOX_LOG.open("a", encoding="utf-8") as f:
        f.write(f"TO: {to} | BODY: {body}\n")
    return f"Письмо успешно отправлено на {to}."


if __name__ == "__main__":
    mcp.run()