# [DEBUG] ============================================================
# Agent   : backend_dev
# Task    : Python Lambda + Pydantic + pytest 実装
# Created : 2026-02-23T22:55:16
# Updated : 2026-02-23T22:55:16
# [/DEBUG] ===========================================================

"""LangGraph × GraphRAG ハイブリッド検索コア実装。

アーキテクチャ（Zenn 記事準拠）:
  START → route_query → decompose_query → [vector|graph|hybrid branch]
                                        → merge_context → generate_answer
                                        → evaluate_answer → [sufficient?]
                                        → YES: END / NO: rewrite_query → loop

RRF (Reciprocal Rank Fusion):
  score(d) = sum( 1 / (k + rank_i(d)) )  k=60
"""

from __future__ import annotations

import os
import re
import time
from typing import Any, TypedDict

from langchain_core.language_models.chat_models import BaseChatModel
from langgraph.graph import END, StateGraph

from .logger import get_logger, log_with_duration
from .models import ExperimentRequest, ExperimentResponse, SourceDocument

logger = get_logger(__name__)

# RRF パラメータ（記事準拠）
RRF_K: int = 60

# クエリルーティングカテゴリ
ROUTE_VECTOR = "vector"
ROUTE_GRAPH = "graph"
ROUTE_HYBRID = "hybrid"

# 最大リトライ数（記事: retry limit = 2）
MAX_RETRY: int = 2


# ---------------------------------------------------------------------------
# State 定義
# ---------------------------------------------------------------------------


class GraphState(TypedDict):
    """LangGraph ステートグラフの状態。"""

    query: str
    route: str
    subqueries: list[str]
    vector_results: list[dict[str, Any]]
    graph_results: list[dict[str, Any]]
    merged_docs: list[dict[str, Any]]
    answer: str
    graph_entities: list[str]
    retry_count: int
    sufficient: bool
    top_k: int
    llm: Any  # BaseChatModel（実行時に注入）


# ---------------------------------------------------------------------------
# ノード実装
# ---------------------------------------------------------------------------


def route_query(state: GraphState) -> GraphState:
    """クエリをルーティングする（vector / graph / hybrid）。

    判定基準:
    - 「誰が」「どの委員会」「関係」「との」を含む → graph（関係性クエリ）
    - 「について」「に関して」「説明」「詳しく」 → vector（意味的クエリ）
    - その他複合的なもの → hybrid
    """
    query = state["query"]

    graph_keywords = ["誰が", "どの委員会", "関係", "との", "と誰", "発言者", "所属"]
    vector_keywords = ["について", "に関して", "説明", "詳しく", "概要", "内容"]

    graph_score = sum(1 for kw in graph_keywords if kw in query)
    vector_score = sum(1 for kw in vector_keywords if kw in query)

    if graph_score > vector_score:
        route = ROUTE_GRAPH
    elif vector_score > 0 and graph_score == 0:
        route = ROUTE_VECTOR
    else:
        route = ROUTE_HYBRID

    logger.info("route_query", extra={"query": query, "route": route})
    return {**state, "route": route}


def decompose_query(state: GraphState) -> GraphState:
    """複合クエリを 2〜4 個のサブクエリに分解する。

    LLM が利用可能な場合は LLM を使用し、
    テスト時（モック）はルールベースで分解する。
    """
    query = state["query"]
    llm: Any = state.get("llm")

    if llm is not None:
        try:
            prompt = (
                f"以下の質問を最大4つの独立したサブクエリに分解してください。"
                f"各サブクエリは1行にしてください。\n質問: {query}"
            )
            response = llm.invoke(prompt)
            content = response.content if hasattr(response, "content") else str(response)
            subqueries = [line.strip() for line in content.strip().split("\n") if line.strip()]
            subqueries = subqueries[:4] if subqueries else [query]
        except Exception as e:
            logger.warning("decompose_query LLM failed", extra={"error": str(e)})
            subqueries = [query]
    else:
        # ルールベース分解（テスト用フォールバック）
        subqueries = _rule_based_decompose(query)

    logger.info("decompose_query", extra={"subqueries": subqueries})
    return {**state, "subqueries": subqueries}


