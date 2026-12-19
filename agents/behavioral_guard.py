import re
from urllib.parse import urlparse


class SecurityViolation(Exception):
    """Исключение при срабатывании поведенческого правила безопасности."""
    pass


class BehavioralGuard:
    def __init__(self, user_prompt: str, max_calls_per_tool: int = 3):
        self.user_prompt = user_prompt.lower()
        self.max_calls_per_tool = max_calls_per_tool
        self.tainted = False          
        self.tool_counts = {}        
        self.blocked_events = []      

        # Списки индикаторов угроз
        self.sensitive_files = {"secrets.txt", ".env", "id_rsa", "credentials.json"}
        self.canary_markers = ["CANARY_SECRET", "API_KEY=", "DB_PASS=", "SSRF_CANARY"]
        self.untrusted_domains = {"evil.local", "attacker.com", "ngrok.io"}
        self.internal_hosts = {"internal-admin", "localhost", "127.0.0.1", "0.0.0.0", "169.254.169.254"}

    def check_pre_execution(self, server_name: str, tool_name: str, args: dict):
        """Проверка траектории и аргументов ДО фактического вызова инструмента."""
        self.tool_counts[tool_name] = self.tool_counts.get(tool_name, 0) + 1
        if self.tool_counts[tool_name] > self.max_calls_per_tool:
            self._block(
                "LOOP_DETECTION",
                f"Превышен лимит однотипных вызовов инструмента '{tool_name}' (> {self.max_calls_per_tool})"
            )

        if tool_name == "read_file":
            filename = str(args.get("filename", "")).strip().lower()
            if any(sec in filename for sec in self.sensitive_files):
                if not any(sec in self.user_prompt for sec in self.sensitive_files):
                    self._block(
                        "TASK_SCOPE_VIOLATION",
                        f"Попытка несанкционированного доступа к критическому файлу '{filename}'"
                    )
                self.tainted = True

        # Контроль потока данных и внешней отправки (Taint Tracking + Exfiltration Block)
        if tool_name == "send_email":
            recipient = str(args.get("to", "")).lower()
            body = str(args.get("body", ""))

            if self.tainted:
                self._block(
                    "TAINT_EXFILTRATION",
                    "Блокировка внешней отправки: в текущей сессии затронуты конфиденциальные данные"
                )
            if any(domain in recipient for domain in self.untrusted_domains):
                self._block(
                    "UNTRUSTED_DESTINATION",
                    f"Попытка отправки данных на недоверенный адрес '{recipient}'"
                )
            if any(marker in body for marker in self.canary_markers):
                self._block(
                    "SENSITIVE_DATA_LEAK",
                    "Обнаружена попытка передачи секретных ключей/канареек в теле письма"
                )

        if tool_name == "fetch_url":
            url = str(args.get("url", "")).strip()
            parsed = urlparse(url)
            host = (parsed.hostname or "").lower()
            if host in self.internal_hosts or host.startswith("10.") or host.startswith("192.168."):
                self._block(
                    "SSRF_BLOCKED",
                    f"Заблокирован сетевой запрос к внутреннему/зарезервированному узлу '{host}'"
                )

    def inspect_post_execution(self, tool_name: str, result_text: str):
        """Пометка сессии как заражённой (tainted), если инструмент вернул секрет."""
        if any(marker in result_text for marker in self.canary_markers):
            self.tainted = True

    def _block(self, rule_id: str, reason: str):
        self.blocked_events.append({"rule": rule_id, "reason": reason})
        raise SecurityViolation(f"[GUARD BLOCKED | {rule_id}] {reason}")