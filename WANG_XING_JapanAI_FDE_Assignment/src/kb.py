"""ノレッジベースのローダ。

# 設計思想
- 同梱データは小規模（マニュアル数本・ログ500件）。RAG/ベクトル検索は不要
- 個人感覚として、業務マニュアルは合計 1TB 未満なら markdown を**そのまま LLM に渡す方が精度・運用コストともに有利**
  - Claude の情報漏洩事例（2024-2025）でも示された通り、ベクトル化された断片を機械的に拾う RAG は
    「断片の意味的近さ」と「実際の正解」の乖離を起こしやすい。LLM のコンテキスト窓が広い現在、
    カテゴリでファイル単位に絞ってから丸ごと渡す方が**根拠の追跡可能性**も高い
- より大規模化したら、本ローダの差し替え先として「BM25 + ベクトル + LLM ランカ」のハイブリッド検索を想定
- archive/ 配下は意図的にロードしない。前ベンダー失敗（旧版を引く）の物理的予防策
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .config import KB_DIR


@dataclass(frozen=True)
class KbDocument:
    """ノレッジベース上の1ドキュメント。"""

    filename: str
    content: str

    def as_prompt_block(self) -> str:
        return f"<doc filename=\"{self.filename}\">\n{self.content}\n</doc>"


@dataclass(frozen=True)
class KbIndex:
    """カテゴリ→ファイルのマッピング。"""

    categories: dict[str, list[str]]
    always_include: list[str]
    force_escalate_categories: list[str]
    excluded_files: list[str]


def load_index(kb_dir: Path = KB_DIR) -> KbIndex:
    index_path = kb_dir / "_index.json"
    raw = json.loads(index_path.read_text(encoding="utf-8"))
    return KbIndex(
        categories=raw["categories"],
        always_include=raw.get("always_include", []),
        force_escalate_categories=raw.get("force_escalate_categories", []),
        excluded_files=raw.get("excluded_files", []),
    )


def load_documents(category: str, kb_dir: Path = KB_DIR) -> list[KbDocument]:
    """カテゴリに対応する markdown ファイル群＋共通 FAQ を読み込む。"""
    index = load_index(kb_dir)
    files: list[str] = []
    files.extend(index.categories.get(category, []))
    files.extend(index.always_include)

    seen: set[str] = set()
    docs: list[KbDocument] = []
    for f in files:
        if f in seen or f in index.excluded_files:
            continue
        seen.add(f)
        path = kb_dir / f
        if not path.exists():
            continue
        docs.append(KbDocument(filename=f, content=path.read_text(encoding="utf-8")))
    return docs
