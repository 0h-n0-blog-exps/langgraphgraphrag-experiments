# [DEBUG] ============================================================
# Agent   : architect
# Task    : Terraform + Docker + docker-compose 設定
# Created : 2026-02-23T22:54:39
# Updated : 2026-02-23T22:54:39
# [/DEBUG] ===========================================================

# 必須出力: API Gateway URL（Vercel 環境変数 API_URL に設定する）
output "api_gateway_url" {
  description = "API Gateway HTTP API のエンドポイント URL。Vercel の API_URL 環境変数に設定する"
  value       = aws_apigatewayv2_api.main.api_endpoint
}

output "lambda_function_name" {
  description = "Lambda 関数名"
  value       = aws_lambda_function.main.function_name
}

output "ecr_repository_url" {
  description = "ECR リポジトリ URL。docker push の宛先として使用"
  value       = aws_ecr_repository.lambda_repo.repository_url
}

output "s3_bucket_name" {
  description = "実験結果保存用 S3 バケット名"
  value       = aws_s3_bucket.results.bucket
}

output "opensearch_collection_endpoint" {
  description = "OpenSearch Serverless コレクションエンドポイント"
  value       = aws_opensearchserverless_collection.main.collection_endpoint
}

output "opensearch_collection_arn" {
  description = "OpenSearch Serverless コレクション ARN"
  value       = aws_opensearchserverless_collection.main.arn
}
