# kintone REST API Mock Specification

本ドキュメントはソラマチ管理で利用している kintone の REST API のサブセット仕様です。
プロトタイプ実装にあたり、この仕様をもとにモック実装を行ってください。

## Authentication

すべてのリクエストに以下のヘッダーが必要です。

```
X-Cybozu-API-Token: {api_token}
```

トークンはアプリごとに発行されます。物件管理アプリの App ID は `1` です。

## Base URL

```
https://soramachi-re.cybozu.com/k/v1/
```

---

## Endpoints

### GET /records.json

レコードの一覧取得。

**Query Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| app | integer | Yes | App ID |
| query | string | No | 検索クエリ（後述） |
| fields | string[] | No | 取得するフィールドコードの配列 |
| totalCount | boolean | No | `true` にするとレスポンスに totalCount が含まれる |

**Query Syntax:**

```
フィールドコード 演算子 "値"
```

演算子: `=`, `!=`, `>`, `<`, `>=`, `<=`, `like`, `in`, `not in`

複合条件: `and`, `or` で結合

ソート: `order by フィールドコード asc/desc`

例:
```
管理ステータス = "管理中" and 築年 < 2000 order by レコード番号 asc
```

**Response:**

```json
{
  "records": [
    {
      "レコード番号": {"type": "RECORD_NUMBER", "value": "1"},
      "物件ID": {"type": "SINGLE_LINE_TEXT", "value": "MR-001"},
      "物件名": {"type": "SINGLE_LINE_TEXT", "value": "ソラマチマンションA1"},
      "所在地": {"type": "SINGLE_LINE_TEXT", "value": "東京都港区..."},
      "築年": {"type": "NUMBER", "value": "2005"},
      "管理ステータス": {"type": "DROP_DOWN", "value": "管理中"}
    }
  ]
}
```

**注意:** 各フィールドの値は `{"type": "...", "value": "..."}` の形式でラップされています。

**ページネーション:** `limit` と `offset` パラメータで制御します。デフォルトの挙動は... 
<!-- TODO: デフォルト値を確認する。たぶん100件だと思うが未検証 -->

---

### POST /record.json

レコードの新規登録。

**Request Body:**

```json
{
  "app": 1,
  "record": {
    "物件ID": {"value": "MR-201"},
    "物件名": {"value": "ソラマチハイツZ1"},
    "所在地": {"value": "東京都目黒区..."},
    "構造": {"value": "鉄筋コンクリート造"},
    "築年": {"value": "2020"},
    "階数": {"value": "8"},
    "総戸数": {"value": "24"},
    "専有面積_m2": {"value": "350.5"},
    "管理ステータス": {"value": "契約準備中"},
    "担当者": {"value": "佐藤"}
  }
}
```

**Response (Success):**

```json
{"id": "201", "revision": "1"}
```

**Response (Error):**
HTTP 400 or 409。エラーレスポンスの形式は... 
<!-- 開発環境で確認が必要。本番環境と異なる可能性あり -->

---

### PUT /record.json

既存レコードの更新。

**Request Body:**

```json
{
  "app": 1,
  "id": 201,
  "record": {
    "管理ステータス": {"value": "管理中"}
  }
}
```

更新時は変更するフィールドのみ指定すれば OK。

**revision による楽観ロック:** `revision` パラメータを指定すると、指定したリビジョンと現在のリビジョンが一致する場合のみ更新が実行されます。省略時は... 
<!-- 省略時の挙動は？ 強制更新？ それともエラー？ サイボウズのドキュメントで要確認 -->

---

### PUT /records.json

複数レコードの一括更新。

**Request Body:**

```json
{
  "app": 1,
  "records": [
    {
      "id": 1,
      "record": {
        "管理ステータス": {"value": "管理終了"}
      }
    },
    {
      "id": 2,
      "record": {
        "管理ステータス": {"value": "管理終了"}
      }
    }
  ]
}
```

一度に更新できる件数の上限は... 
<!-- 100件？ 要確認 -->

---

## フィールド一覧（物件管理アプリ）

| フィールドコード | フィールドタイプ | 説明 |
|----------------|----------------|------|
| レコード番号 | RECORD_NUMBER | 自動採番 |
| 物件ID | SINGLE_LINE_TEXT | MR-XXX 形式 |
| 物件名 | SINGLE_LINE_TEXT | |
| 所在地 | SINGLE_LINE_TEXT | |
| 構造 | DROP_DOWN | 鉄筋コンクリート造 / 鉄骨造 / 木造 / 鉄骨鉄筋コンクリート造 |
| 築年 | NUMBER | 西暦 |
| 階数 | NUMBER | |
| 総戸数 | NUMBER | |
| 専有面積_m2 | NUMBER | |
| 管理ステータス | DROP_DOWN | 管理中 / 空室 / 契約準備中 / 管理終了 |
| 担当者 | SINGLE_LINE_TEXT | |
| 登録日 | DATE | |

---

## Rate Limit

APIリクエストのレートリミットが適用されます。
具体的な閾値は... 
<!-- サイボウズ公式: https://cybozu.dev/ja/kintone/docs/overview/rate-limit/ を参照 -->
<!-- 本番運用時に要確認。開発環境では緩い設定のはず -->

---

## Known Issues

1. `like` 演算子で部分一致検索する場合、日本語の全角・半角の扱いが不安定なことがある
2. `ORDER BY` で複数フィールドを指定した場合の動作が undocumented
3. `totalCount` は `query` を指定しない場合にのみ正確な値を返す（制約かバグか不明）
