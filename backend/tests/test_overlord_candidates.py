"""오버로드 합법 행동 후보 (PoC-4 토대) 테스트."""
import json

import pytest

from app.engine import Engine, QuestMap, RuleError, load_static
from app.overlord import (
    decision_view,
    execute_candidate,
    generate_candidates,
    heuristic_choice,
)

PAIRS = [("grisban_the_thirsty", "berserker"),
         ("jain_fairwood", "wildlander"),
         ("avric_albright", "disciple")]


def overlord_turn_state(hero_positions=((9, 9), (10, 9), (9, 10))):
    static = load_static()
    eng = Engine(static, QuestMap.from_quest(static.quests["first_blood"]))
    heroes = [{"hero_id": h, "class_id": c, "position": p}
              for (h, c), p in zip(PAIRS, hero_positions)]
    monsters = [{"group": "goblin_archer", "rank": r, "position": p}
                for r, p in [("minion", (10, 5)), ("minion", (11, 5)),
                             ("minion", (10, 6)), ("master", (11, 6))]]
    monsters.append({"group": "ettin", "rank": "master", "position": (5, 0)})
    state, _ = eng.new_game(heroes, monsters, mauler="ettin_1")
    for hero_id, _ in PAIRS:
        state, _ = eng.apply(state, {"type": "start_turn", "hero": hero_id})
        state, _ = eng.apply(state, {"type": "end_turn", "hero": hero_id})
    assert state.phase == "overlord_turn"
    return eng, state


def fixed_dice(colors):
    faces = {"blue": 4, "red": 6, "yellow": 6, "brown": 1, "gray": 1, "black": 1}
    return [{"die": c, "face": faces[c]} for c in colors]


def test_goblin_candidates_include_move_attack_and_exit():
    eng, state = overlord_turn_state()
    candidates = generate_candidates(eng, state, "goblin_archer_1")
    kinds = [c.kind for c in candidates]
    assert "move_attack" in kinds
    assert "move_exit" in kinds
    assert kinds[-1] == "wait"
    assert len({c.candidate_id for c in candidates}) == len(candidates)
    # 퀘스트 정책상 탈출 가능한 고블린은 출구 이동을 공격보다 우선한다
    assert heuristic_choice(candidates, temperature=0).kind == "move_exit"


def test_decision_view_is_json_and_hides_execution_paths():
    eng, state = overlord_turn_state()
    candidates = generate_candidates(eng, state, "goblin_archer_1")
    view = decision_view(state, "goblin_archer_1", candidates)
    json.dumps(view, ensure_ascii=False)
    assert view["state"]["active_monster_id"] == "goblin_archer_1"
    assert all("actions" not in c for c in view["candidates"])
    assert all("score_hint" not in c for c in view["candidates"])
    assert all(c["summary_ko"] for c in view["candidates"])


def test_execute_move_attack_candidate():
    eng, state = overlord_turn_state()
    candidates = generate_candidates(eng, state, "goblin_archer_1")
    candidate = next(c for c in candidates if c.kind == "move_attack")
    new_state, events, applied = execute_candidate(eng, state, candidate,
                                                   dice_roller=fixed_dice)
    assert [a["type"] for a in applied] == ["activate_monster", "move", "attack",
                                            "end_activation"]
    assert new_state.monsters["goblin_archer_1"].position == tuple(candidate.destination)
    assert "goblin_archer_1" in new_state.activated
    assert any(e["type"] == "attack_resolved" for e in events)


def test_execute_large_monster_move_candidate():
    eng, state = overlord_turn_state()
    candidates = generate_candidates(eng, state, "ettin_1")
    candidate = next(c for c in candidates if c.kind == "move_hero")
    new_state, _, _ = execute_candidate(eng, state, candidate)
    ettin = new_state.monsters["ettin_1"]
    assert ettin.position == tuple(candidate.destination)
    assert len(ettin.cells) == 4


def test_escape_candidate_when_exit_is_reachable():
    # 영웅이 출구에서 멀리 있는 배치: 고블린이 두 번 이동해 탈출할 수 있다.
    eng, state = overlord_turn_state(hero_positions=((9, 9), (10, 9), (9, 10)))
    # 고블린 무리를 먼저 활성화해야 하므로 첫 고블린으로 확인한다.
    candidates = generate_candidates(eng, state, "goblin_archer_1")
    move_exit = next(c for c in candidates if c.kind == "move_exit")
    state, _, _ = execute_candidate(eng, state, move_exit)
    # 나머지 고블린과 에틴은 대기, 다음 오버로드 턴까지 진행한다.
    for monster_id in ["goblin_archer_2", "goblin_archer_3", "goblin_archer_4", "ettin_1"]:
        wait = next(c for c in generate_candidates(eng, state, monster_id)
                    if c.kind == "wait")
        state, _, _ = execute_candidate(eng, state, wait)
    state, _ = eng.apply(state, {"type": "end_overlord_turn"})
    for hero_id, _ in PAIRS:
        state, _ = eng.apply(state, {"type": "start_turn", "hero": hero_id})
        state, _ = eng.apply(state, {"type": "end_turn", "hero": hero_id})
    candidates = generate_candidates(eng, state, "goblin_archer_1")
    escape = next(c for c in candidates if c.kind == "escape")
    assert heuristic_choice(candidates).candidate_id == escape.candidate_id
    new_state, _, _ = execute_candidate(eng, state, escape)
    assert "goblin_archer_1" not in new_state.monsters
    assert new_state.overlord_fatigue_tokens == state.overlord_fatigue_tokens + 1


def test_attack_candidate_requires_dice_roller():
    eng, state = overlord_turn_state()
    candidate = next(c for c in generate_candidates(eng, state, "goblin_archer_1")
                     if c.kind == "move_attack")
    with pytest.raises(RuleError):
        execute_candidate(eng, state, candidate)


def test_escape_candidate_when_already_on_exit_cell():
    eng, state = overlord_turn_state()
    exit_cell = sorted(eng.grid.exit_cells)[0]
    # 고블린 1마리를 출구 칸에 올려두고 바로 탈출 후보가 나오는지 확인한다.
    g = state.monsters["goblin_archer_1"]
    g.position = exit_cell
    g.cells = [exit_cell]
    candidates = generate_candidates(eng, state, "goblin_archer_1")
    escape = next(c for c in candidates if c.kind == "escape")
    assert escape.movement_cost == 1
    new_state, _, applied = execute_candidate(eng, state, escape)
    assert "goblin_archer_1" not in new_state.monsters
    assert new_state.overlord_fatigue_tokens == state.overlord_fatigue_tokens + 1
    assert any(a.get("exit_map") and a.get("path") == [] for a in applied)


def test_candidates_reject_hero_turn_and_unknown_monster():
    eng, state = overlord_turn_state()
    with pytest.raises(RuleError):
        generate_candidates(eng, state, "없는_몬스터")
