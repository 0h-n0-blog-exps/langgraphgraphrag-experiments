# [DEBUG] ============================================================
# Agent   : architect
# Task    : Terraform + Docker + docker-compose 設定
# Created : 2026-02-23T22:54:39
# Updated : 2026-02-23
# [/DEBUG] ===========================================================

# =============================================================================
# アーキテクチャ:
#   source_type = search → OpenSearch Serverless を使用
#
#   [Vercel] Next.js フロント (無料 Hobby)
#       ↓ API_URL
#   [API Gateway HTTP API v2]
#       ↓
#   [Lambda] Python LangGraph×GraphRAG 検索コード
#       ├── [S3] 実験結果保存
#       └── [OpenSearch Serverless] GraphRAG インデックス検索
#
#   ⚠️ OpenSearch Serverless: 最小 2 OCU = 約 $1/時間
#      実験後は必ず terraform destroy を実行
# =============================================================================

# ---------------------------------------------------------------------------
# ランダムサフィックス（S3 バケット名のグローバル一意性確保）
# ---------------------------------------------------------------------------
resource "random_id" "suffix" {
  byte_length = 4
}

locals {
  name_prefix = var.project_name
  bucket_name = "${local.name_prefix}-results-${random_id.suffix.hex}"
}

# ---------------------------------------------------------------------------
# ECR リポジトリ（Lambda Container Image デプロイ用）
# ---------------------------------------------------------------------------
resource "aws_ecr_repository" "lambda_repo" {
  name                 = local.name_prefix
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  tags = {
    project    = var.project_name
    managed_by = "terraform"
  }
}

resource "aws_ecr_lifecycle_policy" "lambda_repo" {
  repository = aws_ecr_repository.lambda_repo.name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Keep last 5 images"
        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = 5
        }
        action = {
          type = "expire"
        }
      }
    ]
  })
}

# ---------------------------------------------------------------------------
# S3 バケット（実験結果保存）
# ---------------------------------------------------------------------------
resource "aws_s3_bucket" "results" {
  bucket = local.bucket_name

  tags = {
    project    = var.project_name
    managed_by = "terraform"
  }
}

