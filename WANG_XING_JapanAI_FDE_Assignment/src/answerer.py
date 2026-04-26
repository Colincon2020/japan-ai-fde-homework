"""回答生成（Step2）: 高精度モデルでカテゴリ別 markdown と質問から回答を作る。

# 設計思想
- 高精度モデル（gpt-5.4 想定）に**カテゴリで絞ったノレッジ markdown**と質問を投入
- システムプロンプトで AI のロール、回答スタイル、エスカレーション基準を指定
- few-shot として `faq_examples.md` の良い例を流し込む
- 法務カテゴリは「実質回答禁止」のハードルール（PDFに明記）。手続き案内のみ可
- 出力は JSON。`{ answer, citations, confidence, should_escalate, escalate_reason }`
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from .config import Config
from .kb import KbDocument, load_index
from .llm_client import LlmClient, parse_json_loose


logger = logging.getLogger("helpdesk.answerer")


SYSTEM_PROMPT = (
    "あなたはソラマチ不動産（不動産管理会社・社員800名）の「社内ヘルプデスク 一次対応 AI」です。\n"
    "総務・法務・IT に関する社内問い合わせに対し、以下のルールで回答します。\n"
    "\n"
    "# 回答ルール（厳守）\n"
    "1. 回答は提示されたノレッジベース markdown の内容のみを根拠とすること。推測・常識補完を禁止。\n"
    "2. 数値（金額・日数・期限）は KB に書かれた値をそのまま引用すること。\n"
    "3. 必ず末尾に '出典:' でファイル名と該当章を示すこと。\n"
    "4. KB に該当情報がない、または不確実な場合は **should_escalate=true** を返し、人間担当者に回す。\n"
    "5. 法務カテゴリの質問は「手続き案内」（依頼方法・所要日数・連絡先など）以外の実質的解釈に踏み込まない。\n"
    "   契約条文の意味・有利不利・修正の妥当性などは必ず should_escalate=true（理由: 法務部判断が必要）。\n"
    "6. 旧版（archive/ や v2_legacy）の値を引かない。質問者が旧額を前提にしていたら現行値を案内し、改定経緯を1文で添える。\n"
    "7. 回答トーン: 丁寧・簡潔・箇条書き優先。前置きの挨拶は不要。\n"
    "\n"
    "# 出力フォーマット（必ず JSON）\n"
    "{\n"
    "  \"answer\": \"回答本文（Markdown 可）\",\n"
    "  \"citations\": [\"<filename>\", ...],\n"
    "  \"confidence\": 0.0〜1.0,\n"
    "  \"should_escalate\": true|false,\n"
    "  \"escalate_reason\": \"エスカレーション理由（しない場合は空文字）\"\n"
    "}\n"
)


@dataclass
class AnswererResult:
    answer: str
    citations: list[str]
    confidence: float
    should_escalate: bool
    escalate_reason: str
    used_mock: bool
    model: str
    raw_text: str


def _build_user_prompt(question: str, docs: list[KbDocument], category: str, keywords: list[str]) -> str:
    docs_block = "\n\n".join(d.as_prompt_block() for d in docs)
    return (
        f"# カテゴリ\n{category}\n"
        f"# 検索キーワード\n{', '.join(keywords) if keywords else '(なし)'}\n"
        f"# 利用可能なノレッジベース\n{docs_block}\n"
        f"\n# 質問\n{question}\n"
        "\n上記ノレッジのみを根拠に、指定の JSON フォーマットで回答してください。"
    )


def _mock_answerer(question: str, docs: list[KbDocument], category: str) -> str:
    """API 不通時の決定論回答（評価者が API キー無しでも挙動を確認できるように）。"""

    def _pack(answer: str, citations: list[str], confidence: float,
              should_escalate: bool, escalate_reason: str) -> str:
        return json.dumps(
            {
                "answer": answer,
                "citations": citations,
                "confidence": confidence,
                "should_escalate": should_escalate,
                "escalate_reason": escalate_reason,
            },
            ensure_ascii=False,
        )

    if category == "法務":
        return _pack(
            "契約内容の解釈・条文の意味判断は法務部の領域のため、こちらでは回答できません。"
            "法務部 鈴木さん（内線3301 / Slack #legal-inquiry）にお回しします。",
            ["legal_contract_review_flow.md"],
            0.95,
            True,
            "法務カテゴリは PDF 規程により AI 回答禁止 (mock)",
        )

    q = question
    q_lower = q.lower()
    is_jp_amount_q = "いくら" in q or "金額" in q or "上限" in q or "?" in q or "？" in q

    if "宿泊" in q and is_jp_amount_q:
        return _pack(
            "宿泊費の上限は地域区分制です（v3.0より）。東京都23区・大阪市は 12,000円、"
            "政令指定都市は 11,000円、その他地域は 10,000円。\n出典: soumu_travel_expense_v3.md 第6条",
            ["soumu_travel_expense_v3.md"],
            0.9,
            False,
            "",
        )

    if "日当" in q or ("出張" in q and is_jp_amount_q):
        return _pack(
            "国内日帰りの日当は **2,500円** です（出張旅費規程 v3.0、2025年4月1日改定）。"
            "国内宿泊は3,500円/日、海外は5,000円/日。\n"
            "なお 2025年3月31日までは旧規程で3,000円でした。\n出典: soumu_travel_expense_v3.md 第4条",
            ["soumu_travel_expense_v3.md"],
            0.9,
            False,
            "",
        )

    if "vpn" in q_lower:
        return _pack(
            "以下を順に確認してください:\n"
            "1. FortiClient のバージョンが v7.2 以上か\n"
            "2. Wi-Fi の接続状態（公衆 Wi-Fi は禁止）\n"
            "3. ファイアウォール / ウイルス対策の VPN ブロック\n"
            "4. エラーコード: E-101=認証失敗 / E-201=証明書無効 / E-401=同時接続超過（1アカウント1台）\n"
            "解決しない場合は IT ヘルプデスク（内線4423 / #it-helpdesk）へ。\n"
            "出典: it_vpn_connection_guide.md セクション5・8",
            ["it_vpn_connection_guide.md"],
            0.85,
            False,
            "",
        )

    if "経費精算" in q or "経費" in q:
        return _pack(
            "現行は **freee 会計** をお使いください。旧『楽楽精算』は 2025年3月末で廃止され freee に統合されています。\n"
            "出典: it_internal_systems_list.md 第3節",
            ["it_internal_systems_list.md"],
            0.9,
            False,
            "",
        )

    return _pack(
        "該当する情報をノレッジベース内で確認できませんでした。担当部署にお回しします。",
        [],
        0.2,
        True,
        "KB に該当情報なし (mock)",
    )


def answer(
    question: str,
    *,
    docs: list[KbDocument],
    category: str,
    keywords: list[str],
    llm: LlmClient,
    config: Config,
) -> AnswererResult:
    """高精度モデルで回答を生成する。"""
    logger.info("[回答] モデル %s で回答生成を開始（カテゴリ=%s, ドキュメント=%d 件）",
                config.model_answerer, category, len(docs))

    if not docs and category != "その他":
        logger.warning("[回答] カテゴリ '%s' に紐づくドキュメントが見つかりません", category)

    user_prompt = _build_user_prompt(question, docs, category, keywords)
    result = llm.chat(
        model=config.model_answerer,
        system=SYSTEM_PROMPT,
        user=user_prompt,
        temperature=0.1,
        response_json=True,
        mock_fn=lambda system, user: _mock_answerer(question, docs, category),
    )

    try:
        data = parse_json_loose(result.text)
    except ValueError as exc:
        logger.warning("[回答] JSON パース失敗 → エスカレーション: %s", exc)
        data = {
            "answer": result.text,
            "citations": [],
            "confidence": 0.0,
            "should_escalate": True,
            "escalate_reason": f"回答 JSON のパースに失敗: {exc}",
        }

    index = load_index()
    if category in index.force_escalate_categories:
        logger.info("[回答] '%s' は強制エスカレーション対象 → should_escalate=true を上書き", category)
        data["should_escalate"] = True
        existing_reason = data.get("escalate_reason") or ""
        data["escalate_reason"] = (
            (existing_reason + " / " if existing_reason else "")
            + f"{category} カテゴリは規程上 AI 直接回答を禁止しているため、AI 出力は下書きとして人間が確認"
        )

    out = AnswererResult(
        answer=str(data.get("answer", "")),
        citations=list(data.get("citations", [])),
        confidence=float(data.get("confidence", 0.0)),
        should_escalate=bool(data.get("should_escalate", False)),
        escalate_reason=str(data.get("escalate_reason", "")),
        used_mock=result.used_mock,
        model=result.model,
        raw_text=result.text,
    )
    logger.info("[回答] 生成完了: 信頼度=%.2f / エスカレーション=%s", out.confidence, out.should_escalate)
    return out