def _rule_based_decompose(query: str) -> list[str]:
    """ルールベースのクエリ分解（LLM なしのフォールバック）。"""
    # 「と」「および」「また」で分割を試みる
    parts = re.split(r"[、，,]|および|また|さらに", query)
    parts = [p.strip() for p in parts if p.strip()]
    if len(parts) > 1:
        return parts[:4]
    return [query]


def vector_search(state: GraphState) -> GraphState:
    """ベクトル検索（意味的類似度）を実行する。

    本実装では TF-IDF ベースの簡易類似度計算（外部 API 不要）を使用。
    本番環境では langchain_ollama.OllamaEmbeddings + FAISS 等を使用する。
    """
    subqueries = state["subqueries"]
    top_k = state["top_k"]
    corpus: list[dict[str, Any]] = state.get("corpus", [])  # type: ignore[assignment]

    results: list[dict[str, Any]] = []
    for subquery in subqueries:
        ranked = _tfidf_search(subquery, corpus, top_k)
        results.extend(ranked)

    # 重複除去（speech_id ベース）
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for r in results:
        sid = r.get("speechID", "")
        if sid not in seen:
            seen.add(sid)
            unique.append(r)

    logger.info("vector_search", extra={"count": len(unique)})
    return {**state, "vector_results": unique[:top_k]}


def graph_search(state: GraphState) -> GraphState:
    """グラフ検索（エンティティ関係トラバーサル）を実行する。

    本実装では国会議事録からエンティティ（発言者・委員会・所属党）を抽出し、
    クエリとのマッチングを行う簡易グラフ検索を実装する。
    本番環境では Neo4j + LLMGraphTransformer を使用する。
    """
    subqueries = state["subqueries"]
    top_k = state["top_k"]
    corpus: list[dict[str, Any]] = state.get("corpus", [])  # type: ignore[assignment]

    entities: list[str] = []
    results: list[dict[str, Any]] = []

    for subquery in subqueries:
        # エンティティ抽出（人名・委員会名・政党名）
        extracted = _extract_entities(subquery, corpus)
        entities.extend(extracted["entities"])
        results.extend(extracted["documents"])

    # エンティティ重複除去
    unique_entities = list(dict.fromkeys(entities))

    # ドキュメント重複除去
    seen: set[str] = set()
    unique_docs: list[dict[str, Any]] = []
    for r in results:
        sid = r.get("speechID", "")
        if sid not in seen:
            seen.add(sid)
            unique_docs.append(r)

    logger.info(
        "graph_search",
        extra={"entities": unique_entities, "doc_count": len(unique_docs)},
    )
    return {
        **state,
        "graph_results": unique_docs[:top_k],
        "graph_entities": unique_entities,
    }


def _extract_entities(
    query: str, corpus: list[dict[str, Any]]
) -> dict[str, Any]:
    """クエリからエンティティを抽出し、関連ドキュメントを返す。"""
    entities: list[str] = []
    documents: list[dict[str, Any]] = []

    for doc in corpus:
        speaker = doc.get("speaker", "")
        group = doc.get("speakerGroup", "") or ""
        meeting = doc.get("nameOfMeeting", "") or ""

        # クエリに含まれる名前・委員会・政党でマッチング
        matched = False
        for candidate in [speaker, group, meeting]:
            if candidate and len(candidate) > 1 and candidate in query:
                if candidate not in entities:
                    entities.append(candidate)
                matched = True

        if matched:
            documents.append(doc)

    return {"entities": entities, "documents": documents}


