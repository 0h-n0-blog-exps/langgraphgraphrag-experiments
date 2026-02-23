---
name: index-corpus
description: コーパスを OpenSearch Serverless へインデックスする（課金発生。search/GraphRAG 実験前に実行）
allowed-tools: Bash, Read
context: fork
---
コーパスを OpenSearch Serverless にインデックスします。

現在のコーパスファイル数: !`ls data/corpus/ 2>/dev/null | wc -l` 件

1. data/corpus/ のデータを確認
2. OpenSearch Serverless へのインデックス処理を実行
3. インデックス数を確認してレポート

OpenSearch Serverless は使用中に課金が発生します。
完了後は terraform destroy を実行してください。