resource "aws_s3_bucket_versioning" "results" {
  bucket = aws_s3_bucket.results.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "results" {
  bucket = aws_s3_bucket.results.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "results" {
  bucket = aws_s3_bucket.results.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "results" {
  bucket = aws_s3_bucket.results.id

  rule {
    id     = "expire-old-results"
    status = "Enabled"

    # filter は必須（空の filter = 全オブジェクトに適用）
    filter {}

    expiration {
      days = var.s3_results_retention_days
    }
  }
}

# ---------------------------------------------------------------------------
# OpenSearch Serverless（source_type = search）
# ⚠️ 最小 2 OCU = 約 $1/時間 → 実験後 terraform destroy 必須
# ---------------------------------------------------------------------------

# 暗号化ポリシー
resource "aws_opensearchserverless_security_policy" "encryption" {
  name        = "${local.name_prefix}-enc"
  type        = "encryption"
  description = "Encryption policy for ${local.name_prefix} collection"

  policy = jsonencode({
    Rules = [
      {
        ResourceType = "collection"
        Resource     = ["collection/${local.name_prefix}"]
      }
    ]
    AWSOwnedKey = true
  })
}

# ネットワークポリシー（Lambda からのアクセスを許可）
resource "aws_opensearchserverless_security_policy" "network" {
  name        = "${local.name_prefix}-net"
  type        = "network"
  description = "Network policy for ${local.name_prefix} collection"

  policy = jsonencode([
    {
      Rules = [
        {
          ResourceType = "collection"
          Resource     = ["collection/${local.name_prefix}"]
        },
        {
          ResourceType = "dashboard"
          Resource     = ["collection/${local.name_prefix}"]
        }
      ]
      AllowFromPublic = false
      SourceVPCEs     = []
    }
  ])
}

# データアクセスポリシー
resource "aws_opensearchserverless_access_policy" "data_access" {
  name        = "${local.name_prefix}-access"
  type        = "data"
  description = "Data access policy for Lambda to access ${local.name_prefix} collection"

  policy = jsonencode([
    {
      Rules = [
        {
          ResourceType = "index"
          Resource     = ["index/${local.name_prefix}/*"]
          Permission = [
            "aoss:CreateIndex",
            "aoss:DeleteIndex",
            "aoss:UpdateIndex",
            "aoss:DescribeIndex",
            "aoss:ReadDocument",
            "aoss:WriteDocument"
          ]
        },
        {
          ResourceType = "collection"
          Resource     = ["collection/${local.name_prefix}"]
          Permission = [
            "aoss:CreateCollectionItems",
            "aoss:DeleteCollectionItems",
            "aoss:UpdateCollectionItems",
            "aoss:DescribeCollectionItems"
          ]
        }
      ]
      Principal = [aws_iam_role.lambda_exec.arn]
    }
  ])
}

# OpenSearch Serverless コレクション
resource "aws_opensearchserverless_collection" "main" {
  name        = local.name_prefix
  type        = "VECTORSEARCH"
  description = "GraphRAG vector index for ${local.name_prefix}"

  # ポリシーが先に作成されてからコレクションを作成
  depends_on = [
    aws_opensearchserverless_security_policy.encryption,
    aws_opensearchserverless_security_policy.network,
  ]

  tags = {
    project    = var.project_name
    managed_by = "terraform"
  }
}

# ---------------------------------------------------------------------------
# IAM ロール（Lambda 実行ロール、最小権限）
# ---------------------------------------------------------------------------
data "aws_iam_policy_document" "lambda_assume_role" {
  statement {
    effect = "Allow"
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
    actions = ["sts:AssumeRole"]
  }
}

resource "aws_iam_role" "lambda_exec" {
  name               = "${local.name_prefix}-lambda-exec"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume_role.json

  tags = {
    project    = var.project_name
    managed_by = "terraform"
  }
}

# CloudWatch Logs 書き込み権限
resource "aws_iam_role_policy_attachment" "lambda_basic" {
  role       = aws_iam_role.lambda_exec.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# S3 実験結果バケットへのアクセス権限
data "aws_iam_policy_document" "lambda_s3_access" {
  statement {
    effect = "Allow"
    actions = [
      "s3:GetObject",
      "s3:PutObject",
      "s3:DeleteObject",
      "s3:ListBucket"
    ]
    resources = [
      aws_s3_bucket.results.arn,
      "${aws_s3_bucket.results.arn}/*"
    ]
  }
}

resource "aws_iam_role_policy" "lambda_s3" {
  name   = "${local.name_prefix}-lambda-s3"
  role   = aws_iam_role.lambda_exec.id
  policy = data.aws_iam_policy_document.lambda_s3_access.json
}

# OpenSearch Serverless アクセス権限
data "aws_iam_policy_document" "lambda_opensearch_access" {
  statement {
    effect = "Allow"
    actions = [
      "aoss:APIAccessAll"
    ]
    resources = [aws_opensearchserverless_collection.main.arn]
  }
}

resource "aws_iam_role_policy" "lambda_opensearch" {
  name   = "${local.name_prefix}-lambda-opensearch"
  role   = aws_iam_role.lambda_exec.id
  policy = data.aws_iam_policy_document.lambda_opensearch_access.json
}

# ---------------------------------------------------------------------------
# CloudWatch Logs グループ（明示的に定義、30 日保持）
# ---------------------------------------------------------------------------
resource "aws_cloudwatch_log_group" "lambda" {
  name              = "/aws/lambda/${local.name_prefix}"
  retention_in_days = var.log_retention_in_days

  tags = {
    project    = var.project_name
    managed_by = "terraform"
  }
}

# ---------------------------------------------------------------------------
# Lambda 関数（Container Image）
# ---------------------------------------------------------------------------
resource "aws_lambda_function" "main" {
  function_name = local.name_prefix
  role          = aws_iam_role.lambda_exec.arn
  package_type  = "Image"

  # ECR イメージ URI（初回は手動 push が必要。CI/CD で更新）
  image_uri = "${aws_ecr_repository.lambda_repo.repository_url}:latest"

  memory_size = var.lambda_memory_size
  timeout     = var.lambda_timeout

  # コスト管理 & スロットリング制御（-1 禁止）
  reserved_concurrent_executions = var.lambda_reserved_concurrency

  environment {
    variables = {
      S3_BUCKET_NAME         = aws_s3_bucket.results.bucket
      OPENSEARCH_ENDPOINT    = aws_opensearchserverless_collection.main.collection_endpoint
      ANTHROPIC_API_KEY      = var.anthropic_api_key
      LOG_LEVEL              = "INFO"
      POWERTOOLS_SERVICE_NAME = local.name_prefix
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.lambda,
    aws_iam_role_policy_attachment.lambda_basic,
  ]

  tags = {
    project    = var.project_name
    managed_by = "terraform"
  }
}

# Lambda の function URL を使う代わりに API Gateway HTTP API を使用
# （IAM 認証なし、パブリックアクセス: Vercel フロントから呼び出し可能）

# ---------------------------------------------------------------------------
# API Gateway HTTP API v2 + Lambda インテグレーション
# ---------------------------------------------------------------------------
resource "aws_apigatewayv2_api" "main" {
  name          = local.name_prefix
  protocol_type = "HTTP"
  description   = "LangGraph×GraphRAG hybrid search API"

  cors_configuration {
    # TODO(本番): allow_origins を Vercel の実 URL に限定すること（例: ["https://your-app.vercel.app"]）
    allow_origins = ["*"]
    allow_methods = ["GET", "POST", "OPTIONS"]
    allow_headers = ["Content-Type", "Authorization"]
    max_age       = 300
  }

  tags = {
    project    = var.project_name
    managed_by = "terraform"
  }
}

resource "aws_apigatewayv2_integration" "lambda" {
  api_id             = aws_apigatewayv2_api.main.id
  integration_type   = "AWS_PROXY"
  integration_uri    = aws_lambda_function.main.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "proxy" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "$default"
  target    = "integrations/${aws_apigatewayv2_integration.lambda.id}"
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.main.id
  name        = "$default"
  auto_deploy = true

  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.api_gateway.arn
    # format は必須（JSON 構造化ログ形式）
    format = jsonencode({
      requestId      = "$context.requestId"
      sourceIp       = "$context.identity.sourceIp"
      requestTime    = "$context.requestTime"
      protocol       = "$context.protocol"
      httpMethod     = "$context.httpMethod"
      resourcePath   = "$context.resourcePath"
      routeKey       = "$context.routeKey"
      status         = "$context.status"
      responseLength = "$context.responseLength"
      integrationErrorMessage = "$context.integrationErrorMessage"
    })
  }

  tags = {
    project    = var.project_name
    managed_by = "terraform"
  }
}

# API Gateway ログ用 CloudWatch Logs グループ
resource "aws_cloudwatch_log_group" "api_gateway" {
  name              = "/aws/apigateway/${local.name_prefix}"
  retention_in_days = var.log_retention_in_days

  tags = {
    project    = var.project_name
    managed_by = "terraform"
  }
}

# Lambda 実行を API Gateway に許可（最小権限: lambda:InvokeFunction のみ）
resource "aws_lambda_permission" "apigw" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.main.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.main.execution_arn}/*/*"
}
