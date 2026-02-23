<!-- [DEBUG] ============================================================
Agent   : data_explorer
Task    : 国会議事録 API データ取得・サンプル生成
Created : 2026-02-23
Updated : 2026-02-23
[/DEBUG] ============================================================ -->

# データセット: 国会議事録

## データソース

- **提供元**: 国立国会図書館 (National Diet Library)
- **API**: 国会議事録検索システム API
- **エンドポイント**: `https://kokkai.ndl.go.jp/api/speech`
- **ドキュメント**: https://kokkai.ndl.go.jp/api.html

## ライセンス

国会議事録は国立国会図書館が提供するオープンデータです。

- **利用規約**: https://kokkai.ndl.go.jp/help/index.html
- **著作権**: 国立国会図書館
- **商用利用**: 可（出典明示が必要）
- **再配布**: 可（出典明示が必要）

## 引用方法

本データセットを利用する場合は、以下の形式で出典を明示してください。

```
出典: 国立国会図書館「国会議事録」(https://kokkai.ndl.go.jp/)
取得日: YYYY-MM-DD
```

## ディレクトリ構成

```
data/
├── README.md             # このファイル
├── download.py           # データ取得スクリプト
├── .gitignore            # corpus/ を git 管理対象外に設定
├── sample/
│   └── kokkai_sample.json  # 10件サンプル（git 管理対象）
└── corpus/               # 500件以上の本番データ（.gitignore 対象）
    └── .gitkeep          # ディレクトリ存在保持用
```

## データ形式

各ファイルは JSON Lines 形式または JSON 配列形式で保存されます。

### レコード構造 (speechRecord の各要素)

| フィールド名 | 型 | 説明 |
|---|---|---|
| speechID | string | 発言の一意識別子 |
| issueID | string | 議題 ID |
| imageKind | string | 画像種別 |
| searchObject | integer | 検索対象フラグ |
| session | integer | 国会会期番号 |
| nameOfHouse | string | 院名（衆議院 / 参議院） |
| nameOfMeeting | string | 委員会名 |
| issue | string | 議題番号 |
| date | string | 開催日付 (YYYY-MM-DD) |
| closing | string \| null | 閉会情報 |
| speechOrder | integer | 発言順序 |
| speaker | string | 発言者名 |
| speakerYomi | string \| null | 発言者読み仮名 |
| speakerGroup | string \| null | 発言者所属政党 |
| speakerPosition | string \| null | 発言者職位 |
| speakerRole | string \| null | 発言者役割 |
| speech | string | 発言内容本文 |
| startPage | integer | 開始ページ番号 |
| speechURL | string | 発言テキスト URL |
| meetingURL | string | 会議情報 URL |
| pdfURL | string \| null | PDF 版 URL |

## データ取得方法

```bash
# サンプル 10件取得（git 管理用）
uv run data/download.py --mode sample

# corpus 500件取得（.gitignore 対象）
uv run data/download.py --mode corpus

# すべて取得
uv run data/download.py
```

## 注意事項

- API レートリミット: 過度なリクエストは避けること
- corpus/ ディレクトリは `.gitignore` により git 管理対象外
- sample/ ディレクトリは git 管理対象（横比較用の共通コーパス 10件）
- 再実行しても既存ファイルはスキップされる（冪等性あり）
