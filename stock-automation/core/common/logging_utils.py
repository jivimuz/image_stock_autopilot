"""Structured logging + append-only audit trail shared by both skills.

Every important operation (research decision, generation call, QC verdict,
upload attempt, upload result) must go through `audit_event` so there is a
durable, inspectable trail of what the pipeline actually did. Never log
secrets: callers must not pass API keys/tokens into `details`.
"""
from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

from core.common.paths import PROJECT_ROOT

LOG_DIR = PROJECT_ROOT / "reports" / "logs"
AUDIT_LOG = PROJECT_ROOT / "reports" / "audit_trail.jsonl"

_SECRET_MARKERS = ("key", "token", "secret", "password", "authorization", "cookie")


def _redact(obj: Any) -> Any:
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if isinstance(k, str) and any(m in k.lower() for m in _SECRET_MARKERS):
                out[k] = "***REDACTED***"
            else:
                out[k] = _redact(v)
        return out
    if isinstance(obj, list):
        return [_redact(v) for v in obj]
    return obj


def get_logger(name: str) -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)

    fmt = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")

    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(fmt)
    logger.addHandler(stream)

    file_handler = logging.FileHandler(LOG_DIR / f"{name}.log")
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)

    return logger


def audit_event(skill: str, stage: str, event: str, details: dict[str, Any] | None = None) -> None:
    """Append one tamper-evident-ish (append-only JSONL) audit record."""
    AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "skill": skill,
        "stage": stage,
        "event": event,
        "details": _redact(details or {}),
    }
    with open(AUDIT_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
