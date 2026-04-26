"""LLM クライアント（OpenAI 互換）。

# 設計思想
- 公式 OpenAI Python SDK を経由してチャット補完を呼び出す
- API キーが不正・未設定の場合や、ネットワーク不通の場合は **mock モード**にフォールバック
  - mock モードはノレッジベースから決定的に抽出した擬似回答を返す
  - これにより、評価者が API キー無しでも `python -m src.run_demo` でフローを再現できる
- ロギングは日本語（ユーザー要求のため）
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any

from .config import Config

try:
    from openai import OpenAI
    _OPENAI_AVAILABLE = True
except ImportError:  # pragma: no cover
    OpenAI = None  # type: ignore
    _OPENAI_AVAILABLE = False


logger = logging.getLogger("helpdesk.llm")


@dataclass
class LlmCallResult:
    text: str
    model: str
    used_mock: bool
    raw: Any | None = None


class LlmClient:
    """OpenAI 互換のチャット補完クライアント。失敗時は mock にフォールバック。"""

    def __init__(self, config: Config):
        self.config = config
        self._client = None
        if _OPENAI_AVAILABLE and config.api_key:
            kwargs: dict[str, Any] = {"api_key": config.api_key, "timeout": config.request_timeout}
            if config.base_url:
                kwargs["base_url"] = config.base_url
            try:
                self._client = OpenAI(**kwargs)
            except Exception as exc:  # pragma: no cover
                logger.warning("OpenAI クライアント初期化に失敗（mock にフォールバック）: %s", exc)
                self._client = None

    def chat(
        self,
        *,
        model: str,
        system: str,
        user: str,
        temperature: float = 0.0,
        response_json: bool = False,
        mock_fn=None,
    ) -> LlmCallResult:
        """1往復のチャット呼び出し。失敗時は mock_fn を呼ぶ。"""
        if self._client is None:
            logger.info("[mock] API クライアント未初期化のため mock モードで応答します（モデル: %s）", model)
            return self._mock(model, mock_fn, system=system, user=user)

        try:
            kwargs: dict[str, Any] = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": temperature,
            }
            if response_json:
                kwargs["response_format"] = {"type": "json_object"}

            logger.info("[api] モデル %s を呼び出します（プロンプト長 user=%d 字）", model, len(user))
            resp = self._client.chat.completions.create(**kwargs)
            text = resp.choices[0].message.content or ""
            return LlmCallResult(text=text, model=model, used_mock=False, raw=resp)
        except Exception as exc:
            logger.warning("[api→mock] %s の呼び出しに失敗したため mock にフォールバック: %s", model, exc)
            return self._mock(model, mock_fn, system=system, user=user)

    def _mock(self, model: str, mock_fn, *, system: str, user: str) -> LlmCallResult:
        if mock_fn is None:
            text = "(mock) 回答を生成できませんでした。"
        else:
            text = mock_fn(system=system, user=user)
        return LlmCallResult(text=text, model=f"{model} (mock)", used_mock=True)


def parse_json_loose(text: str) -> dict[str, Any]:
    """LLM の出力から JSON を頑健に抽出する。"""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        raise ValueError(f"JSON が見つかりません: {text[:200]}")
    return json.loads(m.group(0))
