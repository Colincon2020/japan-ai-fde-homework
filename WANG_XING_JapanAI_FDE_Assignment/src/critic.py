"""批評（オプション）: 別モデル/別呼び出しで回答の妥当性をチェック。

# 設計思想
- ユーザ要求: 「更に精度を高めたいなら、他の LLM を使って回答のチェックを行う」
- 安価モデル（gpt-5.4-mini 想定）で回答とノレッジの整合性を再確認する
- 不整合を検出した場合は should_publish=false を返し、最終的にエスカレーションへ降格
- 批評の結果も JSON で出して、後段の自動投稿の判断材料にする
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from .config import Config
from .kb import KbDocument
from .llm_client import LlmClient, parse_json_loose


logger = logging.getLogger("helpdesk.critic")


SYSTEM_PROMPT = (
    "あなたは社内ヘルプデスク AI の出力を検査する査読官です。\n"
    "提示されたノレッジ markdown と、AI が生成した回答を照合し、以下を判定してください。\n"
    "1. 回答中の数値・固有名詞・手順が KB に存在するか\n"
    "2. 廃止済み（archive / v2_legacy）の情報を引いていないか\n"
    "3. 法務に関する実質的な解釈を AI が独断で出していないか\n"
    "4. 出典として挙げられたファイル名は実在するか\n"
    "\n"
    "出力は JSON のみ。\n"
    "{\n"
    "  \"verdict\": \"ok\" | \"needs_human\" | \"reject\",\n"
    "  \"issues\": [\"指摘1\", \"指摘2\"],\n"
    "  \"should_publish\": true|false\n"
    "}\n"
    "verdict の基準: 完全に問題なし=ok / 微妙だが修正で済む=needs_human / 明確な誤りあり=reject。\n"
    "should_publish は ok のみ true。それ以外は false。\n"
)


@dataclass
class CriticResult:
    verdict: str
    issues: list[str]
    should_publish: bool
    used_mock: bool
    model: str


def _mock_critic(*, system: str, user: str) -> str:
    """mock 批評: 出典が空でないかだけ簡易確認する。"""
    if "\"citations\": []" in user:
        return (
            "{\"verdict\": \"needs_human\", \"issues\": [\"出典が空 (mock)\"], "
            "\"should_publish\": false}"
        )
    return "{\"verdict\": \"ok\", \"issues\": [], \"should_publish\": true}"


def review(
    *,
    question: str,
    answer_text: str,
    citations: list[str],
    docs: list[KbDocument],
    llm: LlmClient,
    config: Config,
) -> CriticResult:
    docs_block = "\n\n".join(d.as_prompt_block() for d in docs)
    user_prompt = (
        f"# 元の質問\n{question}\n"
        f"# 提示されたノレッジ\n{docs_block}\n"
        f"# AI 回答（生成済み）\n{answer_text}\n"
        f"# AI が出力した出典\n{', '.join(citations) if citations else '(なし)'}\n"
        "\n上記を検査し、指定の JSON で判定してください。"
    )
    logger.info("[批評] モデル %s で回答チェックを開始", config.model_critic)
    result = llm.chat(
        model=config.model_critic,
        system=SYSTEM_PROMPT,
        user=user_prompt,
        temperature=0.0,
        response_json=True,
        mock_fn=_mock_critic,
    )
    try:
        data = parse_json_loose(result.text)
    except ValueError as exc:
        logger.warning("[批評] JSON パース失敗 → 安全側で needs_human 扱い: %s", exc)
        data = {"verdict": "needs_human", "issues": [f"JSONパース失敗: {exc}"], "should_publish": False}
    out = CriticResult(
        verdict=str(data.get("verdict", "needs_human")),
        issues=list(data.get("issues", [])),
        should_publish=bool(data.get("should_publish", False)),
        used_mock=result.used_mock,
        model=result.model,
    )
    logger.info("[批評] 判定: %s / 投稿可否=%s / 指摘数=%d", out.verdict, out.should_publish, len(out.issues))
    return out
