# [DEBUG] ============================================================
# Agent   : backend_dev
# Task    : Python Lambda + Pydantic + pytest 実装
# Created : 2026-02-23T22:55:16
# Updated : 2026-02-23T22:55:16
# [/DEBUG] ===========================================================

"""pytest フィクスチャー定義。

外部サービス（Ollama / LLM）をモック化し、
API キー不要で全テストを通過できるようにする。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

# ---------------------------------------------------------------------------
# コーパスフィクスチャー
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_corpus() -> list[dict[str, Any]]:
    """data/sample/kokkai_sample.json から実際のサンプルデータを返す。"""
    sample_path = (
        Path(__file__).parent.parent / "data" / "sample" / "kokkai_sample.json"
    )
    if sample_path.exists():
        with open(sample_path, encoding="utf-8") as f:
            return json.load(f)
    # フォールバック用インラインサンプル
    return [
        {
            "speechID": "test_001",
            "issueID": "test_issue_001",
            "session": 220,
            "nameOfHouse": "衆議院",
            "nameOfMeeting": "本会議",
            "issue": "第1号",
            "date": "2026-01-23",
            "speaker": "額賀福志郎",
            "speakerGroup": "無所属",
            "speakerPosition": "議長",
            "speech": "第二百二十回国会は本日召集されました。これより会議を開きます。",
            "speechURL": "https://example.com/speech/1",
        },
        {
            "speechID": "test_002",
            "issueID": "test_issue_002",
            "session": 220,
            "nameOfHouse": "参議院",
            "nameOfMeeting": "外交防衛委員会",
            "issue": "第1号",
            "date": "2026-01-23",
            "speaker": "里見隆治",
            "speakerGroup": "公明党",
            "speakerPosition": None,
            "speech": "ただいまから外交防衛委員会を開会いたします。国政調査及び継続調査要求に関する件について。",
            "speechURL": "https://example.com/speech/2",
        },
        {
            "speechID": "test_003",
            "issueID": "test_issue_003",
            "session": 220,
            "nameOfHouse": "参議院",
            "nameOfMeeting": "予算委員会",
            "issue": "第1号",
            "date": "2026-01-23",
            "speaker": "藤川政人",
            "speakerGroup": "自由民主党・無所属の会",
            "speakerPosition": None,
            "speech": "ただいまから予算委員会を開会いたします。国政調査及び継続調査要求に関する件についてお諮りをいたします。",
            "speechURL": "https://example.com/speech/3",
        },
    ]


# ---------------------------------------------------------------------------
# モック LLM フィクスチャー
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_llm() -> MagicMock:
    """LangChain BaseChatModel のモック。

    invoke() は固定文字列を返す。
    API キー不要でテスト可能。
    """
    mock = MagicMock()
    response = MagicMock()
    response.content = "テスト用の回答です。国会議事録の内容に基づいて回答しました。"
    mock.invoke.return_value = response
    return mock


# ---------------------------------------------------------------------------
# Lambda context モック
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_lambda_context() -> MagicMock:
    """Lambda コンテキストのモック。"""
    ctx = MagicMock()
    ctx.aws_request_id = "test-request-id-12345"
    return ctx
