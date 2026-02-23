# [DEBUG] ============================================================
# Agent   : backend_dev
# Task    : Python Lambda + Pydantic + pytest 実装
# Created : 2026-02-23T22:55:16
# Updated : 2026-02-23T22:55:16
# [/DEBUG] ===========================================================

"""FastAPI ローカル開発サーバー（docker compose 用）。

起動:
    uvicorn src.langgraph_graphrag.server:app --reload --port 8000

エンドポイント:
    GET  /health       → {"status":"ok","version":"1.0.0"}
    POST /api/run      → ExperimentResponse
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError

from . import models
from .core import run_experiment
from .logger import get_logger

logger = get_logger(__name__)

app = FastAPI(
    title="LangGraph × GraphRAG ハイブリッド検索",
    description="国会議事録を対象にした GraphRAG + ベクトル検索ハイブリッド実験",
    version="1.0.0",
)

# TODO(本番): allow_origins を Vercel の実 URL に限定すること（例: ["https://your-app.vercel.app"]）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=models.HealthResponse)
def health() -> dict[str, str]:
    """ヘルスチェックエンドポイント。"""
    return {"status": "ok", "version": "1.0.0"}


@app.post("/api/run", response_model=models.ExperimentResponse)
async def run(request: models.ExperimentRequest) -> models.ExperimentResponse:
    """ハイブリッド検索を実行する。

    Args:
        request: 検索クエリと top_k パラメータ

    Returns:
        ExperimentResponse: 回答・ソース・エンティティ・処理時間
    """
    try:
        return run_experiment(request)
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.exception("run_experiment failed", extra={"error": str(e)})
        raise HTTPException(status_code=500, detail=f"Internal server error: {e}") from e


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
