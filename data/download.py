#!/usr/bin/env python3
# [DEBUG] ============================================================
# Agent   : data_explorer
# Task    : 国会議事録 API データ取得・サンプル生成
# Created : 2026-02-23
# Updated : 2026-02-23
# [/DEBUG] ===========================================================

# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "httpx>=0.27.0",
#   "tqdm>=4.66.0",
# ]
# ///

"""国会議事録 API からデータを非同期取得するスクリプト.

使用方法:
    uv run data/download.py                    # sample + corpus 両方取得
    uv run data/download.py --mode sample      # サンプル 10件のみ
    uv run data/download.py --mode corpus      # corpus 500件のみ
    uv run data/download.py --help             # ヘルプ表示

API:
    https://kokkai.ndl.go.jp/api/speech

出典:
    国立国会図書館「国会議事録」(https://kokkai.ndl.go.jp/)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import math
import sys
from pathlib import Path
from typing import Any

import httpx
from tqdm import tqdm

# ---------------------------------------------------------------------------
# 定数
# ---------------------------------------------------------------------------

BASE_URL: str = "https://kokkai.ndl.go.jp/api/speech"
"""国会議事録 API のベース URL."""

TIMEOUT_SEC: float = 30.0
"""HTTP リクエストのタイムアウト秒数."""

MAX_RETRIES: int = 3
"""指数バックオフリトライの最大回数."""

BACKOFF_BASE: float = 2.0
"""指数バックオフの底 (秒単位の待機時間 = BACKOFF_BASE ** attempt)."""

RECORDS_PER_REQUEST: int = 100
"""1リクエストあたりの最大取得件数 (API 制限)."""

SAMPLE_COUNT: int = 10
"""git 管理用サンプルの件数."""

CORPUS_COUNT: int = 500
"""corpus ディレクトリへ保存する件数."""

# ---------------------------------------------------------------------------
# パス設定
# ---------------------------------------------------------------------------

_SCRIPT_DIR = Path(__file__).parent.resolve()
SAMPLE_DIR: Path = _SCRIPT_DIR / "sample"
CORPUS_DIR: Path = _SCRIPT_DIR / "corpus"
SAMPLE_FILE: Path = SAMPLE_DIR / "kokkai_sample.json"

# ---------------------------------------------------------------------------
# ロガー設定
# ---------------------------------------------------------------------------

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
    level=logging.INFO,
    stream=sys.stderr,
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# API クライアント
# ---------------------------------------------------------------------------


async def fetch_speech_records(
    client: httpx.AsyncClient,
    start_record: int = 1,
    maximum_records: int = RECORDS_PER_REQUEST,
) -> dict[str, Any]:
    """国会議事録 API から発言記録を取得する.

    指数バックオフによる最大 MAX_RETRIES 回のリトライを行う。

    Args:
        client: 共有の httpx 非同期クライアント。
        start_record: 取得開始位置 (1-indexed)。
        maximum_records: 1リクエストで取得する最大件数。

    Returns:
        API レスポンス全体の dict。キー ``speechRecord`` に発言リストが含まれる。

    Raises:
        httpx.HTTPStatusError: HTTP エラーが MAX_RETRIES 回続いた場合。
        httpx.TimeoutException: タイムアウトが MAX_RETRIES 回続いた場合。
    """
    # API 仕様: 少なくとも 1 つの検索条件が必須（指定なしは error 19007）
    # any= に空白文字を指定することで全会期の発言を広範に取得する
    params: dict[str, str | int] = {
        "maximumRecords": maximum_records,
        "recordPacking": "json",
        "startRecord": start_record,
        "any": "国会",  # 必須検索条件: 広範なキーワードで全体をカバー
    }

    last_exc: Exception | None = None
    for attempt in range(MAX_RETRIES):
        try:
            response = await client.get(BASE_URL, params=params)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPStatusError, httpx.TimeoutException, httpx.ConnectError) as exc:
            last_exc = exc
            wait_sec = BACKOFF_BASE**attempt
            logger.warning(
                "リトライ %d/%d: %s — %.1f 秒後に再試行",
                attempt + 1,
                MAX_RETRIES,
                exc,
                wait_sec,
            )
            await asyncio.sleep(wait_sec)

    raise RuntimeError(f"API 取得失敗 (start={start_record}): {last_exc}") from last_exc


# ---------------------------------------------------------------------------
# データ保存ヘルパー
# ---------------------------------------------------------------------------


def save_json(path: Path, records: list[dict[str, Any]]) -> None:
    """発言記録リストを JSON ファイルに保存する.

    Args:
        path: 保存先ファイルパス。親ディレクトリが存在しない場合は自動作成。
        records: 保存する発言記録のリスト。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)
    logger.info("保存完了: %s (%d 件)", path, len(records))