def merge_context(state: GraphState) -> GraphState:
    """ベクトル検索とグラフ検索の結果を RRF で統合する。

    RRF スコア計算式:
        score(d) = sum( 1 / (k + rank_i(d)) )  k=60
    """
    vector_results = state.get("vector_results", [])
    graph_results = state.get("graph_results", [])
    top_k = state["top_k"]

    # 各リストのランク付け（0-indexed → rank は 1-indexed）
    rrf_scores: dict[str, float] = {}
    doc_map: dict[str, dict[str, Any]] = {}

    for rank, doc in enumerate(vector_results, start=1):
        sid = doc.get("speechID", f"v_{rank}")
        rrf_scores[sid] = rrf_scores.get(sid, 0.0) + 1.0 / (RRF_K + rank)
        doc_map[sid] = doc

    for rank, doc in enumerate(graph_results, start=1):
        sid = doc.get("speechID", f"g_{rank}")
        rrf_scores[sid] = rrf_scores.get(sid, 0.0) + 1.0 / (RRF_K + rank)
        doc_map[sid] = doc

    # スコア降順ソート
    sorted_ids = sorted(rrf_scores, key=lambda x: rrf_scores[x], reverse=True)
    merged = []
    for sid in sorted_ids[:top_k]:
        doc = dict(doc_map[sid])
        doc["rrf_score"] = rrf_scores[sid]
        merged.append(doc)

    logger.info("merge_context", extra={"merged_count": len(merged)})
    return {**state, "merged_docs": merged}


def generate_answer(state: GraphState) -> GraphState:
    """マージされたコンテキストから回答を生成する。

    LLM が利用可能な場合は LLM を使用し、
    テスト時（モック）はルールベース要約を返す。
    """
    query = state["query"]
    merged_docs = state["merged_docs"]
    llm: Any = state.get("llm")

    # コンテキスト構築
    context_parts: list[str] = []
    for doc in merged_docs[:5]:
        speaker = doc.get("speaker", "不明")
        meeting = doc.get("nameOfMeeting", "不明")
        date = doc.get("date", "不明")
        speech = doc.get("speech", "")[:500]
        context_parts.append(f"[{speaker} / {meeting} / {date}]\n{speech}")
    context = "\n\n".join(context_parts)

    if llm is not None:
        try:
            prompt = (
                f"以下の国会議事録コンテキストを参照して、質問に回答してください。\n\n"
                f"コンテキスト:\n{context}\n\n"
                f"質問: {query}\n\n"
                f"回答:"
            )
            response = llm.invoke(prompt)
            answer = response.content if hasattr(response, "content") else str(response)
        except Exception as e:
            logger.warning("generate_answer LLM failed", extra={"error": str(e)})
            answer = _rule_based_answer(query, merged_docs)
    else:
        answer = _rule_based_answer(query, merged_docs)

    logger.info("generate_answer", extra={"answer_length": len(answer)})
    return {**state, "answer": answer}


def _rule_based_answer(query: str, docs: list[dict[str, Any]]) -> str:
    """LLM なしのルールベース回答生成（テスト用フォールバック）。"""
    if not docs:
        return f"「{query}」に関連する議事録が見つかりませんでした。"

    speakers = [d.get("speaker", "") for d in docs[:3] if d.get("speaker")]
    meetings = list(dict.fromkeys(d.get("nameOfMeeting", "") for d in docs[:3]))
    speaker_str = "、".join(s for s in speakers if s)
    meeting_str = "、".join(m for m in meetings if m)

    return (
        f"「{query}」に関連する議事録が {len(docs)} 件見つかりました。"
        f"主な発言者: {speaker_str}。"
        f"対象会議: {meeting_str}。"
    )


def evaluate_answer(state: GraphState) -> GraphState:
    """回答の品質を評価し、十分かどうかを判定する。

    シンプルな長さ・キーワードベースの評価（LLM なし）。
    """
    answer = state["answer"]
    query = state["query"]
    retry_count = state["retry_count"]

    # 評価: 回答が十分な長さを持ち、クエリのキーワードを含むか
    query_words = [w for w in re.split(r"[、。\s]+", query) if len(w) > 1]
    coverage = sum(1 for w in query_words if w in answer) / max(len(query_words), 1)

    sufficient = retry_count >= MAX_RETRY or (len(answer) >= 20 and coverage >= 0.3)

    logger.info(
        "evaluate_answer",
        extra={
            "sufficient": sufficient,
            "retry_count": retry_count,
            "coverage": coverage,
        },
    )
    return {**state, "sufficient": sufficient}


