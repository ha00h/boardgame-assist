"""턴 순서 · 이동 · 상태 · 쓰러짐 · 승패 · 재생."""
import json

import pytest

from app.engine import RuleError, replay
from conftest import EXIT, build, do, put, to_overlord_turn


def err(engine, s, **a):
    with pytest.raises(RuleError) as e:
        engine.apply(s, a)
    return str(e.value)


# ------------------------------------------------------------------ 설정
def test_new_game_setup(engine, game2):
    s = game2
    assert (s.phase, s.round, s.hero_count) == ("hero_turn", 1, 2)
    assert s.monsters["ettin_1"].is_mauler and s.mauler_id == "ettin_1"
    assert s.monsters["ettin_1"].max_health == 5 + 2 * 2          # 부하 5 + 영웅 수당 2
    assert sum(m.group == "goblin_archer" for m in s.monsters.values()) == 3   # 부하 2 + 두목 1
    assert len(s.search_tokens) == 1


def test_new_game_validation(engine):
    heroes = [{"hero_id": "grisban_the_thirsty", "class_id": "berserker", "position": (0, 6)}]
    with pytest.raises(RuleError, match="영웅 2~4명"):
        engine.new_game(heroes, [], mauler="ettin_1")
    heroes.append({"hero_id": "jain_fairwood", "class_id": "berserker", "position": (1, 6)})
    with pytest.raises(RuleError, match="직업 계열"):
        engine.new_game(heroes, [], mauler="ettin_1")
    heroes[1]["class_id"] = "wildlander"
    with pytest.raises(RuleError, match="무리 구성"):
        engine.new_game(heroes, [], mauler="ettin_1")


# ------------------------------------------------------------------ 턴 순서
def test_turn_order_and_round(engine, game2):
    s = game2
    assert "진행 중인 턴이 없습니다" in err(engine, s, type="move", actor="grisban_the_thirsty", path=[[1, 5]])
    s = do(engine, s, type="start_turn", hero="jain_fairwood")        # 영웅끼리 순서는 자유
    assert s.active == "jain_fairwood" and s.actions_left == 2
    assert "이미 진행 중인 턴" in err(engine, s, type="start_turn", hero="grisban_the_thirsty")
    s = do(engine, s, type="end_turn", hero="jain_fairwood")
    assert "이미 마쳤습니다" in err(engine, s, type="start_turn", hero="jain_fairwood")
    s = do(engine, s, type="start_turn", hero="grisban_the_thirsty")
    s = do(engine, s, type="end_turn", hero="grisban_the_thirsty")
    assert s.phase == "overlord_turn"
    assert "영웅 턴이 아닙니다" in err(engine, s, type="start_turn", hero="jain_fairwood")
    assert "아직 활성화하지 않은 몬스터" in err(engine, s, type="end_overlord_turn")
    for m in list(s.monsters):                                     # 무리별로 모두 활성화
        s = do(engine, s, type="activate_monster", monster=m)
        s = do(engine, s, type="end_activation", monster=m)
    s = do(engine, s, type="end_overlord_turn")
    assert (s.phase, s.round, s.done_heroes) == ("hero_turn", 2, [])


def test_monster_group_order(engine, game2):
    s = to_overlord_turn(engine, game2)
    s = do(engine, s, type="activate_monster", monster="goblin_archer_1")
    s = do(engine, s, type="end_activation", monster="goblin_archer_1")
    assert "같은 무리" in err(engine, s, type="activate_monster", monster="ettin_1")
    assert "이미 활성화" in err(engine, s, type="activate_monster", monster="goblin_archer_1")


def test_two_actions_only(engine, game2):
    s = do(engine, game2, type="start_turn", hero="grisban_the_thirsty")
    s = do(engine, s, type="rest", hero="grisban_the_thirsty")
    s = do(engine, s, type="rest", hero="grisban_the_thirsty")
    assert "남은 행동이 없습니다" in err(engine, s, type="rest", hero="grisban_the_thirsty")


def test_rest_recovers_fatigue_at_end_of_turn(engine, game2):
    g = "grisban_the_thirsty"
    game2.heroes[g].fatigue = 3
    s = do(engine, game2, type="start_turn", hero=g)
    s = do(engine, s, type="rest", hero=g)
    assert s.heroes[g].fatigue == 3
    s = do(engine, s, type="end_turn", hero=g)
    assert s.heroes[g].fatigue == 0


