<!-- [DEBUG] ============================================================
Agent   : readme_writer
Task    : README.md 生成（スキル一覧含む）
Created : 2026-02-23
Updated : 2026-02-23
[/DEBUG] ============================================================ -->

# LangGraph×GraphRAGハイブリッド検索で社内文書の複合質問精度を向上させる

## 概要

LangGraph と GraphRAG を組み合わせたハイブリッド検索システムです。
エンティティグラフを活用したグローバル検索と通常のベクトル検索を
RRF (Reciprocal Rank Fusion, k=60) で統合し、複合質問への精度を向上させます。

- **Zenn 記事**: https://zenn.dev/0h_n0/articles/f894fb3fa04a59
- **1次情報記事**: （未設定）
- **データ**: 国会議事録 API（共通コーパス）
- **推論**: Ollama (llama3.2) ローカル GPU 推論（NVIDIA GeForce RTX 5060 Ti, 16311 MiB）

### 使用技術スタック

- Python 3.11 + LangGraph + Pydantic v2 + pytest
- Next.js 15 (App Router) + TypeScript strict + Tailwind CSS + shadcn/ui
- FastAPI（ローカル開発）/ AWS Lambda（本番）
- Docker Compose + Ollama（GPU）
- Terraform（AWS: Lambda + API GW + S3 + OpenSearch Serverless）

## アーキテクチャ

```
[Vercel] Next.js 15 フロント (nrt1)
    |
    | API_URL
    v
[API Gateway HTTP API v2]
    |
    v
[Lambda] Python: LangGraph x GraphRAG
    |-- [S3] 実験結果保存（90日ライフサイクル）
    |-- [OpenSearch Serverless] ベクトル検索（VECTORSEARCH）
    `-- [DynamoDB] セッション/状態管理

ローカル開発:
[Next.js :3000] --> [FastAPI :9000] --> [Ollama :11434 (GPU)]
                                             |
                                     [llama3.2 ローカル推論]
```

AWS リソース一覧:

| リソース | 用途 |
|----------|------|
| API Gateway HTTP API v2 | フロントエンドからのリクエスト受付 |
| Lambda (Container Image) | LangGraph × GraphRAG 推論処理 |
| S3 | 実験結果保存（90日ライフサイクル） |
| OpenSearch Serverless | ベクトル検索（VECTORSEARCH コレクション） |
| DynamoDB | セッション・状態管理 |
| CloudWatch Logs | ログ保持（30日） |
| IAM | 最小権限ポリシー |

## セットアップ

### 環境変数の設定

リポジトリルートの `.env` ファイルを作成します（`.env.example` を参照）:

```bash
OLLAMA_HOST=http://ollama:11434   # docker compose 内
OLLAMA_MODEL=llama3.2
ANTHROPIC_API_KEY=                # 高精度が必要な場合のみ
HF_TOKEN=                         # HuggingFace モデルのダウンロード
```

### 1. データ取得

```bash
uv run data/download.py   # 国会議事録 500件を data/corpus/ に取得
```

### 2. ローカル実行

```bash
uv sync
uv run pytest -q          # テスト実行
docker compose up -d      # コンテナ起動（Ollama + backend + frontend）
```

### 3. フロントエンド

```bash
cd frontend
npm install
npm run dev               # localhost:3000
npm run test:e2e          # Playwright E2E テスト
```

### 4. AWS デプロイ（WARNING: 課金注意）

```bash
cd terraform
terraform init
terraform apply \
  -var="anthropic_api_key=YOUR_KEY" \
  -var="aws_region=ap-northeast-1" \
  -var="project_name=langgraphgraphrag-experiments"

# terraform output api_gateway_url を frontend/.env.local の API_URL に設定
# その後 Vercel へデプロイ

# WARNING: 実験後は必ず実行
terraform destroy
```

## Claude Code スキル

| スキル | コマンド | 説明 |
|--------|---------|------|
| setup-data | `/setup-data` | 国会議事録データ取得 |
| run-experiment | `/run-experiment` | 実験実行 |
| test-ui | `/test-ui` | Playwright E2E テスト |
| deploy-aws | `/deploy-aws` | AWS デプロイ（課金注意） |
| destroy-aws | `/destroy-aws` | WARNING: AWS リソース削除 |
| index-corpus | `/index-corpus` | OpenSearch Serverless へコーパスをインデックス |

## WARNING: COST ALERT

OpenSearch Serverless を使用する場合:

- **最小 2 OCU = 約 $1/時間の課金**が発生します
- 実験後は必ず以下を実行してください:

```bash
cd terraform && terraform destroy
```

## 参照

- Zenn 記事: https://zenn.dev/0h_n0/articles/f894fb3fa04a59
- 国会議事録 API: https://kokkai.ndl.go.jp/
- LangGraph: https://langchain-ai.github.io/langgraph/
- GraphRAG: https://microsoft.github.io/graphrag/
