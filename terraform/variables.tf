# [DEBUG] ============================================================
# Agent   : architect
# Task    : Terraform + Docker + docker-compose 設定
# Created : 2026-02-23T22:54:39
# Updated : 2026-02-23T22:54:39
# [/DEBUG] ===========================================================

variable "aws_region" {
  description = "AWS リージョン（例: ap-northeast-1）"
  type        = string
  default     = "ap-northeast-1"
}

variable "project_name" {
  description = "プロジェクト名。全リソースのタグ・名前プレフィックスに使用"
  type        = string
  default     = "langgraphgraphrag-experiments"
}

variable "anthropic_api_key" {
  description = "Anthropic API キー。高精度推論が必要な場合に使用。Lambda 環境変数として渡される"
  type        = string
  sensitive   = true
  # default なし（secrets 変数には default を設定しない）
}

variable "lambda_memory_size" {
  description = "Lambda 関数のメモリサイズ（MB）。LangGraph+GraphRAG の処理に十分な値を設定"
  type        = number
  default     = 1024
}

variable "lambda_timeout" {
  description = "Lambda 関数のタイムアウト（秒）。GraphRAG インデックス検索の最大待機時間"
  type        = number
  default     = 300
}

variable "lambda_reserved_concurrency" {
  description = "Lambda の予約済み同時実行数。コスト管理とスロットリングのために明示設定（-1 禁止）"
  type        = number
  default     = 5
}

variable "s3_results_retention_days" {
  description = "S3 実験結果バケットのライフサイクルルール：オブジェクトの有効期限（日数）"
  type        = number
  default     = 90
}

variable "log_retention_in_days" {
  description = "CloudWatch Logs グループのログ保持期間（日数）"
  type        = number
  default     = 30
}

variable "opensearch_data_ocus" {
  description = "OpenSearch Serverless データノードの OCU 数（最小 1）。⚠️ コスト注意: 1 OCU ≈ $0.24/時間"
  type        = number
  default     = 1
}

variable "opensearch_search_ocus" {
  description = "OpenSearch Serverless 検索ノードの OCU 数（最小 1）。⚠️ コスト注意: 1 OCU ≈ $0.24/時間"
  type        = number
  default     = 1
}
