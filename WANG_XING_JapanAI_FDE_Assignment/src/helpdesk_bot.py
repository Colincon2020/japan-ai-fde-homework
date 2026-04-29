"""パイプライン本体: 質問 → カテゴリ抽出 → 回答 → 批評 → 自動投稿。

# パイプライン
1. ルータ（gpt-5.4-mini 想定）でカテゴリ抽出
2. カテゴリで markdown ノレッジを絞り込み
3. 回答モデル（gpt-5.4 想定）でロール+few-shot 込みで回答生成
4. オプション: 批評モデルで自己チェック
5. 投稿先 Slack チャネル（カテゴリ別）に dry-run 投稿
"""
from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from typing import Any

from . import answerer, critic, poster, router
from .config import Config
from .kb import KbDocument, load_documents
from .llm_client import LlmClient


logger = logging.getLogger("helpdesk.pipeline")


@dataclass
class PipelineResult:
    question: str
    category: str
    keywords: list[str]
    docs: list[str]
    answer_text: str
    citations: list[str]
    confidence: float
    should_escalate: bool
    escalate_reason: str
    critic_verdict: str | None
    critic_issues: list[str]
    posted_channel: str
    posted_target: str
    used_mock: bool
    models: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def run(question: str, *, config: Config | None = None) -> PipelineResult:
    config = config or Config.from_env()
    llm = LlmClient(config)

    logger.info("=" * 70)
    logger.info("[受付] 質問: %s", question)
    # Step 1: カテゴリ抽出
    routed = router.route(question, llm=llm, config=config)

    # Step 2: ノレッジ参照
    docs: list[KbDocument] = load_documents(routed.category)
    logger.info("[ノレッジ参照] カテゴリ '%s' で %d 件のドキュメントをロード: %s",
                routed.category, len(docs), [d.filename for d in docs])

    # Step 3: 回答生成
    ans = answerer.answer(
        question,
        docs=docs,
        category=routed.category,
        keywords=routed.keywords,
        llm=llm,
        config=config,
    )

    # Step 4: 批評
    critic_verdict: str | None = None
    critic_issues: list[str] = []
    if config.enable_critic and not ans.should_escalate:
        rev = critic.review(
            question=question,
            answer_text=ans.answer,
            citations=ans.citations,
            docs=docs,
            llm=llm,
            config=config,
        )
        critic_verdict = rev.verdict
        critic_issues = rev.issues
        if not rev.should_publish:
            logger.info("[批評] 投稿不可と判断 → エスカレーションに降格")
            ans.should_escalate = True
            existing = ans.escalate_reason
            ans.escalate_reason = (existing + " / " if existing else "") + (
                f"批評モデルが verdict={rev.verdict} を返した（指摘: {', '.join(rev.issues) if rev.issues else 'なし'}）"
            )

    # Step 5: 投稿
    post_res = poster.post(
        category=routed.category,
        answer_text=ans.answer,
        citations=ans.citations,
        should_escalate=ans.should_escalate,
        confidence=ans.confidence,
    ) if config.auto_post else None

    used_mock = ans.used_mock or routed.used_mock

    if post_res:
        logger.info("[完了] 投稿先=%s（用途=%s）", post_res.channel, post_res.target)
    logger.info("=" * 70)

    # Step 6: 結果返却
    return PipelineResult(
        question=question,
        category=routed.category,
        keywords=routed.keywords,
        docs=[d.filename for d in docs],
        answer_text=ans.answer,
        citations=ans.citations,
        confidence=ans.confidence,
        should_escalate=ans.should_escalate,
        escalate_reason=ans.escalate_reason,
        critic_verdict=critic_verdict,
        critic_issues=critic_issues,
        posted_channel=post_res.channel if post_res else "(投稿無効)",
        posted_target=post_res.target if post_res else "skipped",
        used_mock=used_mock,
        models={
            "router": routed.model,
            "answerer": ans.model,
            "critic": config.model_critic if config.enable_critic else "(disabled)",
        },
    )
