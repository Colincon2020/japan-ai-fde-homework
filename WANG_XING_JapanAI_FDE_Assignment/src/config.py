"""設定（環境変数の読込とモデル名の解決）。

# 設計思想
- 安価なルータモデル（gpt-5.4-mini 想定）でカテゴリ抽出 → 大本のノレッジを絞り込む
- 高精度モデル（gpt-5.4 想定）にカテゴリ別 markdown と質問を渡して回答生成
- オプションで別モデル（critic）を使って回答の自己チェック
- 本コードはモデル名を環境変数で差し替え可能。OpenAI 互換 API（`OPENAI_BASE_URL`）にも対応
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None


PROJECT_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_ROOT = PROJECT_ROOT.parent
KB_DIR = PROJECT_ROOT / "data" / "knowledge_base"
RESULTS_DIR = PROJECT_ROOT / "results"
HELPDESK_LOG_PATH = WORKSPACE_ROOT / "data" / "helpdesk_logs.jsonl"


def _bootstrap_env() -> None:
    """ワークスペース直下の .env を読込（提出物外の鍵を踏襲する想定）。"""
    if load_dotenv is None:
        return
    candidates = [
        PROJECT_ROOT / ".env",
        WORKSPACE_ROOT / ".env",
    ]
    for p in candidates:
        if p.exists():
            load_dotenv(dotenv_path=p, override=False)


_bootstrap_env()


@dataclass(frozen=True)
class Config:
    """実行時設定。"""

    api_key: str
    base_url: str | None
    model_router: str
    model_answerer: str
    model_critic: str
    enable_critic: bool
    auto_post: bool
    request_timeout: int

    @classmethod
    def from_env(cls) -> "Config":
        api_key = (
            os.getenv("OPENAI_API_KEY")
            or os.getenv("AI_API_KEY")
            or ""
        )
        base_url = os.getenv("OPENAI_BASE_URL") or None
        return cls(
            api_key=api_key,
            base_url=base_url,
            model_router=os.getenv("MODEL_ROUTER", "gpt-5.4-mini"),
            model_answerer=os.getenv("MODEL_ANSWERER", "gpt-5.4"),
            model_critic=os.getenv("MODEL_CRITIC", "gpt-5.4-mini"),
            enable_critic=os.getenv("ENABLE_CRITIC", "1") not in ("0", "false", "False"),
            auto_post=os.getenv("AUTO_POST", "1") not in ("0", "false", "False"),
            request_timeout=int(os.getenv("REQUEST_TIMEOUT", "60")),
        )


CATEGORIES = ["IT", "総務", "法務", "その他"]