# ------------------------------------------------------------------ 이동
def test_move_speed_and_diagonal(engine, game2):
    g = "grisban_the_thirsty"                                       # 속도 3
    s = do(engine, game2, type="start_turn", hero=g)
    s = do(engine, s, type="move", actor=g, path=[[1, 5], [2, 4], [3, 3]])
    assert s.heroes[g].position == (3, 3) and s.movement_points == 0 and s.actions_left == 1
    s2 = do(engine, game2, type="start_turn", hero=g)
    assert "이동 점수가 부족" in err(engine, s2, type="move", actor=g, path=[[1, 5], [2, 4], [3, 3], [4, 2]])
    assert "한 칸씩" in err(engine, s2, type="move", actor=g, path=[[0, 4]])


def test_move_two_actions_double_speed_and_interrupt(engine, game2):
    g = "grisban_the_thirsty"
    s = do(engine, game2, type="start_turn", hero=g)
    s = do(engine, s, type="move", actor=g, path=[[1, 5], [2, 5]])             # 3점 중 2점
    assert s.movement_points == 1 and s.actions_left == 1
    s = do(engine, s, type="rest", hero=g)                                       # 다른 행동으로 이동 중단
    s = do(engine, s, type="move", actor=g, path=[[3, 5]])                       # 남은 1점으로 이어 감(행동 소모 없음)
    assert s.heroes[g].position == (3, 5) and s.actions_left == 0
    # 연속 이동 2번이면 속도 x2
    s = do(engine, game2, type="start_turn", hero=g)
    s = do(engine, s, type="move", actor=g, path=[[1, 5], [2, 4], [3, 3]])
    s = do(engine, s, type="move", actor=g, path=[[4, 3], [5, 3]], new_action=True)
    assert s.heroes[g].position == (5, 3) and s.actions_left == 0


def test_move_blocked_and_terrain(engine, game2):
    g = "grisban_the_thirsty"
    s = do(engine, game2, type="start_turn", hero=g)
    put(s, "goblin_archer_1", (1, 5))
    assert "적" in err(engine, s, type="move", actor=g, path=[[1, 5]])
    assert "지나갈 수 없는" in err(engine, s, type="move", actor=g, path=[[-1, 6]])
    put(s, g, (4, 5)); put(s, "goblin_archer_1", (13, 6))
    s2 = do(engine, s, type="move", actor=g, path=[[5, 5]])                    # 물: 이동 점수 2
    assert s2.movement_points == 1
    put(s, "jain_fairwood", (1, 5))                                             # 아군은 통과 가능, 끝나는 칸은 불가
    put(s, g, (0, 5))
    do(engine, s, type="move", actor=g, path=[[1, 5], [2, 5]])
    assert "끝낼 수 없" in err(engine, s, type="move", actor=g, path=[[1, 5]])


def test_gain_movement_with_fatigue_up_to_stamina(engine, game2):
    g = "grisban_the_thirsty"                                                   # 기력 4
    s = do(engine, game2, type="start_turn", hero=g)
    s = do(engine, s, type="gain_movement", actor=g, fatigue=2)
    assert s.heroes[g].fatigue == 2 and s.movement_points == 2 and s.actions_left == 2   # 행동 소모 없음
    s = do(engine, s, type="move", actor=g, path=[[1, 5], [2, 5], [3, 5], [4, 5]], new_action=True)  # 점수 2+3=5 중 4 사용
    assert s.heroes[g].position == (4, 5)
    assert "기력" in err(engine, s, type="gain_movement", actor=g, fatigue=3)


def test_monster_cannot_use_fatigue_and_exit_rule(engine, game2):
    s = to_overlord_turn(engine, game2)
    s = do(engine, s, type="activate_monster", monster="goblin_archer_1")
    put(s, "goblin_archer_1", EXIT)
    assert "영웅" in err(engine, s, type="gain_movement", actor="goblin_archer_1", fatigue=1)   # 몬스터는 [피로]로 이동 불가
    s2 = do(engine, s, type="move", actor="goblin_archer_1", path=[], exit_map=True)
    assert "goblin_archer_1" not in s2.monsters and s2.overlord_fatigue_tokens == 1
    s3 = do(engine, s, type="end_activation", monster="goblin_archer_1")
    put(s3, "goblin_archer_2", (12, 1))
    s3 = do(engine, s3, type="activate_monster", monster="goblin_archer_2")
    assert "가장자리" in err(engine, s3, type="move", actor="goblin_archer_2", path=[], exit_map=True)


