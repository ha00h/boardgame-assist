"""dice.json 과 눈 선택(die/face) 입력."""
import json

import pytest

from app.engine import RuleError
from conftest import build, do, put, to_overlord_turn

G, J = "grisban_the_thirsty", "jain_fairwood"


def err(engine, s, **a):
    with pytest.raises(RuleError) as e:
        engine.apply(s, a)
    return str(e.value)


def pick(die, face):
    return {"die": die, "face": face}


def test_dice_json_shape(static):
    assert set(static.dice) == {"red", "blue", "yellow", "brown", "gray", "black"}
    for die in static.dice.values():
        assert [f["face"] for f in die["faces"]] == [1, 2, 3, 4, 5, 6]


def test_face_picks_resolve_through_dice_json(engine):
    s, _ = build(engine, [(G, "berserker"), (J, "wildlander")])
    put(s, G, (3, 6)); put(s, "ettin_1", (4, 6))
    s = do(engine, s, type="start_turn", hero=G)
    # 금간 거대도끼 = 파랑+빨강, 에틴 방어 = 회색 2개
    s2, ev = engine.apply(s, dict(type="attack", actor=G, target="ettin_1", weapon="chipped_greataxe",
                                  dice=[pick("blue", 2), pick("red", 6)], defense=[pick("gray", 2), pick("gray", 1)]))
    d = next(e for e in ev if e["type"] == "attack_resolved")["data"]
    # blue2 = dmg2 range2 surge1, red6 = dmg3 surge1 -> 5 / 방어 회색2 = 1
    assert (d["damage_total"], d["shields"], d["net"]) == (5, 1, 4)


def test_blue_miss_face_misses_whole_attack(engine):
    s, _ = build(engine, [(G, "berserker"), (J, "wildlander")])
    put(s, G, (3, 6)); put(s, "ettin_1", (4, 6))
    s = do(engine, s, type="start_turn", hero=G)
    s2, ev = engine.apply(s, dict(type="attack", actor=G, target="ettin_1", weapon="chipped_greataxe",
                                  dice=[pick("blue", 1), pick("red", 6)], defense=[pick("gray", 1), pick("gray", 1)]))
    d = next(e for e in ev if e["type"] == "attack_resolved")["data"]
    assert d["miss"] and s2.monsters["ettin_1"].damage == 0 and s2.actions_left == 1


def test_face_pick_validation(engine):
    s, _ = build(engine, [(G, "berserker"), (J, "wildlander")])
    put(s, G, (3, 6)); put(s, "ettin_1", (4, 6))
    s = do(engine, s, type="start_turn", hero=G)
    base = dict(type="attack", actor=G, target="ettin_1", weapon="chipped_greataxe", defense=[pick("gray", 1), pick("gray", 1)])
    assert "주사위 구성이 다릅니다" in err(engine, s, **base, dice=[pick("blue", 2), pick("yellow", 1)])   # 무기는 파랑+빨강
    assert "주사위 구성이 다릅니다" in err(engine, s, **base, dice=[pick("red", 2), pick("red", 1)])
    assert "눈 번호" in err(engine, s, **base, dice=[pick("blue", 7), pick("red", 1)])
    assert "알 수 없는 주사위" in err(engine, s, **base, dice=[pick("green", 1), pick("red", 1)])
    assert "섞을 수 없습니다" in err(engine, s, **base, dice=[pick("blue", 2), {"damage": 1}])
    assert "구성이 다릅니다" in err(engine, s, **{**base, "defense": [pick("red", 1), pick("gray", 1)]},
                                    dice=[pick("blue", 2), pick("red", 1)])
    assert "구성이 다릅니다" in err(engine, s, **{**base, "defense": [pick("brown", 1), pick("gray", 1)]},
                                  dice=[pick("blue", 2), pick("red", 1)])


def test_defense_pool_of_target_and_shield_input(engine):
    s, _ = build(engine, [("syndrael", "knight"), (G, "berserker")])
    s = to_overlord_turn(engine, s)
    put(s, "syndrael", (3, 6)); put(s, "goblin_archer_1", (4, 6))
    s = do(engine, s, type="activate_monster", monster="goblin_archer_1")
    # 고블린 궁수 부하 = 파랑+노랑, 신드래일 방어 = 회색
    s2, ev = engine.apply(s, dict(type="attack", actor="goblin_archer_1", target="syndrael",
                                  dice=[pick("blue", 3), pick("yellow", 4)], defense=[pick("gray", 6)]))
    d = next(e for e in ev if e["type"] == "attack_resolved")["data"]
    assert (d["damage_total"], d["shields"], d["net"]) == (4, 3, 1)              # 2+2, 회색 6 = 3


def test_stand_up_red_faces(engine):
    g = "grisban_the_thirsty"
    s, _ = build(engine, [(g, "berserker"), (J, "wildlander")])
    h = s.heroes[g]
    h.knocked_out, h.token_pos, h.position = True, (0, 6), None
    h.damage, h.fatigue = h.max_health, h.stamina
    s = do(engine, s, type="start_turn", hero=g)
    s = do(engine, s, type="stand_up", hero=g, dice=[pick("red", 6), pick("red", 5)])   # 빨강6 = 3+서지1, 빨강5 = 3
    h = s.heroes[g]
    assert h.damage == h.max_health - 6 and h.fatigue == h.stamina - 1
    s = do(engine, do(engine, build(engine, [(g, "berserker"), (J, "wildlander")])[0], type="start_turn", hero=g), type="end_turn", hero=g)


def test_stand_up_rejects_non_red(engine):
    g = "grisban_the_thirsty"
    s, _ = build(engine, [(g, "berserker"), (J, "wildlander")])
    h = s.heroes[g]
    h.knocked_out, h.token_pos, h.position = True, (0, 6), None
    h.damage, h.fatigue = h.max_health, h.stamina
    s = do(engine, s, type="start_turn", hero=g)
    assert "구성이 다릅니다" in err(engine, s, type="stand_up", hero=g, dice=[pick("yellow", 1), pick("red", 1)])
