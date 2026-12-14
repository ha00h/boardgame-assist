"""오버로드 AI 결정 훅 (엔진 밖).

영웅이 쓰러질 때 오버로드가 카드를 뽑을지는 선택이다 (영어 룰북 'may', u1.txt L1565-1566. 한글 룰북 ko_rules L872 는 '받는다' 라고 적혀 필수처럼
읽히지만 영어 원문을 따름). 엔진은 결정을 다음 순서로 정한다:
  1. 행동 입력 ko_draw (true/false) — 사람이든 AI 든 입력이 있으면 그대로
  2. Engine(..., ko_draw_policy=훅) 의 반환값 — 입력이 없을 때만
  3. 둘 다 없으면 안 뽑음
어느 쪽이든 결정은 overlord_ko_draw_decided 이벤트로 남아서 재생은 훅 없이도 같다.

훅은 view(dict) -> bool 함수다. view 키: hero(쓰러진 영웅 id), hand_size, deck_size, discard_size, heroes_total, heroes_knocked_out, round.
나중에 오버로드 AI 가 영웅에게 불리/유리한 상황을 보고 판단하도록 같은 모양의 함수를 넣으면 된다.
"""
from __future__ import annotations

from typing import Callable

KoDrawPolicy = Callable[[dict], bool]

PLACEHOLDER_MAX_HAND = 5


def placeholder_ko_draw_policy(view: dict) -> bool:
    """**자리표시용 임시 휴리스틱** (규칙 근거 없음, 게임 밸런스 검증 안 함).
    - 덱에 카드가 없으면 안 뽑는다 (뽑으려면 버림 더미를 섞는 입력 reshuffle 이 따로 필요해서 AI 판단 대상에서 뺌).
    - 손이 PLACEHOLDER_MAX_HAND(5)장 이상이면 안 뽑는다 (이미 쓰지 못한 카드가 많음).
    - 그 밖에는 뽑는다.
    실제 오버로드 AI 는 영웅 상태(쓰러진 영웅 수, 체력 등)까지 보고 유리/불리를 판단하도록 이 함수를 대체한다."""
    return view["deck_size"] > 0 and view["hand_size"] < PLACEHOLDER_MAX_HAND


def always_draw(view: dict) -> bool:
    return True


def never_draw(view: dict) -> bool:
    return False
