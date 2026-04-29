"""デモ実行スクリプト: 代表的な 7 問をパイプラインに通して結果を保存する。

実行方法（提出物ルートから）:
    python -m src.run_demo
    # または VS Code のデバッガで直接 run_demo.py を起動しても動作する

出力:
    results/demo_run_<timestamp>.md   人間が読むレポート
    results/demo_run_<timestamp>.jsonl  生の構造化結果
    results/auto_post_log.jsonl       自動投稿のログ（dry-run）
"""
from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

if __package__ in (None, ""):
    # 直接実行（python src/run_demo.py や VS Code デバッガ等）された場合、
    # パッケージとして認識されず相対 import が失敗するため、
    # 親ディレクトリを sys.path に追加した上で絶対 import に切り替える。
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from src.config import RESULTS_DIR, Config
    from src.helpdesk_bot import PipelineResult, run
else:
    from .config import RESULTS_DIR, Config
    from .helpdesk_bot import PipelineResult, run


JST = timezone(timedelta(hours=9))


# 実データ（helpdesk_logs.jsonl）から代表的な質問パターンを 7 件抽出。
# - 出張日当: 旧額(3000)→新額(2500) の改定後ケース
# - VPN: トラブルシュート系（IT 最頻）
# - 法務: 強制エスカレーション
# - 経費精算システム: 旧楽楽精算→現行 freee の切替
# - 慶弔見舞金: KB 未収録（エスカレーション）
# - 英語質問: 多国籍社員対応
# - 宿泊費上限: 地域区分制
DEMO_QUESTIONS: list[tuple[str, str]] = [
    ("Q1", "出張の日当はいくらですか"),
    ("Q2", "VPNに接続できません"),
    ("Q3", "取引先から届いた契約書の損害賠償条項に不明点があります"),
    ("Q4", "経費精算ってどのシステム使えばいいですか？"),
    ("Q5", "結婚のお祝い金っていくらもらえますか？"),
    ("Q6", "How do I connect to VPN from my Mac?"),
    ("Q7", "出張の宿泊費の上限は？"),
]


def _setup_logging(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass
    handlers = [
        logging.FileHandler(log_path, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ]
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=handlers, force=True)


def _format_md_section(case_id: str, result: PipelineResult) -> str:
    lines: list[str] = []
    lines.append(f"## {case_id}: {result.question}")
    lines.append("")
    lines.append(f"- **判定カテゴリ**: {result.category}")
    lines.append(f"- **抽出キーワード**: {', '.join(result.keywords) if result.keywords else '(なし)'}")
    lines.append(f"- **参照ドキュメント**: {', '.join(result.docs) if result.docs else '(なし)'}")
    lines.append(f"- **使用モデル**: ルータ=`{result.models['router']}` / 回答=`{result.models['answerer']}` / 批評=`{result.models['critic']}`")
    lines.append(f"- **信頼度**: {result.confidence:.2f}")
    lines.append(f"- **エスカレーション**: {result.should_escalate}（{result.escalate_reason or '理由なし'}）")
    if result.critic_verdict:
        lines.append(f"- **批評結果**: {result.critic_verdict} / 指摘={result.critic_issues}")
    lines.append(f"- **自動投稿**: {result.posted_channel}（用途: {result.posted_target}）")
    lines.append("- **mock モード**: " + ("**はい**（API キー無効/未設定のためフォールバック）" if result.used_mock else "いいえ（実 API 応答）"))
    lines.append("")
    lines.append("**回答本文**:")
    lines.append("")
    lines.append("```")
    lines.append(result.answer_text.strip())
    lines.append("```")
    lines.append("")
    if result.citations:
        lines.append(f"**出典**: {', '.join(result.citations)}")
    else:
        lines.append("**出典**: (なし)")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    ts = datetime.now(JST).strftime("%Y%m%d_%H%M%S")
    md_path = RESULTS_DIR / f"demo_run_{ts}.md"
    jsonl_path = RESULTS_DIR / f"demo_run_{ts}.jsonl"
    log_path = RESULTS_DIR / f"demo_run_{ts}.log"
    _setup_logging(log_path)
    logger = logging.getLogger("helpdesk.demo")

    config = Config.from_env()
    logger.info("デモ開始（モデル: ルータ=%s, 回答=%s, 批評=%s, 批評有効=%s）",
                config.model_router, config.model_answerer, config.model_critic, config.enable_critic)

    md_lines: list[str] = []
    md_lines.append(f"# ヘルプデスク AI デモ実行結果")
    md_lines.append("")
    md_lines.append(f"- **実行日時 (JST)**: {datetime.now(JST).isoformat()}")
    md_lines.append(f"- **モデル設定**: ルータ=`{config.model_router}` / 回答=`{config.model_answerer}` / 批評=`{config.model_critic}`")
    md_lines.append(f"- **テストケース数**: {len(DEMO_QUESTIONS)} 件")
    md_lines.append("")
    md_lines.append("> 各ケースの目的・前回失敗との差別化は README 参照。")
    md_lines.append("")
    md_lines.append("---")
    md_lines.append("")

    summary_rows: list[tuple[str, str, str, str, str]] = []

    with jsonl_path.open("w", encoding="utf-8") as jsonl_f:
        for case_id, q in DEMO_QUESTIONS:
            try:
                # パイプライン実行
                res = run(q, config=config)
            except Exception as exc:
                logger.exception("[%s] パイプラインで例外発生: %s", case_id, exc)
                continue
            md_lines.append(_format_md_section(case_id, res))
            md_lines.append("---")
            md_lines.append("")
            jsonl_f.write(json.dumps(res.to_dict(), ensure_ascii=False) + "\n")
            summary_rows.append((
                case_id,
                res.category,
                "エスカレーション" if res.should_escalate else "自動回答",
                f"{res.confidence:.2f}",
                res.posted_channel,
            ))

    summary = ["## サマリー", "", "| ケース | カテゴリ | 結末 | 信頼度 | 投稿先 |", "|---|---|---|---|---|"]
    for row in summary_rows:
        summary.append("| " + " | ".join(row) + " |")
    summary.append("")

    md_path.write_text(
        "\n".join(md_lines[:6]) + "\n\n" + "\n".join(summary) + "\n\n" + "\n".join(md_lines[6:]),
        encoding="utf-8",
    )

    logger.info("デモ完了: %s", md_path)
    logger.info("構造化結果: %s", jsonl_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
