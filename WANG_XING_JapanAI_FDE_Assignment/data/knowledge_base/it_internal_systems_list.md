# 社内システム一覧

- **文書番号**: IT-REF-001
- **管理部門**: 情報システム部
- **最終更新**: 2024年12月10日
- **カテゴリ**: IT
- **ステータス**: 現行

---

## 1. 基幹系システム

| システム名 | 用途 | 管理部門 | ベンダー |
|---|---|---|---|
| Salesforce | 顧客管理・商談管理 | 情報システム部 | Salesforce, Inc. |
| kintone | 物件管理 | 情報システム部 | サイボウズ |
| SmartHR | 人事労務・勤怠・給与 | 人事部 | SmartHR, Inc. |
| **freee 会計** | **会計・経費精算（現行）** | 経理部 | freee |

## 2. コミュニケーション系

| システム名 | 用途 | 管理部門 | ライセンス |
|---|---|---|---|
| Slack | 社内チャット | 情報システム部 | Business+（800名） |
| Box | ファイル共有 | 情報システム部 | Business Plus |
| Google Workspace | メール・カレンダー | 情報システム部 | Business Standard |
| Zoom | Web 会議 | 情報システム部 | Business（50ライセンス） |

## 3. 業務支援系

| システム名 | 用途 | 管理部門 | 備考 |
|---|---|---|---|
| SUUMO 業者間 | 物件情報流通 | 営業部 | 外部サービス |
| いえらぶ | 物件管理・入居者対応 | 管理部 | 外部サービス |
| 楽楽精算 | 経費精算（**旧システム**） | 経理部 | **2025年3月末で廃止 → freee に統合** |

> **経費精算に関する重要事項**: 「経費精算ってどのシステム？」と聞かれた場合は、**現行の `freee 会計`** を案内すること。`楽楽精算` は 2025年3月末で廃止済み。

## 4. 拠点別システム構成

- **本社（東京）**: Salesforce / kintone / Box / Slack / Google Workspace / SmartHR / freee
- **大阪支店**: Salesforce / kintone / Box / Slack / Google Workspace
- **名古屋支店**: Salesforce / kintone / Box / Slack / Google Workspace
- **福岡支店**: kintone / Box / Slack / Google Workspace（Salesforce は 2025 Q2 導入予定）
- **札幌支店**: kintone / Box / Slack（Google Workspace 移行中、ネットワーク帯域が原因で遅延）
- **仙台営業所**: Box / Slack のみ（kintone は本社経由）

## 5. ネットワーク構成
- 本社に FortiGate FW を設置、各拠点は IPsec VPN で本社接続
- 帯域: 本社 1Gbps / 拠点 100Mbps（札幌のみ 50Mbps、増速申請中）
