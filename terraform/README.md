<!-- [DEBUG] ============================================================
Agent   : architect
Task    : Terraform + Docker + docker-compose 設定
Created : 2026-02-23T22:54:39
Updated : 2026-02-23T22:54:39
[/DEBUG] ============================================================ -->

# Terraform — LangGraph×GraphRAG 実験インフラ

LangGraph×GraphRAGハイブリッド検索実験のための AWS インフラ定義です。

## アーキテクチャ

```
[Vercel] Next.js フロント (無料 Hobby)
    ↓ API_URL
[API Gateway HTTP API v2]
    ↓
[Lambda] Python LangGraph×GraphRAG 検索コード
    ├── [S3] 実験結果保存
    └── [OpenSearch Serverless] GraphRAG インデックス（ベクトル検索）
```

## ⚠️ COST ALERT

**OpenSearch Serverless を使用します:**

| リソース | 最小コスト |
|---|---|
| OpenSearch Serverless (2 OCU 最小) | 約 $0.48/時間 × 2 = **約 $1/時間** |
| Lambda | アイドル時 $0（リクエスト課金） |
| S3 | 約 $0（実験データ量） |
| API Gateway HTTP API | $1/100万リクエスト |

**実験後は必ず `terraform destroy` を実行してください。**
放置すると月額 $700+ の請求が発生します。

## 前提条件

- Terraform >= 1.5
- AWS CLI 設定済み (`aws configure`)
- Docker + AWS ECR へのプッシュ権限

## デプロイ手順

### 1. ECR へ Lambda イメージをプッシュ

```bash
# ECR ログイン（リージョンを適宜変更）
aws ecr get-login-password --region ap-northeast-1 | \
  docker login --username AWS --password-stdin \
  $(aws sts get-caller-identity --query Account --output text).dkr.ecr.ap-northeast-1.amazonaws.com

# Lambda ステージをビルド & プッシュ
docker build --target lambda -t langgraphgraphrag-experiments:lambda .
docker tag langgraphgraphrag-experiments:lambda \
  $(terraform output -raw ecr_repository_url):latest
docker push $(terraform output -raw ecr_repository_url):latest
```

### 2. Terraform 初期化 & デプロイ

```bash
cd terraform
terraform init
terraform plan -var="anthropic_api_key=YOUR_KEY"
terraform apply -var="anthropic_api_key=YOUR_KEY"
```

### 3. Vercel に API_URL を設定

```bash
terraform output api_gateway_url
vercel env add API_URL production
# 出力された URL を入力
```

## 停止・コスト停止手順（必須）

**実験終了後は必ず実行:**

```bash
cd terraform
terraform destroy -var="anthropic_api_key=dummy"
```

## ローカル開発

### コンテナ起動

```bash
docker compose build
docker compose up -d
docker compose ps
```

### Terraform 構文確認

```bash
cd terraform
terraform init -backend=false
terraform validate
terraform plan -input=false \
  -var="anthropic_api_key=dummy" \
  -var="aws_region=us-east-1" \
  -var="project_name=langgraphgraphrag-experiments"
```

### 停止

```bash
docker compose down
```

## 環境変数

| 変数名 | ローカル開発 | 本番（AWS） | 説明 |
|---|---|---|---|
| `API_URL` | **設定不要**（docker compose が `http://backend:9000` を自動注入） | `terraform output api_gateway_url` を Vercel 環境変数に設定 | Next.js → backend の接続先 |
| `ANTHROPIC_API_KEY` | `.env` に設定（任意、ローカルモデル優先） | `terraform plan/apply` 時に `-var="anthropic_api_key=xxx"` | Anthropic API 認証キー |
| `OLLAMA_HOST` | **設定不要**（docker compose が `http://ollama:11434` を自動注入） | N/A（Lambda では使用しない） | Ollama サーバー接続先 |
| `OLLAMA_MODEL` | `.env` で設定（デフォルト: `llama3.2`） | N/A | 使用するローカル LLM モデル |

### ローカル開発での API_URL

`API_URL` は docker-compose.yml の `environment` セクションで自動設定されます:

```yaml
frontend:
  environment:
    - API_URL=http://backend:9000   # docker compose が自動注入
```

手動で `.env.local` を作成する必要はありません。

### 本番デプロイ後の API_URL 設定

```bash
cd terraform && terraform apply -var="anthropic_api_key=YOUR_KEY"
terraform output api_gateway_url   # URL を確認
vercel env add API_URL production   # URL を Vercel に設定
```

## リソース一覧

| リソース | 名前 | 備考 |
|---|---|---|
| ECR | `langgraphgraphrag-experiments` | Lambda コンテナイメージ |
| Lambda | `langgraphgraphrag-experiments` | 予約済み同時実行: 5 |
| API Gateway | `langgraphgraphrag-experiments` | HTTP API v2 |
| S3 | `langgraphgraphrag-experiments-results-<suffix>` | 実験結果（90 日で自動削除） |
| OpenSearch Serverless | `langgraphgraphrag-experiments` | VECTORSEARCH タイプ |
| CloudWatch Logs | `/aws/lambda/langgraphgraphrag-experiments` | 30 日保持 |
