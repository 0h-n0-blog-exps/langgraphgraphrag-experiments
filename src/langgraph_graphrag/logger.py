# [DEBUG] ============================================================
# Agent   : backend_dev
# Task    : Python Lambda + Pydantic + pytest 実装
# Created : 2026-02-23T22:55:16
# Updated : 2026-02-23T22:55:16
# [/DEBUG] ===========================================================

"""構造化 JSON ロガー。

必須フィールド: event, level, ts, request_id, duration_ms
"""

from __future__ import annotations

import json
import logging
import sys
import time
from typing import Any


class JsonFormatter(logging.Formatter):
    """JSON 形式でログを出力するフォーマッター。"""

    def format(self, record: logging.LogRecord) -> str:
        log_obj: dict[str, Any] = {
            "event": record.getMessage(),
            "level": record.levelname,
            "ts": time.time(),
            "logger": record.name,
        }
        # 追加フィールドをマージ
        for key, value in record.__dict__.items():
            if key not in {
                "msg", "args", "levelname", "levelno", "pathname",
                "filename", "module", "exc_info", "exc_text", "stack_info",
                "lineno", "funcName", "created", "msecs", "relativeCreated",
                "thread", "threadName", "processName", "process", "name",
                "message",
            }:
                log_obj[key] = value
        if record.exc_info:
            log_obj["error"] = {
                "type": record.exc_info[0].__name__ if record.exc_info[0] else None,
                "message": str(record.exc_info[1]),
                "stack": self.formatException(record.exc_info),
            }
        return json.dumps(log_obj, ensure_ascii=False)


def get_logger(name: str) -> logging.Logger:
    """構造化 JSON ロガーを取得する。"""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def log_with_duration(
    logger: logging.Logger,
    event: str,
    duration_ms: float,
    request_id: str = "",
    **extra: Any,
) -> None:
    """処理時間を含む構造化ログを出力する。"""
    logger.info(
        event,
        extra={
            "duration_ms": duration_ms,
            "request_id": request_id,
            **extra,
        },
    )
