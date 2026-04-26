"""自動投稿（Step5）: 該当アプリ（Slack 想定）に回答を投稿する。

# 設計思想
- PoC では実 Slack には投稿せず、`results/auto_post_log.jsonl` に追記する dry-run 実装
- 本番では `chat.postMessage` で `#helpdesk-bot` などに投稿する想定
- カテゴリ別の宛先チャネルもここで決める（`#it-helpdesk`, `#general-affairs`, `#legal-inquiry`）
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from pathlib import Path

from .config import RESULTS_DIR


logger = logging.getLogger("helpdesk.poster")


CATEGORY_TO_CHANNEL = {
    "IT": "#it-helpdesk",
    "総務": "#general-affairs",
    "法務": "#legal-inquiry",
    "その他": "#helpdesk",
}

JST = timezone(timedelta(hours=9))


@dataclass
class PostResult:
    posted: bool
    channel: str
    timestamp: str
    target: str  # "answer-channel" or "escalation"


def post(
    *,
    category: str,
    answer_text: str,
    citations: list[str],
    should_escalate: bool,
    confidence: float,
    out_dir: Path = RESULTS_DIR,
    dry_run: bool = True,
) -> PostResult:
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "auto_post_log.jsonl"

    if should_escalate:
        channel = CATEGORY_TO_CHANNEL.get(category, "#helpdesk") + " (担当者メンション付き)"
        target = "escalation"
    else:
        channel = CATEGORY_TO_CHANNEL.get(category, "#helpdesk")
        target = "answer-channel"

    ts = datetime.now(JST).isoformat()
    entry = {
        "timestamp": ts,
        "channel": channel,
        "target": target,
        "category": category,
        "confidence": confidence,
        "citations": citations,
        "text": answer_text,
        "dry_run": dry_run,
    }

    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    if dry_run:
        logger.info("[自動投稿:dry-run] 宛先=%s / 投稿可否=%s に %d 文字を記録", channel, target, len(answer_text))
    else:  # pragma: no cover
        logger.info("[自動投稿] 宛先=%s に投稿しました", channel)

    return PostResult(posted=True, channel=channel, timestamp=ts, target=target)
