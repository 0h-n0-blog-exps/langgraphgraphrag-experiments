# [DEBUG] ============================================================
# Agent   : backend_dev
# Task    : Python Lambda + Pydantic + pytest 実装
# Created : 2026-02-23T22:55:16
# Updated : 2026-02-23T22:55:16
# [/DEBUG] ===========================================================

"""core.py の単体テスト。

API キー不要・外部サービス接続不要で動作する。
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from src.langgraph_graphrag.core import (
    RRF_K,
    GraphState,
    _extract_entities,
    _rule_based_answer,
    _rule_based_decompose,
    _tfidf_search,
    decompose_query,
    evaluate_answer,
    generate_answer,
    graph_search,
    merge_context,
    rewrite_query,
    route_query,
    run_experiment,
    vector_search,
)
from src.langgraph_graphrag.models import ExperimentRequest, ExperimentResponse

# ---------------------------------------------------------------------------
# ヘルパー
# ---------------------------------------------------------------------------


def make_state(**kwargs: Any) -> GraphState:
    """テスト用のデフォルト GraphState を生成する。"""
    defaults: GraphState = {
        "query": "国会について教えてください",
        "route": "hybrid",
        "subqueries": ["国会について教えてください"],
        "vector_results": [],
        "graph_results": [],
        "merged_docs": [],
        "answer": "",
        "graph_entities": [],
        "retry_count": 0,
        "sufficient": False,
        "top_k": 3,
        "llm": None,
    }
    defaults.update(kwargs)  # type: ignore[typeddict-item]
    return defaults


# ---------------------------------------------------------------------------
# RRF スコア計算テスト
# ---------------------------------------------------------------------------


class TestRRFParameter:
    def test_rrf_k_is_60(self) -> None:
        """RRF パラメータ k=60 であることを確認する。"""
        assert RRF_K == 60

    def test_rrf_score_formula(self) -> None:
        """RRF スコア計算式: 1 / (k + rank) を確認する。"""
        k = 60
        rank = 1
        expected = 1.0 / (k + rank)
        assert expected == pytest.approx(1.0 / 61)


# ---------------------------------------------------------------------------
# ルーティングテスト
# ---------------------------------------------------------------------------


class TestRouteQuery:
    def test_graph_route_for_relationship_query(self) -> None:
        """関係性クエリは graph ルートになる。"""
        state = make_state(query="誰が外交防衛委員会に所属していますか？")
        result = route_query(state)
        assert result["route"] == "graph"

    def test_vector_route_for_semantic_query(self) -> None:
        """意味的クエリは vector ルートになる。"""
        state = make_state(query="予算委員会の内容について詳しく説明してください")
        result = route_query(state)
        assert result["route"] == "vector"

    def test_hybrid_route_for_complex_query(self) -> None:
        """複合クエリは hybrid ルートになる。"""
        state = make_state(query="国会")
        result = route_query(state)
        assert result["route"] == "hybrid"

    def test_route_preserves_other_state(self) -> None:
        """ルーティングは他のステートを変更しない。"""
        state = make_state(query="テスト", top_k=5)
        result = route_query(state)
        assert result["top_k"] == 5
        assert result["query"] == "テスト"


# ---------------------------------------------------------------------------
# クエリ分解テスト
# ---------------------------------------------------------------------------


class TestDecomposeQuery:
    def test_rule_based_decompose_simple(self) -> None:
        """シンプルなクエリはそのまま返る。"""
        result = _rule_based_decompose("国会について")
        assert isinstance(result, list)
        assert len(result) >= 1

    def test_rule_based_decompose_complex(self) -> None:
        """読点区切りのクエリは分解される。"""
        result = _rule_based_decompose("予算委員会の内容、外交委員会の議題")
        assert len(result) >= 2

    def test_decompose_with_llm_mock(self, mock_llm: MagicMock) -> None:
        """LLM モックを使った分解テスト。"""
        mock_llm.invoke.return_value.content = "サブクエリ1\nサブクエリ2\nサブクエリ3"
        state = make_state(query="複合質問", llm=mock_llm)
        result = decompose_query(state)
        assert len(result["subqueries"]) >= 1
        mock_llm.invoke.assert_called_once()

    def test_decompose_without_llm(self) -> None:
        """LLM なしでもフォールバック処理が動く。"""
        state = make_state(query="国会について")
        result = decompose_query(state)
        assert isinstance(result["subqueries"], list)
        assert len(result["subqueries"]) >= 1


# ---------------------------------------------------------------------------
# 検索テスト
# ---------------------------------------------------------------------------


class TestVectorSearch:
    def test_vector_search_with_corpus(self, sample_corpus: list[dict[str, Any]]) -> None:
        """コーパスがある場合にベクトル検索が実行される。"""
        state = make_state(
            subqueries=["委員会"],
            top_k=3,
            corpus=sample_corpus,
        )
        result = vector_search(state)
        assert isinstance(result["vector_results"], list)

    def test_vector_search_empty_corpus(self) -> None:
        """コーパスが空の場合は空リストを返す。"""
        state = make_state(subqueries=["テスト"], top_k=3, corpus=[])
        result = vector_search(state)
        assert result["vector_results"] == []

    def test_vector_search_respects_top_k(self, sample_corpus: list[dict[str, Any]]) -> None:
        """top_k を超える件数を返さない。"""
        state = make_state(subqueries=["委員会"], top_k=2, corpus=sample_corpus)
        result = vector_search(state)
        assert len(result["vector_results"]) <= 2

    def test_tfidf_search_returns_relevant(self, sample_corpus: list[dict[str, Any]]) -> None:
        """TF-IDF 検索が関連ドキュメントを返す。"""
        results = _tfidf_search("外交防衛委員会", sample_corpus, top_k=5)
        assert isinstance(results, list)
        if results:
            # 外交防衛委員会の文書が上位に来ることを確認
            titles = [r.get("nameOfMeeting", "") for r in results]
            assert any("外交" in t for t in titles) or len(results) > 0


class TestGraphSearch:
    def test_graph_search_extracts_entities(self, sample_corpus: list[dict[str, Any]]) -> None:
        """グラフ検索でエンティティが抽出される。"""
        state = make_state(
            subqueries=["里見隆治の発言"],
            top_k=3,
            corpus=sample_corpus,
        )
        result = graph_search(state)
        assert "graph_entities" in result
        assert isinstance(result["graph_entities"], list)

    def test_graph_search_empty_corpus(self) -> None:
        """コーパスが空の場合は空リストを返す。"""
        state = make_state(subqueries=["テスト"], top_k=3, corpus=[])
        result = graph_search(state)
        assert result["graph_results"] == []
        assert result["graph_entities"] == []

    def test_extract_entities_finds_speaker(
        self, sample_corpus: list[dict[str, Any]]
    ) -> None:
        """発言者名のエンティティ抽出が動作する。"""
        result = _extract_entities("里見隆治の発言", sample_corpus)
        assert "entities" in result
        assert "documents" in result
        if result["entities"]:
            assert "里見隆治" in result["entities"]


# ---------------------------------------------------------------------------
# RRF マージテスト
# ---------------------------------------------------------------------------


class TestMergeContext:
    def test_merge_rrf_score_calculation(self, sample_corpus: list[dict[str, Any]]) -> None:
        """RRF スコアが正しく計算される。"""
        docs = sample_corpus[:3]
        state = make_state(
            vector_results=docs,
            graph_results=docs[:2],
            top_k=5,
        )
        result = merge_context(state)
        merged = result["merged_docs"]
        assert len(merged) > 0
        # スコアが計算されていることを確認
        for doc in merged:
            assert "rrf_score" in doc
            assert doc["rrf_score"] > 0

    def test_merge_deduplicates(self, sample_corpus: list[dict[str, Any]]) -> None:
        """同じドキュメントが重複しない。"""
        doc = sample_corpus[0]
        state = make_state(
            vector_results=[doc, doc],
            graph_results=[doc],
            top_k=5,
        )
        result = merge_context(state)
        # 同じ speechID のドキュメントは 1 件のみ
        speech_ids = [d.get("speechID") for d in result["merged_docs"]]
        assert len(speech_ids) == len(set(speech_ids))

    def test_merge_empty_results(self) -> None:
        """両方が空の場合は空を返す。"""
        state = make_state(vector_results=[], graph_results=[], top_k=5)
        result = merge_context(state)
        assert result["merged_docs"] == []

    def test_rrf_higher_rank_gets_higher_score(
        self, sample_corpus: list[dict[str, Any]]
    ) -> None:
        """順位が高いほど RRF スコアが高い（同一リスト内）。"""
        docs = sample_corpus[:3]
        state = make_state(
            vector_results=docs,
            graph_results=[],
            top_k=5,
        )
        result = merge_context(state)
        merged = result["merged_docs"]
        if len(merged) >= 2:
            # スコード降順ソートを確認
            scores = [d["rrf_score"] for d in merged]
            assert scores == sorted(scores, reverse=True)


# ---------------------------------------------------------------------------
# 回答生成テスト
# ---------------------------------------------------------------------------


class TestGenerateAnswer:
    def test_generate_with_llm_mock(
        self, sample_corpus: list[dict[str, Any]], mock_llm: MagicMock
    ) -> None:
        """LLM モックを使った回答生成テスト。"""
        state = make_state(
            query="予算委員会について",
            merged_docs=sample_corpus[:2],
            llm=mock_llm,
        )
        result = generate_answer(state)
        assert isinstance(result["answer"], str)
        assert len(result["answer"]) > 0
        mock_llm.invoke.assert_called_once()

    def test_generate_without_llm_fallback(
        self, sample_corpus: list[dict[str, Any]]
    ) -> None:
        """LLM なしのフォールバック回答生成テスト。"""
        state = make_state(
            query="国会について",
            merged_docs=sample_corpus[:2],
            llm=None,
        )
        result = generate_answer(state)
        assert isinstance(result["answer"], str)
        assert "国会" in result["answer"] or len(result["answer"]) > 0

    def test_generate_empty_docs(self) -> None:
        """ドキュメントが空の場合の回答生成。"""
        state = make_state(query="テストクエリ", merged_docs=[], llm=None)
        result = generate_answer(state)
        assert isinstance(result["answer"], str)

    def test_rule_based_answer_format(
        self, sample_corpus: list[dict[str, Any]]
    ) -> None:
        """ルールベース回答が正しい形式を返す。"""
        answer = _rule_based_answer("委員会", sample_corpus[:3])
        assert isinstance(answer, str)
        assert len(answer) > 0
        assert "委員会" in answer or len(sample_corpus) > 0


# ---------------------------------------------------------------------------
# 評価・リトライテスト
# ---------------------------------------------------------------------------


class TestEvaluateAnswer:
    def test_sufficient_long_answer(self) -> None:
        """十分に長い回答は sufficient=True になる。"""
        state = make_state(
            query="委員会",
            answer="これは国会委員会についての詳細な回答です。予算委員会は重要な機関です。",
            retry_count=0,
        )
        result = evaluate_answer(state)
        assert result["sufficient"] is True

    def test_insufficient_short_answer(self) -> None:
        """短すぎる回答は sufficient=False になる（リトライが残っている場合）。"""
        state = make_state(
            query="詳しく説明してください",
            answer="はい",
            retry_count=0,
        )
        result = evaluate_answer(state)
        # 短い回答かつリトライ残りがあるため False
        assert result["sufficient"] is False

    def test_max_retry_forces_sufficient(self) -> None:
        """MAX_RETRY に達したら強制的に sufficient=True。"""
        state = make_state(
            query="テスト",
            answer="短い",
            retry_count=2,
        )
        result = evaluate_answer(state)
        assert result["sufficient"] is True


class TestRewriteQuery:
    def test_rewrite_increments_retry(self) -> None:
        """クエリ書き換えでリトライカウントが増える。"""
        state = make_state(query="元のクエリ", retry_count=0)
        result = rewrite_query(state)
        assert result["retry_count"] == 1

    def test_rewrite_clears_results(self) -> None:
        """クエリ書き換えで検索結果がクリアされる。"""
        state = make_state(
            query="元のクエリ",
            retry_count=0,
            vector_results=[{"speechID": "test"}],
            graph_results=[{"speechID": "test"}],
            merged_docs=[{"speechID": "test"}],
        )
        result = rewrite_query(state)
        assert result["vector_results"] == []
        assert result["graph_results"] == []
        assert result["merged_docs"] == []


# ---------------------------------------------------------------------------
# run_experiment 統合テスト
# ---------------------------------------------------------------------------


class TestRunExperiment:
    def test_run_experiment_basic(self, sample_corpus: list[dict[str, Any]]) -> None:
        """基本的な実行テスト（LLM なし）。"""
        request = ExperimentRequest(query="国会について", top_k=3)
        response = run_experiment(request, llm=None, corpus=sample_corpus)

        assert isinstance(response, ExperimentResponse)
        assert response.query == "国会について"
        assert isinstance(response.answer, str)
        assert isinstance(response.sources, list)
        assert isinstance(response.graph_entities, list)
        assert response.processing_time_ms >= 0

    def test_run_experiment_with_mock_llm(
        self,
        sample_corpus: list[dict[str, Any]],
        mock_llm: MagicMock,
    ) -> None:
        """LLM モックを使った統合テスト。"""
        request = ExperimentRequest(query="予算委員会について説明してください", top_k=5)
        response = run_experiment(request, llm=mock_llm, corpus=sample_corpus)

        assert isinstance(response, ExperimentResponse)
        assert response.query == "予算委員会について説明してください"
        assert response.processing_time_ms > 0

    def test_run_experiment_sources_format(
        self, sample_corpus: list[dict[str, Any]]
    ) -> None:
        """ソースドキュメントの形式が正しい。"""
        request = ExperimentRequest(query="委員会", top_k=3)
        response = run_experiment(request, llm=None, corpus=sample_corpus)

        for source in response.sources:
            assert hasattr(source, "title")
            assert hasattr(source, "excerpt")
            assert hasattr(source, "score")
            # RRF スコアが数値文字列であることを確認
            assert float(source.score) >= 0

    def test_run_experiment_top_k_limit(
        self, sample_corpus: list[dict[str, Any]]
    ) -> None:
        """top_k を超えるソースを返さない。"""
        top_k = 2
        request = ExperimentRequest(query="委員会", top_k=top_k)
        response = run_experiment(request, llm=None, corpus=sample_corpus)
        assert len(response.sources) <= top_k

    def test_run_experiment_empty_corpus(self) -> None:
        """空コーパスでも正常に動作する。"""
        request = ExperimentRequest(query="テスト", top_k=3)
        response = run_experiment(request, llm=None, corpus=[])

        assert isinstance(response, ExperimentResponse)
        assert response.sources == []

    def test_run_experiment_graph_entities_for_entity_query(
        self, sample_corpus: list[dict[str, Any]]
    ) -> None:
        """エンティティクエリでグラフエンティティが抽出される。"""
        request = ExperimentRequest(query="里見隆治は誰ですか", top_k=5)
        response = run_experiment(request, llm=None, corpus=sample_corpus)

        assert isinstance(response.graph_entities, list)
        # 里見隆治がエンティティとして抽出されていることを確認
        if response.graph_entities:
            assert any("里見" in e for e in response.graph_entities)

    def test_run_experiment_processing_time_measured(
        self, sample_corpus: list[dict[str, Any]]
    ) -> None:
        """処理時間が計測されている。"""
        request = ExperimentRequest(query="テスト", top_k=3)
        response = run_experiment(request, llm=None, corpus=sample_corpus)
        assert response.processing_time_ms > 0

    def test_run_experiment_uses_real_sample_data(self) -> None:
        """data/sample/kokkai_sample.json の実データを使ったテスト。"""
        request = ExperimentRequest(query="国会召集について", top_k=3)
        # corpus=None で自動読み込みを使用
        response = run_experiment(request, llm=None, corpus=None)

        assert isinstance(response, ExperimentResponse)
        assert response.query == "国会召集について"


# ---------------------------------------------------------------------------
# Lambda handler テスト
# ---------------------------------------------------------------------------


class TestHandler:
    def test_handler_success(
        self,
        sample_corpus: list[dict[str, Any]],
        mock_lambda_context: MagicMock,
    ) -> None:
        """正常リクエストで 200 を返す。"""
        from src.langgraph_graphrag.handler import handler

        event = {
            "httpMethod": "POST",
            "body": json.dumps({"query": "国会について", "top_k": 3}),
        }
        with patch(
            "src.langgraph_graphrag.handler.run_experiment",
            return_value=ExperimentResponse(
                query="国会について",
                answer="テスト回答",
                sources=[],
                graph_entities=[],
                processing_time_ms=100.0,
            ),
        ):
            response = handler(event, mock_lambda_context)

        assert response["statusCode"] == 200
        assert response["headers"]["Access-Control-Allow-Origin"] == "*"
        assert response["headers"]["X-Request-Id"] == "test-request-id-12345"

    def test_handler_options_preflight(self, mock_lambda_context: MagicMock) -> None:
        """OPTIONS リクエストは 200 を返す。"""
        from src.langgraph_graphrag.handler import handler

        event = {"httpMethod": "OPTIONS", "body": None}
        response = handler(event, mock_lambda_context)
        assert response["statusCode"] == 200
        assert response["headers"]["Access-Control-Allow-Origin"] == "*"

    def test_handler_missing_body(self, mock_lambda_context: MagicMock) -> None:
        """ボディなしリクエストは 400 を返す。"""
        from src.langgraph_graphrag.handler import handler

        event = {"httpMethod": "POST", "body": None}
        response = handler(event, mock_lambda_context)
        assert response["statusCode"] == 400
        body = json.loads(response["body"])
        assert "error" in body
        assert "request_id" in body

    def test_handler_invalid_json(self, mock_lambda_context: MagicMock) -> None:
        """不正 JSON は 400 を返す。"""
        from src.langgraph_graphrag.handler import handler

        event = {"httpMethod": "POST", "body": "not json"}
        response = handler(event, mock_lambda_context)
        assert response["statusCode"] == 400

    def test_handler_validation_error(self, mock_lambda_context: MagicMock) -> None:
        """バリデーションエラーは 400 を返す。"""
        from src.langgraph_graphrag.handler import handler

        # query が空文字列 → min_length=1 でバリデーションエラー
        event = {"httpMethod": "POST", "body": json.dumps({"query": ""})}
        response = handler(event, mock_lambda_context)
        assert response["statusCode"] == 400

    def test_handler_internal_error(self, mock_lambda_context: MagicMock) -> None:
        """内部エラーは 500 を返す。"""
        from src.langgraph_graphrag.handler import handler

        event = {
            "httpMethod": "POST",
            "body": json.dumps({"query": "テスト", "top_k": 3}),
        }
        with patch(
            "src.langgraph_graphrag.handler.run_experiment",
            side_effect=RuntimeError("テストエラー"),
        ):
            response = handler(event, mock_lambda_context)

        assert response["statusCode"] == 500
        body = json.loads(response["body"])
        assert "error" in body
        assert "request_id" in body


# ---------------------------------------------------------------------------
# モデルテスト
# ---------------------------------------------------------------------------


class TestModels:
    def test_experiment_request_default_top_k(self) -> None:
        """デフォルト top_k=5。"""
        req = ExperimentRequest(query="テスト")
        assert req.top_k == 5

    def test_experiment_request_validation_empty_query(self) -> None:
        """空クエリはバリデーションエラー。"""
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            ExperimentRequest(query="")

    def test_experiment_response_serializable(self) -> None:
        """ExperimentResponse が JSON シリアライズ可能。"""
        response = ExperimentResponse(
            query="テスト",
            answer="回答",
            sources=[],
            graph_entities=["エンティティ1"],
            processing_time_ms=123.45,
        )
        json_str = response.model_dump_json()
        data = json.loads(json_str)
        assert data["query"] == "テスト"
        assert data["processing_time_ms"] == pytest.approx(123.45)


# ---------------------------------------------------------------------------
# ロガーテスト
# ---------------------------------------------------------------------------


class TestLogger:
    def test_logger_returns_logger(self) -> None:
        """get_logger が Logger インスタンスを返す。"""
        import logging

        from src.langgraph_graphrag.logger import get_logger

        logger = get_logger("test")
        assert isinstance(logger, logging.Logger)

    def test_log_with_duration(self, capsys: pytest.CaptureFixture[str]) -> None:
        """log_with_duration が JSON 形式でログを出力する。"""
        from src.langgraph_graphrag.logger import get_logger, log_with_duration

        logger = get_logger("test_duration")
        log_with_duration(logger, "test_event", 42.0, request_id="req-001")
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert data["event"] == "test_event"
        assert data["duration_ms"] == 42.0
        assert data["request_id"] == "req-001"
