# [DEBUG] ============================================================
# Agent   : backend_dev
# Task    : Python Lambda + Pydantic + pytest 実装
# Created : 2026-02-23T22:55:16
# Updated : 2026-02-23T22:55:16
# [/DEBUG] ===========================================================

"""Pydantic v2 モデル定義。

LangGraph × GraphRAG ハイブリッド検索の入出力スキーマ。
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ExperimentRequest(BaseModel):
    """ハイブリッド検索リクエスト。"""

    query: str = Field(..., description="検索クエリ", min_length=1)
    top_k: int = Field(default=5, description="取得する上位件数", ge=1, le=50)


class SourceDocument(BaseModel):
    """検索結果ソースドキュメント。"""

    title: str = Field(..., description="ドキュメントタイトル（発言者・日付等）")
    excerpt: str = Field(..., description="関連部分の抜粋")
    score: str = Field(..., description="RRF スコア（文字列形式）")


class ExperimentResponse(BaseModel):
    """ハイブリッド検索レスポンス。"""

    query: str = Field(..., description="入力クエリ")
    answer: str = Field(..., description="生成された回答")
    sources: list[SourceDocument] = Field(
        default_factory=list,
        description="参照ソース（タイトル/抜粋/スコア）",
    )
    graph_entities: list[str] = Field(
        default_factory=list,
        description="GraphRAG で抽出したエンティティ",
    )
    processing_time_ms: float = Field(..., description="処理時間（ミリ秒）")


class HealthResponse(BaseModel):
    """ヘルスチェックレスポンス。"""

    status: str = Field(default="ok")
    version: str = Field(default="1.0.0")
