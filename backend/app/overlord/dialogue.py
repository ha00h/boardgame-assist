"""오버로드 대사 반복 완화 가드레일.

LLM이 고른 행동과 원래 대사는 그대로 두고, 같은 세션에서 이미 나온
대사일 때만 행동 종류에 맞는 풀에서 가장 적게 쓴 문장으로 교체한다.
선택은 LoRA, 반복 방지는 런타임 가드레일이다.
환경변수 OVERLORD_DIALOGUE_DEDUP=0 으로 끌 수 있다.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

_POOL = json.loads((Path(__file__).parent / "dialogues.json").read_text(encoding="utf-8"))


def _normalize(text: str) -> str:
    return re.sub(r"[\s\.\!\?\,\~…]+", "", text or "")


class DialogueDedup:
    """세션별 사용 대사를 기록하고 중복일 때만 교체한다."""

    def __init__(self) -> None:
        self.used: dict[str, int] = {}
        self.replacements = 0

    def apply(self, kind: str, dialogue: str) -> tuple[str, bool]:
        if os.environ.get("OVERLORD_DIALOGUE_DEDUP", "1") == "0" or not dialogue:
            return dialogue, False
        key = _normalize(dialogue)
        if self.used.get(key, 0) == 0:
            self.used[key] = 1
            return dialogue, False
        pool = _POOL.get(kind) or []
        if not pool:
            return dialogue, False
        # 이번 세션에 가장 적게 쓴 문장으로 교체
        replacement = min(pool, key=lambda s: self.used.get(_normalize(s), 0))
        self.used[_normalize(replacement)] = self.used.get(_normalize(replacement), 0) + 1
        self.replacements += 1
        return replacement, True
