"""카드 덱 섞기 도우미 (엔진 밖).

엔진은 난수를 쓰지 않는다(결정적 재생). 그래서 덱 순서는 호출자가 입력으로 준다:
    Engine.new_game(..., overlord_deck=overlord_deck(static, seed), search_deck=search_deck(static, seed))
덱이 비어 버림 더미를 다시 섞어야 할 때도 같은 방식으로 reshuffle_order(discard, seed) 결과를 행동의 reshuffle 입력으로 넣는다.
seed 를 기록해 두면 같은 게임을 다시 만들 수 있다.
"""
from __future__ import annotations

import random
from typing import Sequence

from .engine import StaticData


def shuffled(ids: Sequence[str], seed: int | str) -> list[str]:
    out = sorted(ids)            # 입력 순서와 상관없이 같은 seed 는 같은 결과
    random.Random(seed).shuffle(out)
    return out


def overlord_deck(static: StaticData, seed: int | str) -> list[str]:
    return shuffled(static.overlord_deck_ids(), seed)


def search_deck(static: StaticData, seed: int | str) -> list[str]:
    return shuffled(static.search_deck_ids(), seed)


def shop_deck(static: StaticData, seed: int | str) -> list[str]:
    """1막 상점 카드 20장 전부를 섞은 덱 (이미 산 카드를 빼려면 결과에서 지우면 됨)."""
    return shuffled(static.shop_deck_ids(), seed)


def reshuffle_order(discard: Sequence[str], seed: int | str) -> list[str]:
    return shuffled(discard, seed)
