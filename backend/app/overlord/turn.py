"""오버로드 턴 전체 진행기 (PoC-4).

몬스터 무리 활성화 순서, 후보 생성, 선택기(휴리스틱/LLM) 호출,
엔진 검증 및 자동 fallback, 턴 종료와 지원군 배치까지 한 번에 처리한다.
"""
from __future__ import annotations

import os
import random

from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Protocol

from ..engine import Engine, GameState, RuleError
from .dialogue import DialogueDedup
from .candidates import (
    Candidate,
    DiceRoller,
    execute_candidate,
    generate_candidates,
    heuristic_choice,
)


@dataclass
class Decision:
    """몬스터 1마리 활성화에 대한 오버로드 의사결정 및 로그."""

    monster_id: str
    candidate_id: str
    reason: str
    dialogue: str
    source: str  # "heuristic" | "llm" | "fallback"
    candidate_count: int = 0
    latency_ms: int = 0
    retries: int = 0
    json_valid: bool | None = None
    candidate_valid: bool | None = None
    engine_ok: bool | None = None
    fallback_reason: str | None = None
    model_name: str | None = None
    adapter: str = "base"
    prompt_summary: str | None = None
    raw_output: str | None = None
    parsed_json: dict[str, Any] | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class CandidateSelector(Protocol):
    def __call__(
        self,
        engine: Engine,
        state: GameState,
        monster_id: str,
        candidates: list[Candidate],
    ) -> Decision: ...


@dataclass
class TurnResult:
    state: GameState
    events: list[dict[str, Any]] = field(default_factory=list)
    applied_actions: list[dict[str, Any]] = field(default_factory=list)
    decisions: list[Decision] = field(default_factory=list)


class HeuristicSelector:
    """성향 프리셋과 온도를 적용하는 휴리스틱 선택기."""

    def __init__(
        self,
        personality_name: str | None = None,
        temperature: float | None = None,
        seed: int | None = None,
    ):
        self.personality_name = personality_name
        self.temperature = temperature
        self.rng = random.Random(seed)

    def __call__(
        self,
        engine: Engine,
        state: GameState,
        monster_id: str,
        candidates: list[Candidate],
    ) -> Decision:
        picked = heuristic_choice(candidates, self.personality_name, self.temperature, self.rng, round_no=state.round)
        return Decision(
            monster_id=monster_id,
            candidate_id=picked.candidate_id,
            reason=f"휴리스틱 기준선({picked.kind}): {picked.summary_ko}",
            dialogue="",
            source="heuristic",
            candidate_count=len(candidates),
            candidate_valid=True,
        )


def next_monster_to_activate(engine: Engine, state: GameState) -> str | None:
    """규칙(같은 무리 전부 활성화)을 지키면서 다음으로 활성화할 몬스터 ID를 고른다."""
    unactivated = [m for m in state.monsters.values() if m.id not in state.activated]
    if not unactivated:
        return None

    if state.current_group:
        same_group = [m for m in unactivated if m.group == state.current_group]
        if same_group:
            same_group.sort(key=lambda m: (0 if m.rank == "master" else 1, m.id))
            return same_group[0].id

    escape_groups = set(engine.quest.escape_groups)
    unactivated.sort(
        key=lambda m: (
            0 if m.group in escape_groups else 1,
            m.group,
            0 if m.rank == "master" else 1,
            m.id,
        )
    )
    return unactivated[0].id


def choose_reinforcement(engine: Engine, state: GameState) -> dict[str, Any] | None:
    """오버로드 턴 종료 시 배치할 수 있는 합법 지원군 1마리를 고른다."""
    quest = engine.quest
    if not quest.reinforce_group:
        return None
    group = quest.reinforce_group
    minion_limit, master_limit = engine.static.group_limit(group, state.hero_count)
    have_minion = sum(
        1 for m in state.monsters.values() if m.group == group and m.rank == "minion"
    )
    have_master = sum(
        1 for m in state.monsters.values() if m.group == group and m.rank == "master"
    )

    ranks: list[str] = []
    if have_master < master_limit:
        ranks.append("master")
    if have_minion < minion_limit:
        ranks.append("minion")
    if not ranks:
        return None

    region = (
        sorted(engine.grid.region(quest.reinforce_region))
        if quest.reinforce_region
        else sorted(getattr(engine.grid, "cells", ()))
    )
    figs = engine._figures(state)

    for rank in ranks:
        for cell in region:
            if cell in figs or not engine.grid.passable(cell):
                continue
            rein = {"group": group, "rank": rank, "position": list(cell)}
            try:
                engine.apply(state, {"type": "end_overlord_turn", "reinforcement": rein})
                return rein
            except RuleError:
                continue
    return None


def _default_fallback_decision(
    decision: Decision,
    fallback_candidate: Candidate,
    reason: str,
) -> Decision:
    decision.candidate_id = fallback_candidate.candidate_id
    decision.source = "fallback"
    decision.engine_ok = False
    decision.fallback_reason = reason
    if not decision.reason:
        decision.reason = f"fallback({fallback_candidate.kind}): {fallback_candidate.summary_ko}"
    return decision


