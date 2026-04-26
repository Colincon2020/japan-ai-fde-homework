"""ルータ（Step1）: 質問からカテゴリとキーワードを抽出する。

# 設計思想
- ここは**安価モデル（gpt-5.4-mini 想定）**で十分。月3000件×トークン量を考えるとコスト効果が大きい
- 出力は JSON で固定。下流で機械的にカテゴリ→ノレッジ参照ファイルにマップする
- mock 時はキーワードベースのルールでカテゴリを決定（評価者が API キー無しでも動かせるように）
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from .config import CATEGORIES, Config
from .llm_client import LlmClient, parse_json_loose


logger = logging.getLogger("helpdesk.router")


SYSTEM_PROMPT = (
    "あなたはソラマチ不動産 社内ヘルプデスクのトリアージ AI です。\n"
    "ユーザの質問を読み、以下のいずれか1つのカテゴリに分類してください: IT / 総務 / 法務 / その他。\n"
    "また、検索に有効なキーワードを 3〜6 個、日本語で抽出してください。\n"
    "必ず JSON で応答すること。\n"
    "{\n"
    "  \"category\": \"IT\" | \"総務\" | \"法務\" | \"その他\",\n"
    "  \"keywords\": [\"...\", \"...\"],\n"
    "  \"reason\": \"なぜそのカテゴリか1文\"\n"
    "}\n"
    "判断材料の例:\n"
    "- IT: VPN・パスワード・Slack・Box・PC・kintone・社内システム\n"
    "- 総務: 出張・経費・日当・宿泊・慶弔・申請\n"
    "- 法務: 契約・NDA・レビュー・覚書・解約・損害賠償\n"
    "- その他: 上記いずれにも該当しない、または判断不能\n"
)


@dataclass
class RouterResult:
    category: str
    keywords: list[str]
    reason: str
    used_mock: bool
    model: str


def _mock_router(*, system: str, user: str) -> str:
    """API 不通時の決定論ルータ。"""
    text = user
    rules: list[tuple[str, list[str]]] = [
        ("法務", ["契約", "NDA", "覚書", "レビュー", "解約", "損害賠償", "雛形", "取引先"]),
        ("IT", ["VPN", "vpn", "Slack", "slack", "Box", "box", "PC", "kintone", "アカウント", "パスワード", "Wi-Fi", "Wifi", "wifi"]),
        ("総務", ["出張", "日当", "宿泊", "経費", "精算", "慶弔", "祝い", "申請", "グリーン車", "タクシー", "結婚"]),
    ]
    for cat, kws in rules:
        hit = [kw for kw in kws if kw.lower() in text.lower()]
        if hit:
            keywords = hit[:6]
            payload = {
                "category": cat,
                "keywords": keywords,
                "reason": f"質問文に '{keywords[0]}' を含むため (mock)",
            }
            return json.dumps(payload, ensure_ascii=False)
    return json.dumps(
        {
            "category": "その他",
            "keywords": [],
            "reason": "カテゴリに紐づくキーワードを検出できなかった (mock)",
        },
        ensure_ascii=False,
    )


def route(question: str, *, llm: LlmClient, config: Config) -> RouterResult:
    """カテゴリ抽出（軽量モデル）。"""
    logger.info("[ルータ] 質問のカテゴリ抽出を開始: %s", question)
    result = llm.chat(
        model=config.model_router,
        system=SYSTEM_PROMPT,
        user=question,
        temperature=0.0,
        response_json=True,
        mock_fn=_mock_router,
    )
    try:
        data = parse_json_loose(result.text)
    except ValueError as exc:
        logger.warning("[ルータ] JSON パース失敗 → その他に倒す: %s", exc)
        data = {"category": "その他", "keywords": [], "reason": f"JSONパース失敗: {exc}"}

    category = data.get("category", "その他")
    if category not in CATEGORIES:
        logger.warning("[ルータ] 想定外カテゴリ '%s' → その他に正規化", category)
        category = "その他"

    keywords = list(data.get("keywords", []))[:6]
    reason = str(data.get("reason", ""))
    logger.info("[ルータ] 判定: カテゴリ=%s / キーワード=%s / 根拠=%s", category, keywords, reason)
    return RouterResult(
        category=category,
        keywords=keywords,
        reason=reason,
        used_mock=result.used_mock,
        model=result.model,
    )
