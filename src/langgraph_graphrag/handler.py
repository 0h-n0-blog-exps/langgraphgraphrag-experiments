# [DEBUG] ============================================================
# Agent   : backend_dev
# Task    : Python Lambda + Pydantic + pytest 実装
# Created : 2026-02-23T22:55:16
# Updated : 2026-02-23
# [/DEBUG] ===========================================================

"""AWS Lambda ハンドラー。

CORS ヘッダー + X-Request-Id ヘッダーを全レスポンスに付与する。
エラーレスポンス形式: {"error": "message", "request_id": "..."}
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError

from .core import run_experiment
from .logger import get_logger
from .models import ExperimentRequest

logger = get_logger(__name__)

# 共通 CORS ヘッダー
# TODO(本番): Access-Control-Allow-Origin を Vercel の実 URL（API_URL）に限定すること
CORS_HEADERS: dict[str, str] = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Request-Id",
    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
    "Content-Type": "application/json",
}


def _get_request_id(context: Any) -> str:
    """Lambda context から request_id を取得する。"""
    if context is not None and hasattr(context, "aws_request_id"):
        return context.aws_request_id
    return "local"


def _build_headers(request_id: str) -> dict[str, str]:
    """レスポンスヘッダーを構築する（CORS + Request ID）。"""
    return {**CORS_HEADERS, "X-Request-Id": request_id}


def _error_response(
    status_code: int,
    message: str,
    request_id: str,
) -> dict[str, Any]:
    """エラーレスポンスを構築する。"""
    return {
        "statusCode": status_code,
        "headers": _build_headers(request_id),
        "body": json.dumps(
            {"error": message, "request_id": request_id},
            ensure_ascii=False,
        ),
    }


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda エントリポイント。

    Args:
        event: API Gateway プロキシ統合イベント
        context: Lambda コンテキスト（aws_request_id を参照）

    Returns:
        statusCode / headers / body を含む辞書
    """
    request_id = _get_request_id(context)
    headers = _build_headers(request_id)

    # OPTIONS（プリフライト）リクエスト処理
    http_method = event.get("httpMethod", event.get("requestContext", {}).get("http", {}).get("method", ""))
    if http_method.upper() == "OPTIONS":
        return {"statusCode": 200, "headers": headers, "body": ""}

    logger.info(
        "handler_invoked",
        extra={
            "request_id": request_id,
            "method": http_method,
            "path": event.get("path", ""),
        },
    )

    # リクエストボディのパース
    body_str = event.get("body") or ""
    if not body_str:
        return _error_response(400, "Request body is required", request_id)

    try:
        body_dict = json.loads(body_str) if isinstance(body_str, str) else body_str
    except json.JSONDecodeError as e:
        return _error_response(400, f"Invalid JSON: {e}", request_id)

    # 入力バリデーション（Pydantic v2）
    try:
        request = ExperimentRequest.model_validate(body_dict)
    except ValidationError as e:
        return _error_response(400, f"Validation error: {e}", request_id)

    # コア処理
    try:
        response = run_experiment(request)
    except Exception as e:
        logger.exception(
            "run_experiment failed",
            extra={"request_id": request_id, "error": str(e)},
        )
        return _error_response(500, f"Internal server error: {e}", request_id)

    return {
        "statusCode": 200,
        "headers": headers,
        "body": response.model_dump_json(),
    }