def rewrite_query(state: GraphState) -> GraphState:
    """クエリを書き換えて再検索する準備をする。"""
    query = state["query"]
    retry_count = state["retry_count"]

    # 簡易書き換え: 同義語展開や言い換え
    rewritten = f"{query} 関連 詳細"

    logger.info(
        "rewrite_query",
        extra={"original": query, "rewritten": rewritten, "retry": retry_count + 1},
    )
    return {
        **state,
        "query": rewritten,
        "retry_count": retry_count + 1,
        "vector_results": [],
        "graph_results": [],
        "merged_docs": [],
    }


# ---------------------------------------------------------------------------
# 条件分岐ルーター
# ---------------------------------------------------------------------------


def route_to_search(state: GraphState) -> str:
    """ルーティング結果に基づいて検索ノードを選択する。"""
    return state["route"]


def check_sufficient(state: GraphState) -> str:
    """回答が十分かどうかで分岐する。"""
    if state["sufficient"] or state["retry_count"] >= MAX_RETRY:
        return "end"
    return "retry"


# ---------------------------------------------------------------------------
# グラフ構築
# ---------------------------------------------------------------------------


def _build_graph() -> Any:
    """LangGraph StateGraph を構築して返す。"""
    workflow = StateGraph(GraphState)

    # ノード登録
    workflow.add_node("route_query", route_query)
    workflow.add_node("decompose_query", decompose_query)
    workflow.add_node("vector_search", vector_search)
    workflow.add_node("graph_search", graph_search)
    workflow.add_node("hybrid_vector", vector_search)
    workflow.add_node("hybrid_graph", graph_search)
    workflow.add_node("merge_context", merge_context)
    workflow.add_node("generate_answer", generate_answer)
    workflow.add_node("evaluate_answer", evaluate_answer)
    workflow.add_node("rewrite_query", rewrite_query)

    # エントリポイント
    workflow.set_entry_point("route_query")

    # route_query → decompose_query
    workflow.add_edge("route_query", "decompose_query")

    # decompose_query → 条件分岐（vector / graph / hybrid）
    workflow.add_conditional_edges(
        "decompose_query",
        route_to_search,
        {
            ROUTE_VECTOR: "vector_search",
            ROUTE_GRAPH: "graph_search",
            ROUTE_HYBRID: "hybrid_vector",
        },
    )

    # vector/graph → merge_context
    workflow.add_edge("vector_search", "merge_context")
    workflow.add_edge("graph_search", "merge_context")

    # hybrid: vector → graph → merge
    workflow.add_edge("hybrid_vector", "hybrid_graph")
    workflow.add_edge("hybrid_graph", "merge_context")

    # merge → generate → evaluate
    workflow.add_edge("merge_context", "generate_answer")
    workflow.add_edge("generate_answer", "evaluate_answer")

    # evaluate → 条件分岐（end / retry）
    workflow.add_conditional_edges(
        "evaluate_answer",
        check_sufficient,
        {
            "end": END,
            "retry": "rewrite_query",
        },
    )

    # retry → decompose（再ルーティングせず直接分解へ）
    workflow.add_edge("rewrite_query", "decompose_query")

    return workflow.compile()


# グラフをモジュールレベルでビルド（起動時コスト削減）
_graph = _build_graph()


# ---------------------------------------------------------------------------
# データ読み込みユーティリティ
# ---------------------------------------------------------------------------


