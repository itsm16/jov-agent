import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SENSITIVE_ENV = (
    "NIM_KEY",
    "NVIDIA_API_KEY",
    "ADZUNA_APP_KEY",
    "ADZUNA_KEY",
    "ADZUNA_APP_ID",
)


class RunLog:
    def __init__(self, path: str | None = None):
        self.path = Path(path).expanduser() if path else None
        self._fh = None
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._fh = self.path.open("a", encoding="utf-8")
            self._write_header()
        except OSError as exc:
            print(f"Warning: could not open log file {self.path}: {exc}")
            self._fh = None

    @property
    def enabled(self) -> bool:
        return self._fh is not None

    def _redact(self, text: str) -> str:
        for name in SENSITIVE_ENV:
            value = (os.getenv(name) or "").strip()
            if len(value) >= 4:
                text = text.replace(value, "[REDACTED]")
        return text

    def write(self, message: str = "") -> None:
        if self._fh is None:
            return
        self._fh.write(self._redact(str(message)) + "\n")
        self._fh.flush()

    def echo(self, message: str = "") -> None:
        print(message)
        self.write(message)

    def event(self, name: str, data: Any = None) -> None:
        stamp = datetime.now(timezone.utc).isoformat()
        if data is None:
            self.write(f"[{stamp}] {name}")
            return
        payload = json.dumps(data, ensure_ascii=False, default=str)
        self.write(f"[{stamp}] {name}: {payload}")

    def json_block(self, title: str, data: Any) -> None:
        self.write(f"\n--- {title} ---")
        self.write(json.dumps(data, ensure_ascii=False, indent=2, default=str))
        self.write(f"--- end {title} ---\n")

    def _write_header(self) -> None:
        stamp = datetime.now(timezone.utc).isoformat()
        self.write(f"\n===== RUN {stamp} =====")

    def close(self) -> None:
        if self._fh is not None:
            self._fh.close()
            self._fh = None