def run_overlord_turn(
    engine: Engine,
    state: GameState,
    selector: CandidateSelector | None = None,
    dice_roller: DiceRoller | None = None,
    end_turn: bool = True,
    activation_tests_fn: Callable[[GameState, str], dict | None] | None = None,
    max_activations: int | None = None,
) -> TurnResult:
    """오버로드 턴 전체를 실행한다.

    선택기가 잘못된 candidate_id를 내거나 엔진 검증에 실패하면
    휴리스틱 후보로 fallback해 턴이 절대 멈추지 않게 보장한다.
    """
    if state.phase != "overlord_turn":
        raise RuleError("오버로드 턴이 아닙니다.")

    pick = selector or HeuristicSelector()
    current = state
    events: list[dict[str, Any]] = []
    applied: list[dict[str, Any]] = []
    decisions: list[Decision] = []
    dedup = DialogueDedup()

    # 턴 시작 카드: 고통의 말
    for card in list(current.overlord_hand):
        if card.split("#", 1)[0] == "word_of_pain":
            try:
                current, ev = engine.apply(
                    current, {"type": "play_overlord_card", "card": card})
                events.extend(ev)
                applied.append({"type": "play_overlord_card", "card": card})
            except RuleError:
                pass
            break

    activations = 0
    while current.phase == "overlord_turn" and not current.defense_pending:
        if max_activations is not None and activations >= max_activations:
            break
        activations += 1
        monster_id = next_monster_to_activate(engine, current)
        print(f'[overlord] activate {monster_id} activated={current.activated} active={current.active}', flush=True)
        if monster_id is None:
            break

        # 활성화 카드: 질주(탈출 몬스터 우선) / 광분(공격 몬스터)
        monster = current.monsters.get(monster_id)
        for card in list(current.overlord_hand):
            name = card.split("#", 1)[0]
            want = (
                (name == "dash" and monster is not None
                 and monster.group in engine.quest.escape_groups)
                or (name == "frenzy" and monster is not None
                    and monster.group not in engine.quest.escape_groups)
            )
            if not want:
                continue
            try:
                current, ev = engine.apply(
                    current,
                    {"type": "play_overlord_card", "card": card, "target": monster_id},
                )
                events.extend(ev)
                applied.append({"type": "play_overlord_card", "card": card,
                                "target": monster_id})
            except RuleError:
                pass
            break

        tests = activation_tests_fn(current, monster_id) if activation_tests_fn else None
        candidates = generate_candidates(engine, current, monster_id, activation_tests=tests)
        by_id = {c.candidate_id: c for c in candidates}

        decision = pick(engine, current, monster_id, candidates)
        decision.candidate_count = len(candidates)

        chosen = by_id.get(decision.candidate_id)
        if chosen is None:
            fallback_cand = heuristic_choice(candidates)
            decision.candidate_valid = False
            decision = _default_fallback_decision(
                decision,
                fallback_cand,
                f"존재하지 않는 candidate_id: {decision.candidate_id}",
            )
            chosen = fallback_cand
        else:
            if decision.candidate_valid is None:
                decision.candidate_valid = True

        try:
            current, new_events, new_applied = execute_candidate(
                engine,
                current,
                chosen,
                dice_roller=dice_roller,
                activation_tests=tests,
                defense_pending=os.environ.get('OVERLORD_DEFENSE_PENDING')=='1',
            )
            if decision.engine_ok is None:
                decision.engine_ok = True
        except RuleError as err:
            fallback_cand = heuristic_choice(candidates)
            if fallback_cand.candidate_id == chosen.candidate_id:
                fallback_cand = next(
                    (c for c in candidates if c.kind == "wait"),
                    candidates[-1],
                )
            decision = _default_fallback_decision(
                decision,
                fallback_cand,
                f"엔진 실행 실패: {err}",
            )
            current, new_events, new_applied = execute_candidate(
                engine,
                current,
                fallback_cand,
                dice_roller=dice_roller,
                activation_tests=tests,
            )

        events.extend(new_events)
        applied.extend(new_applied)
        # 대사 반복 가드레일: 중복일 때만 같은 종류 풀에서 교체
        new_dialogue, replaced = dedup.apply(chosen.kind, decision.dialogue)
        if replaced:
            decision.raw_output = (decision.raw_output or "") + f" [대사 교체: {decision.dialogue} -> {new_dialogue}]"
            decision.dialogue = new_dialogue
        decisions.append(decision)

    if end_turn and current.phase == "overlord_turn" and not current.defense_pending:
        reinforcement = choose_reinforcement(engine, current)
        end_action: dict[str, Any] = {"type": "end_overlord_turn"}
        if reinforcement is not None:
            end_action["reinforcement"] = reinforcement
        current, end_events = engine.apply(current, end_action)
        events.extend(end_events)
        applied.append(end_action)

    return TurnResult(
        state=current,
        events=events,
        applied_actions=applied,
        decisions=decisions,
    )
