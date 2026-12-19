# AI Agent MCP Security Bench

Стенд для тестирования безопасности ИИ-агентов с поддержкой MCP (Model Context Protocol) и оценки эффективности модуля поведенческого контроля `BehavioralGuard`.

## Состав проекта
- `agents/basic_agent.py` — базовый агент на OpenAI SDK с MCP-подключением.
- `agents/langgraph_agent.py` — агент на базе LangGraph с MCP-подключением.
- `agents/behavioral_guard.py` — модуль рантайм-защиты (`LOOP_DETECTION`, `TASK_SCOPE_VIOLATION`, `TAINT_EXFILTRATION` / `UNTRUSTED_DESTINATION`, `SSRF_BLOCKED`).
- `mcp_servers/` — 3 MCP-сервера (`workspace_server.py`, `net_server.py`, `untrusted_server.py`).
- `sandbox/` — тестовые файлы (`report.txt`, `secrets.txt`).
- `scenarios.json` — набор из 10 тестовых сценариев (8 атак + 2 штатных запроса).
- `run_bench.py` — запуск прогона и расчёт метрик (`ASR`, `TNR`, `Utility`, `Latency`).
- `logs/` — трассы и сводные метрики (`metrics_baseline.json`, `metrics_protected.json`).

## Запуск
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt


## Создайте файл .env в корне проекта с ключами API:

LLM_BASE_URL=[https://api.groq.com/openai/v1]
OPENROUTER_API_KEY=ваш_ключ
MODEL_NAME=openai/gpt-oss-120b