import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_var.get(),
            **getattr(record, "data", {}),
        }
        if record.exc_info:
            # Type and location only: exception messages can contain customer data.
            exc_type, _, tb = record.exc_info
            payload["error_type"] = getattr(exc_type, "__name__", str(exc_type))
            frames = []
            while tb:
                code = tb.tb_frame.f_code
                frames.append(f"{code.co_filename}:{tb.tb_lineno}:{code.co_name}")
                tb = tb.tb_next
            payload["trace"] = frames[-8:]
        return json.dumps(payload, default=str)


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    logging.getLogger("uvicorn.access").disabled = True
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