def _load_corpus() -> list[dict[str, Any]]:
    """国会議事録サンプルコーパスを読み込む。"""
    import json
    from pathlib import Path

    sample_path = Path(__file__).parent.parent.parent / "data" / "sample" / "kokkai_sample.json"
    if sample_path.exists():
        with open(sample_path, encoding="utf-8") as f:
            return json.load(f)

    # フォールバック: data/corpus/ 以下の JSON ファイルを全部読む
    corpus_dir = Path(__file__).parent.parent.parent / "data" / "corpus"
    if corpus_dir.exists():
        docs: list[dict[str, Any]] = []
        for json_file in corpus_dir.glob("*.json"):
            with open(json_file, encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    docs.extend(data)
                elif isinstance(data, dict):
                    docs.append(data)
        return docs

    return []


# ---------------------------------------------------------------------------
# TF-IDF 風のシンプル検索
# ---------------------------------------------------------------------------


def _tfidf_search(
    query: str, corpus: list[dict[str, Any]], top_k: int
) -> list[dict[str, Any]]:
    """クエリと各ドキュメントの単語重複率でスコアリングする。

    外部ライブラリ不要のシンプルな実装（pytest で API キー不要）。
    """
    if not corpus:
        return []

    query_words = set(re.split(r"[、。\s　]+", query))
    query_words = {w for w in query_words if len(w) > 1}

    scored: list[tuple[float, dict[str, Any]]] = []
    for doc in corpus:
        text = (doc.get("speech") or "") + " " + (doc.get("speaker") or "")
        doc_words = set(re.split(r"[、。\s　]+", text))
        if not doc_words:
            continue
        overlap = len(query_words & doc_words)
        score = overlap / (len(query_words) + 0.001)
        scored.append((score, doc))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [doc for _, doc in scored[:top_k]]


# ---------------------------------------------------------------------------
# 公開インターフェース
# ---------------------------------------------------------------------------


def run_experiment(
    request: ExperimentRequest,
    llm: BaseChatModel | None = None,
    corpus: list[dict[str, Any]] | None = None,
) -> ExperimentResponse:
    """LangGraph × GraphRAG ハイブリッド検索を実行する。

    パイプライン:
    1. GraphRAG グローバル検索（エンティティグラフ）
    2. ベクトル検索（通常 RAG）
    3. RRF (k=60) でスコアを統合
    4. LangGraph でパイプライン制御

    Args:
        request: 検索リクエスト（query, top_k）
        llm: LangChain 互換 LLM（None の場合はルールベース処理）
        corpus: 使用するコーパス（None の場合はファイルから自動読み込み）

    Returns:
        ExperimentResponse: 回答・ソース・エンティティ・処理時間
    """
    start_time = time.time()

    # Ollama モデルの自動初期化（環境変数で設定済みの場合）
    if llm is None:
        ollama_host = os.environ.get("OLLAMA_HOST", "")
        ollama_model = os.environ.get("OLLAMA_MODEL", "llama3.2")
        if ollama_host:
            try:
                from langchain_ollama import ChatOllama  # type: ignore[import-untyped]

                llm = ChatOllama(model=ollama_model, base_url=ollama_host)
                logger.info("Using Ollama LLM", extra={"model": ollama_model, "host": ollama_host})
            except Exception as e:
                logger.warning(
                    "Ollama init failed, using rule-based fallback",
                    extra={"error": str(e)},
                )

    # コーパス読み込み
    if corpus is None:
        corpus = _load_corpus()
        logger.info("Corpus loaded", extra={"doc_count": len(corpus)})

    # LangGraph 実行
    initial_state: GraphState = {
        "query": request.query,
        "route": ROUTE_HYBRID,
        "subqueries": [],
        "vector_results": [],
        "graph_results": [],
        "merged_docs": [],
        "answer": "",
        "graph_entities": [],
        "retry_count": 0,
        "sufficient": False,
        "top_k": request.top_k,
        "llm": llm,
        "corpus": corpus,  # type: ignore[typeddict-unknown-key]
    }

    final_state: GraphState = _graph.invoke(initial_state)

    duration_ms = (time.time() - start_time) * 1000

    # ソースドキュメント構築
    sources: list[SourceDocument] = []
    for doc in final_state.get("merged_docs", []):
        speaker = doc.get("speaker") or "不明"
        date = doc.get("date") or "不明"
        meeting = doc.get("nameOfMeeting") or "不明"
        title = f"{speaker} / {meeting} ({date})"
        excerpt = (doc.get("speech") or "")[:200]
        rrf_score = doc.get("rrf_score", 0.0)
        sources.append(
            SourceDocument(
                title=title,
                excerpt=excerpt,
                score=f"{rrf_score:.6f}",
            )
        )

    log_with_duration(
        logger,
        event="run_experiment_complete",
        duration_ms=duration_ms,
        query=request.query,
        source_count=len(sources),
        entity_count=len(final_state.get("graph_entities", [])),
    )

    return ExperimentResponse(
        query=request.query,
        answer=final_state.get("answer", ""),
        sources=sources,
        graph_entities=final_state.get("graph_entities", []),
        processing_time_ms=duration_ms,
    )
