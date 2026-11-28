import json
import logging
from datetime import UTC, datetime
from typing import Any

# Extra attributes callers may attach via `logger.info(msg, extra={...})`.
_EXTRA_KEYS = (
    "request_id",
    "session_id",
    "method",
    "path",
    "status",
    "duration_ms",
    "outcome",
    "type",
    "code",
    "error",
    "body",
    "unmatched",  # RPT-03: spoken figures not found in tool output (numbers only)
)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname.lower(),
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for key in _EXTRA_KEYS:
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        if record.exc_info and record.exc_info[0] is not None:
            payload["exc_type"] = record.exc_info[0].__name__
        return json.dumps(payload)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())
