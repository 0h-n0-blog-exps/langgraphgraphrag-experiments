# [DEBUG] ============================================================
# Agent   : architect
# Task    : Terraform + Docker + docker-compose 設定
# Created : 2026-02-23T22:54:39
# Updated : 2026-02-23
# [/DEBUG] ===========================================================

# =============================================================================
# ベースイメージ選定理由:
#   lambda ステージ: public.ecr.aws/lambda/python:3.11
#     Lambda Runtime API 組み込みのため AWS デプロイに最適
#   local ステージ: python:3.11-slim
#     軽量 Debian ベース。apt-get 利用可。docker compose ローカル開発用
#   gpu ステージ: pytorch/pytorch:2.6.0-cuda12.4-cudnn9-runtime
#     CUDA 12.4 + cuDNN 9 組み込み。GPU/ML ワークロード（LangGraph+GraphRAG）に最適
#
# ネイティブビルド依存判定:
#   pyproject.toml 管理のため requirements.txt は空。
#   C 拡張ビルドが必要な場合（numpy 等）は backend_dev が pyproject.toml に追記する。
#   現時点では build-tools 不要のため、マルチステージのビルダー分離は省略。
# =============================================================================

# ---- lambda stage (for AWS deployment) ----
FROM public.ecr.aws/lambda/python:3.11 AS lambda

# パッケージマネージャ自動判定スニペット（Lambda イメージは microdnf/yum 系）
# ネイティブ依存が生じた場合のみ有効化する
# RUN (which microdnf && microdnf install -y gcc && microdnf clean all) || \
#     (which dnf     && dnf     install -y gcc && dnf clean all)     || \
#     (which yum     && yum     install -y gcc && yum clean all)     || \
#     (which apt-get && apt-get update && apt-get install -y --no-install-recommends gcc \
#                    && rm -rf /var/lib/apt/lists/*) || \
#     (which apk     && apk add --no-cache gcc)

COPY pyproject.toml uv.lock ./
RUN pip install uv && uv sync --frozen --no-dev

COPY src/ src/

# Lambda ハンドラ（モジュール: langgraph_graphrag）
CMD ["src.langgraph_graphrag.handler.handler"]

# ---- local stage (for docker compose / CPU) ----
FROM python:3.11-slim AS local

WORKDIR /app

# パッケージマネージャ: python:3.11-slim は apt-get（STEP 0 B で確認済み）
# curl: healthcheck 用
RUN (which microdnf && microdnf install -y curl && microdnf clean all) || \
    (which dnf     && dnf     install -y curl && dnf clean all)     || \
    (which yum     && yum     install -y curl && yum clean all)     || \
    (which apt-get && apt-get update && apt-get install -y --no-install-recommends curl \
                   && rm -rf /var/lib/apt/lists/*) || \
    (which apk     && apk add --no-cache curl)

COPY pyproject.toml uv.lock ./
RUN pip install uv && uv sync --frozen --no-dev

COPY src/ src/

# 非 root ユーザーで実行（【制約】: ルートユーザーでの実行禁止）
RUN useradd --no-create-home --no-log-init app
USER app

EXPOSE 9000

# --reload なし: docker compose up -d --build で再ビルドする運用のため不要
CMD ["uvicorn", "src.langgraph_graphrag.server:app", "--host", "0.0.0.0", "--port", "9000"]

# ---- gpu stage (GPU local development, HAS_GPU=true) ----
# ベースイメージ: pytorch/pytorch:2.6.0-cuda12.4-cudnn9-runtime
#   CUDA 12.4 + cuDNN 9 組み込み。RTX 5060 Ti (GPU: true) 対応
FROM pytorch/pytorch:2.6.0-cuda12.4-cudnn9-runtime AS gpu

WORKDIR /app

# pytorch イメージは apt-get ベース（Ubuntu 22.04）
RUN (which microdnf && microdnf install -y curl && microdnf clean all) || \
    (which dnf     && dnf     install -y curl && dnf clean all)     || \
    (which yum     && yum     install -y curl && yum clean all)     || \
    (which apt-get && apt-get update && apt-get install -y --no-install-recommends curl \
                   && rm -rf /var/lib/apt/lists/*) || \
    (which apk     && apk add --no-cache curl)

COPY pyproject.toml uv.lock ./
RUN pip install uv && uv sync --frozen --no-dev

COPY src/ src/

# 非 root ユーザーで実行（【制約】: ルートユーザーでの実行禁止）
RUN useradd --no-create-home --no-log-init app
USER app

EXPOSE 9000

# --reload なし: docker compose up -d --build で再ビルドする運用のため不要
CMD ["uvicorn", "src.langgraph_graphrag.server:app", "--host", "0.0.0.0", "--port", "9000"]