# ------------------------------------------------------------------ 상태(조건)
def test_poison_and_disease_tests(engine, game2):
    g = "grisban_the_thirsty"
    game2.heroes[g].conditions = ["poisoned", "diseased"]
    msg = err(engine, game2, type="start_turn", hero=g)
    assert "중독" in msg or "질병" in msg
    s = do(engine, game2, type="start_turn", hero=g, tests={"poisoned": False, "diseased": False})
    h = s.heroes[g]
    assert h.damage == 1 and h.fatigue == 1 and set(h.conditions) == {"poisoned", "diseased"}   # 실패: 유지
    s = do(engine, game2, type="start_turn", hero=g, tests={"poisoned": True, "diseased": True})
    assert s.heroes[g].conditions == [] and s.heroes[g].damage == 0                              # 통과: 버림


def test_disease_fatigue_over_stamina_becomes_damage(engine, game2):
    g = "grisban_the_thirsty"
    game2.heroes[g].conditions = ["diseased"]
    game2.heroes[g].fatigue = 4                                                  # 기력 4 가득
    s = do(engine, game2, type="start_turn", hero=g, tests={"diseased": False})
    assert (s.heroes[g].fatigue, s.heroes[g].damage) == (4, 1)


def test_stunned_only_discard_then_act(engine, game2):
    g = "grisban_the_thirsty"
    game2.heroes[g].conditions = ["stunned"]
    s = do(engine, game2, type="start_turn", hero=g)
    assert "기절" in err(engine, s, type="move", actor=g, path=[[1, 5]])
    s = do(engine, s, type="discard_condition", actor=g)
    assert s.heroes[g].conditions == [] and s.actions_left == 1
    do(engine, s, type="move", actor=g, path=[[1, 5]])


def test_immobilized(engine, game2):
    g = "grisban_the_thirsty"
    game2.heroes[g].conditions = ["immobilized"]
    s = do(engine, game2, type="start_turn", hero=g)
    assert "이동불가" in err(engine, s, type="move", actor=g, path=[[1, 5]])
    assert "이동불가" in err(engine, s, type="gain_movement", actor=g, fatigue=1)
    s = do(engine, s, type="end_turn", hero=g)
    assert s.heroes[g].conditions == []                                           # 턴 끝에 버림


def test_monster_minion_poison_auto_fails(engine, game2):
    s = to_overlord_turn(engine, game2)
    s.monsters["goblin_archer_1"].conditions = ["poisoned"]
    s = do(engine, s, type="activate_monster", monster="goblin_archer_1")         # 시험 입력 없이도 진행(자동 실패)
    assert s.monsters["goblin_archer_1"].damage == 1


# ------------------------------------------------------------------ 쓰러짐
def _ko(engine, s):
    """그리스반이 몬스터 공격으로 쓰러진 상태를 만든다."""
    g = "grisban_the_thirsty"
    s = to_overlord_turn(engine, s)
    s.heroes[g].damage = s.heroes[g].max_health - 1
    s.heroes[g].conditions = ["poisoned"]
    put(s, g, (3, 6)); put(s, "ettin_1", (4, 6))
    s = do(engine, s, type="activate_monster", monster="ettin_1")
    s = do(engine, s, type="attack", actor="ettin_1", target=g, dice=[{"damage": 2, "range": 1}, {"damage": 1}],
           defense=[0])
    return s


def test_knocked_out_and_stand_up(engine, game2):
    g = "grisban_the_thirsty"
    s = _ko(engine, game2)
    h = s.heroes[g]
    assert h.knocked_out and h.position is None and h.token_pos == (3, 6)
    assert h.fatigue == h.stamina and h.damage == h.max_health and h.conditions == []
    s = do(engine, s, type="end_activation", monster="ettin_1")
    for m in s.monsters:
        if m != "ettin_1":
            s = do(engine, s, type="activate_monster", monster=m)
            s = do(engine, s, type="end_activation", monster=m)
    s = do(engine, s, type="end_overlord_turn")
    s = do(engine, s, type="start_turn", hero=g)
    assert "일어서기" in err(engine, s, type="move", actor=g, path=[[1, 5]])
    s = do(engine, s, type="stand_up", hero=g, dice=[{"damage": 3, "surge": 1}, {"damage": 1}])
    h = s.heroes[g]
    assert not h.knocked_out and h.position == (3, 6) and h.damage == h.max_health - 4 and h.fatigue == h.stamina - 1
    assert s.active is None and g in s.done_heroes                                   # 일어서기는 턴을 끝냄


