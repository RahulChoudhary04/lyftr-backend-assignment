import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from pythonjsonlogger import jsonlogger


def setup_logging(level: str) -> logging.Logger:
    logger = logging.getLogger("app")
    logger.setLevel(level.upper())
    logger.propagate = False

    if not any(isinstance(h, logging.StreamHandler) for h in logger.handlers):
        handler = logging.StreamHandler()
        formatter = jsonlogger.JsonFormatter()
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    return logger


def make_log_record(
    *,
    level: str,
    request_id: str,
    method: str,
    path: str,
    status: int,
    latency_ms: float,
    message_id: Optional[str] = None,
    dup: Optional[bool] = None,
    result: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    record: Dict[str, Any] = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "level": level.upper(),
        "request_id": request_id,
        "method": method,
        "path": path,
        "status": status,
        "latency_ms": round(latency_ms, 3),
    }
    if message_id is not None:
        record["message_id"] = message_id
    if dup is not None:
        record["dup"] = bool(dup)
    if result is not None:
        record["result"] = result
    if extra:
        record.update(extra)
    return record