def load_existing_corpus_ids(corpus_dir: Path) -> set[str]:
    """既存の corpus ファイルから speechID セットを読み込む (冪等性チェック用).

    Args:
        corpus_dir: corpus ディレクトリのパス。

    Returns:
        既存の speechID の集合。ファイルが存在しない場合は空集合。
    """
    existing_ids: set[str] = set()
    if not corpus_dir.exists():
        return existing_ids

    for json_file in corpus_dir.glob("*.json"):
        try:
            with json_file.open("r", encoding="utf-8") as f:
                records = json.load(f)
            for rec in records:
                if sid := rec.get("speechID"):
                    existing_ids.add(sid)
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("corpus ファイル読み込み失敗 %s: %s", json_file, exc)

    return existing_ids


# ---------------------------------------------------------------------------
# メイン取得ロジック
# ---------------------------------------------------------------------------


async def fetch_and_save_sample(client: httpx.AsyncClient) -> list[dict[str, Any]]:
    """サンプル 10件を取得して sample/kokkai_sample.json に保存する.

    既存ファイルが存在する場合はスキップ（冪等性）。

    Args:
        client: 共有の httpx 非同期クライアント。

    Returns:
        取得した発言記録のリスト（スキップ時は既存データを返す）。
    """
    if SAMPLE_FILE.exists():
        logger.info("スキップ: %s は既に存在します", SAMPLE_FILE)
        with SAMPLE_FILE.open("r", encoding="utf-8") as f:
            return json.load(f)

    logger.info("サンプル %d 件を取得中...", SAMPLE_COUNT)
    data = await fetch_speech_records(client, start_record=1, maximum_records=SAMPLE_COUNT)
    records: list[dict[str, Any]] = data.get("speechRecord", [])
    save_json(SAMPLE_FILE, records)
    return records


async def fetch_and_save_corpus(
    client: httpx.AsyncClient,
    total_count: int = CORPUS_COUNT,
) -> None:
    """corpus 500件を分割取得して corpus/ ディレクトリに保存する.

    既存ファイルの speechID を確認してスキップする（冪等性）。
    バッチごとに corpus/kokkai_batch_{batch_num:04d}.json として保存する。

    Args:
        client: 共有の httpx 非同期クライアント。
        total_count: 取得する合計件数。
    """
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)

    existing_ids = load_existing_corpus_ids(CORPUS_DIR)
    if existing_ids:
        logger.info("既存 corpus: %d 件のレコードを検出、重複スキップ有効", len(existing_ids))

    num_batches = math.ceil(total_count / RECORDS_PER_REQUEST)
    collected: list[dict[str, Any]] = []

    with tqdm(total=total_count, desc="corpus 取得", unit="件") as pbar:
        for batch_idx in range(num_batches):
            start_record = batch_idx * RECORDS_PER_REQUEST + 1
            batch_file = CORPUS_DIR / f"kokkai_batch_{batch_idx + 1:04d}.json"

            if batch_file.exists():
                logger.info("スキップ: %s は既に存在します", batch_file)
                with batch_file.open("r", encoding="utf-8") as f:
                    existing_batch = json.load(f)
                pbar.update(len(existing_batch))
                collected.extend(existing_batch)
                continue

            remaining = total_count - len(collected)
            fetch_count = min(RECORDS_PER_REQUEST, remaining)
            if fetch_count <= 0:
                break

            data = await fetch_speech_records(
                client,
                start_record=start_record,
                maximum_records=fetch_count,
            )
            batch_records: list[dict[str, Any]] = data.get("speechRecord", [])

            # 重複除去
            new_records = [
                r for r in batch_records if r.get("speechID") not in existing_ids
            ]
            for r in new_records:
                if sid := r.get("speechID"):
                    existing_ids.add(sid)

            if new_records:
                save_json(batch_file, new_records)
                collected.extend(new_records)
                pbar.update(len(new_records))

            # API への負荷軽減
            await asyncio.sleep(0.5)

    logger.info("corpus 取得完了: 合計 %d 件", len(collected))


# ---------------------------------------------------------------------------
# エントリポイント
# ---------------------------------------------------------------------------


async def main(mode: str) -> None:
    """非同期メイン関数.

    Args:
        mode: 実行モード。``"sample"`` / ``"corpus"`` / ``"all"`` のいずれか。
    """
    timeout = httpx.Timeout(TIMEOUT_SEC, connect=10.0)
    headers = {"Accept": "application/json", "User-Agent": "kokkai-downloader/1.0"}

    async with httpx.AsyncClient(timeout=timeout, headers=headers, follow_redirects=True) as client:
        if mode in ("sample", "all"):
            await fetch_and_save_sample(client)

        if mode in ("corpus", "all"):
            await fetch_and_save_corpus(client)

    logger.info("完了: mode=%s", mode)


def parse_args() -> argparse.Namespace:
    """コマンドライン引数を解析する.

    Returns:
        解析済みの Namespace オブジェクト。
    """
    parser = argparse.ArgumentParser(
        description="国会議事録 API からデータを非同期取得するスクリプト",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
例:
  uv run data/download.py                    # sample + corpus 両方取得
  uv run data/download.py --mode sample      # サンプル 10件のみ
  uv run data/download.py --mode corpus      # corpus 500件のみ
        """,
    )
    parser.add_argument(
        "--mode",
        choices=["sample", "corpus", "all"],
        default="all",
        help="取得モード: sample=10件, corpus=500件, all=両方 (デフォルト: all)",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    asyncio.run(main(args.mode))