def test_revive_by_adjacent_hero(engine, game2):
    g, j = "grisban_the_thirsty", "jain_fairwood"
    s = _ko(engine, game2)
    s = do(engine, s, type="end_activation", monster="ettin_1")
    for m in list(s.monsters):
        if m not in s.activated:
            s = do(engine, s, type="activate_monster", monster=m)
            s = do(engine, s, type="end_activation", monster=m)
    s = do(engine, s, type="end_overlord_turn")
    s = do(engine, s, type="start_turn", hero=j)
    put(s, j, (7, 7))
    assert "인접" in err(engine, s, type="revive", hero=j, target=g, dice=[{"damage": 1}, {"damage": 1}])
    put(s, j, (2, 6))
    s = do(engine, s, type="revive", hero=j, target=g, dice=[{"damage": 1}, {"damage": 1, "surge": 1}])
    assert not s.heroes[g].knocked_out and s.heroes[g].damage == s.heroes[g].max_health - 2 and s.actions_left == 1


def test_defeat_by_poison_ends_turn(engine, game2):
    g = "grisban_the_thirsty"
    game2.heroes[g].damage = game2.heroes[g].max_health - 1
    game2.heroes[g].conditions = ["poisoned"]
    s = do(engine, game2, type="start_turn", hero=g, tests={"poisoned": False})
    assert s.heroes[g].knocked_out and s.active is None and g in s.done_heroes


# ------------------------------------------------------------------ 승패 · 지원군
def test_heroes_win_when_mauler_defeated(engine, game2):
    g = "grisban_the_thirsty"
    s = do(engine, game2, type="start_turn", hero=g)
    put(s, g, (3, 6)); put(s, "ettin_1", (4, 6))
    s.monsters["ettin_1"].damage = s.monsters["ettin_1"].max_health - 1
    s = do(engine, s, type="attack", actor=g, target="ettin_1", weapon="chipped_greataxe",
           dice=[{"damage": 2, "range": 1}, {"damage": 1}], defense=[0, 0])
    assert s.phase == "ended" and s.winner == "heroes"
    assert "게임이 이미 끝났습니다" in err(engine, s, type="start_turn", hero="jain_fairwood")


def test_overlord_wins_with_five_tokens(engine, game2):
    s = to_overlord_turn(engine, game2)
    s.overlord_fatigue_tokens = 4
    s = do(engine, s, type="activate_monster", monster="goblin_archer_1")
    put(s, "goblin_archer_1", EXIT)
    s = do(engine, s, type="move", actor="goblin_archer_1", path=[], exit_map=True)
    assert s.winner == "overlord" and s.overlord_fatigue_tokens == 5


def test_reinforcement_respects_group_limit(engine, game2):
    s = to_overlord_turn(engine, game2)
    for m in list(s.monsters):
        s = do(engine, s, type="activate_monster", monster=m)
        s = do(engine, s, type="end_activation", monster=m)
    rein = {"group": "goblin_archer", "rank": "minion", "position": [12, 5]}
    assert "무리 제한" in err(engine, s, type="end_overlord_turn", reinforcement=rein)
    del s.monsters["goblin_archer_1"]                                               # 한 명 쓰러짐
    assert "구역" in err(engine, s, type="end_overlord_turn", reinforcement={**rein, "position": [5, 5]})
    s2 = do(engine, s, type="end_overlord_turn", reinforcement=rein)
    assert s2.monsters["goblin_archer_4"].position == (12, 5) and s2.round == 2


# ------------------------------------------------------------------ 재생 · 결정성
def test_replay_reproduces_state(engine, static):
    s, ev = build(engine, [("grisban_the_thirsty", "berserker"), ("jain_fairwood", "wildlander")])
    allev = list(ev)
    g = "grisban_the_thirsty"
    for a in [dict(type="start_turn", hero=g), dict(type="move", actor=g, path=[[1, 5], [2, 4]]),
              dict(type="gain_movement", actor=g, fatigue=1), dict(type="rest", hero=g), dict(type="end_turn", hero=g)]:
        s, e = engine.apply(s, a)
        allev += e
    assert replay(allev).to_dict() == s.to_dict()
    assert replay(json.loads(json.dumps(allev))).to_dict() == s.to_dict()          # JSON 으로 저장해도 동일


def test_apply_does_not_mutate_input_on_error(engine, game2):
    before = game2.to_dict()
    err(engine, game2, type="move", actor="grisban_the_thirsty", path=[[1, 5]])
    assert game2.to_dict() == before


def test_engine_has_no_randomness():
    import pathlib
    src = "".join(p.read_text(encoding="utf-8") for p in pathlib.Path(__file__).parents[1].glob("app/engine/*.py"))
    assert "import random" not in src and "from random" not in src and "time.time" not in src
