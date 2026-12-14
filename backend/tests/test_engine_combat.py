"""공격 해석: 입력 주사위 · [서지] 선택 · 사거리 · 방어 · 쓰러짐. 모든 결과는 입력값이라 난수 없음."""
import pytest

from app.engine import RuleError
from conftest import build, do, put, to_overlord_turn

G, J = "grisban_the_thirsty", "jain_fairwood"
Z = {"damage": 0}


def err(engine, s, **a):
    with pytest.raises(RuleError) as e:
        engine.apply(s, a)
    return str(e.value)


def hero_turn(engine, pairs, hero, positions=None):
    """pairs 로 게임을 만들고 hero 의 턴을 시작한 상태."""
    s, _ = build(engine, pairs)
    for i, p in (positions or {}).items():
        put(s, i, p)
    return do(engine, s, type="start_turn", hero=hero)


def last_attack(engine, s, **a):
    s2, ev = engine.apply(s, a)
    return s2, next(e for e in ev if e["type"] == "attack_resolved")["data"]


# ------------------------------------------------------------------ [서지] 선택
def test_surge_damage_chosen_by_player(engine):
    s = hero_turn(engine, [(G, "berserker"), (J, "wildlander")], G, {G: (3, 6), "ettin_1": (4, 6)})
    atk = dict(type="attack", actor=G, target="ettin_1", weapon="chipped_greataxe",
               dice=[{"damage": 2, "range": 1}, {"damage": 1, "surge": 2}], defense=[{"shield": 1}, 0])
    s1, d = last_attack(engine, s, **atk, surges=["chipped_greataxe#0", "chipped_greataxe#1"])
    assert (d["damage_total"], d["shields"], d["net"]) == (5, 1, 4)
    assert s1.monsters["ettin_1"].damage == 4 and s1.actions_left == 1
    s2, d = last_attack(engine, s, **atk, surges=["chipped_greataxe#1"])           # 하나만 쓰면 +1 만
    assert d["net"] == 3
    s3, d = last_attack(engine, s, **atk)                                           # 안 쓰면 +0
    assert d["net"] == 2


def test_surge_errors(engine):
    s = hero_turn(engine, [(G, "berserker"), (J, "wildlander")], G, {G: (3, 6), "ettin_1": (4, 6)})
    base = dict(type="attack", actor=G, target="ettin_1", weapon="chipped_greataxe",
                dice=[{"damage": 2, "range": 1}, {"damage": 1, "surge": 1}], defense=[0, 0])
    assert "[서지]가 부족" in err(engine, s, **base, surges=["chipped_greataxe#0", "chipped_greataxe#1"])
    assert "한 번만" in err(engine, s, **base, surges=["chipped_greataxe#0", "chipped_greataxe#0"])
    assert "사용할 수 없는" in err(engine, s, **base, surges=["nope"])
    assert "주사위 2개" in err(engine, s, **{**base, "dice": [{"damage": 1}]})
    assert "방어 주사위 2개" in err(engine, s, **{**base, "defense": [0]})


def test_surge_recovers_one_fatigue_and_x_is_miss(engine):
    s = hero_turn(engine, [(G, "berserker"), (J, "wildlander")], G, {G: (3, 6), "ettin_1": (4, 6)})
    s.heroes[G].fatigue = 2
    base = dict(type="attack", actor=G, target="ettin_1", weapon="chipped_greataxe", defense=[0, 0])
    s1, d = last_attack(engine, s, **base, dice=[{"damage": 1}, {"surge": 2}], surges=["chipped_greataxe#0", "recover_fatigue"])
    assert s1.heroes[G].fatigue == 1 and d["net"] == 2
    s2, d = last_attack(engine, s, **base, dice=[{"miss": True}, {"damage": 3, "surge": 2}], surges=[])
    assert d["miss"] and s2.monsters["ettin_1"].damage == 0 and s2.actions_left == 1       # X: 나머지 결과 무시


def test_options_listing(engine):
    s, _ = build(engine, [(G, "berserker"), ("widow_tarha", "runemaster")])
    ids = [o["id"] for o in engine.surge_options(s, G, "chipped_greataxe")]
    assert ids == ["chipped_greataxe#0", "chipped_greataxe#1", "recover_fatigue"]
    ids = [o["id"] for o in engine.surge_options(s, "widow_tarha", "arcane_bolt")]
    assert ids == ["arcane_bolt#0", "arcane_bolt#1", "runic_knowledge", "recover_fatigue"]
    assert [o["id"] for o in engine.surge_options(s, "goblin_archer_1")] == ["goblin_archer.minion#2", "goblin_archer.minion#3"]


# ------------------------------------------------------------------ 사거리 · 관통 · 상태
def test_pierce_and_range_surges(engine):
    pairs = [("widow_tarha", "runemaster"), (G, "berserker")]
    s = hero_turn(engine, pairs, "widow_tarha", {"widow_tarha": (3, 6), "goblin_archer_1": (6, 6)})   # 거리 3
    base = dict(type="attack", actor="widow_tarha", target="goblin_archer_1", weapon="arcane_bolt",
                dice=[{"damage": 1, "range": 2}, {"damage": 2, "range": 1, "surge": 2}], defense=[{"shield": 2}])
    s1, d = last_attack(engine, s, **base, surges=["arcane_bolt#1"])                 # 관통 2 -> 방어 무시
    assert d["net"] == 3 and "goblin_archer_1" not in s1.monsters
    s2, d = last_attack(engine, s, **base)
    assert d["net"] == 1 and s2.monsters["goblin_archer_1"].damage == 1


def test_range_check_and_range_surge(engine):
    s = hero_turn(engine, [(J, "wildlander"), (G, "berserker")], J, {J: (2, 6), "goblin_archer_1": (7, 6)})   # 거리 5
    base = dict(type="attack", actor=J, target="goblin_archer_1", weapon="yew_shortbow", defense=[0])
    s1, d = last_attack(engine, s, **base, dice=[{"damage": 2, "range": 2}, {"surge": 1}])
    assert d["miss"] and "사거리" in d["reason"] and s1.actions_left == 1
    s2, d = last_attack(engine, s, **base, dice=[{"damage": 2, "range": 3}, {"surge": 1}], surges=["yew_shortbow#0"])   # +2 사거리
    assert not d["miss"] and "goblin_archer_1" not in s2.monsters


def test_stun_condition_only_when_damage_gets_through(engine):
    pairs = [("avric_albright", "disciple"), (G, "berserker")]
    s = hero_turn(engine, pairs, "avric_albright", {"avric_albright": (3, 6), "ettin_1": (4, 6)})
    base = dict(type="attack", actor="avric_albright", target="ettin_1", weapon="iron_mace",
                dice=[{"damage": 2}, {"surge": 1}], surges=["iron_mace#0"])
    s1, _ = last_attack(engine, s, **base, defense=[0, 0])
    assert s1.monsters["ettin_1"].conditions == ["stunned"]
    s2, d = last_attack(engine, s, **base, defense=[{"shield": 2}, 0])                # 피해 0 이면 상태 없음
    assert d["net"] == 0 and s2.monsters["ettin_1"].conditions == []


def test_heal_when_defeating_monster(engine):
    s = hero_turn(engine, [("widow_tarha", "necromancer"), (G, "berserker")], "widow_tarha",
                  {"widow_tarha": (3, 6), "goblin_archer_1": (5, 6)})
    s.heroes["widow_tarha"].damage = 3
    s1, _ = last_attack(engine, s, type="attack", actor="widow_tarha", target="goblin_archer_1", weapon="reapers_scythe",
                        dice=[{"damage": 3, "range": 3}, Z], defense=[0])
    assert "goblin_archer_1" not in s1.monsters and s1.heroes["widow_tarha"].damage == 2
    s.monsters["goblin_archer_1"].damage = 0                                          # 못 쓰러뜨리면 회복 없음
    s2, _ = last_attack(engine, s, type="attack", actor="widow_tarha", target="goblin_archer_1", weapon="reapers_scythe",
                        dice=[{"damage": 1, "range": 3}, Z], defense=[0])
    assert s2.heroes["widow_tarha"].damage == 3


def test_conditional_passive_adjacent_bonus(engine):
    pairs = [("tomble_burrowell", "thief"), (G, "berserker")]
    s = hero_turn(engine, pairs, "tomble_burrowell", {"tomble_burrowell": (3, 6), "goblin_archer_1": (4, 6)})
    base = dict(type="attack", actor="tomble_burrowell", target="goblin_archer_1", weapon="throwing_dagger",
                dice=[{"damage": 1, "range": 3}, Z], defense=[0])
    _, d = last_attack(engine, s, **base)
    assert d["damage_total"] == 2                                                      # 인접: +1
    put(s, "goblin_archer_1", (6, 6))
    _, d = last_attack(engine, s, **base)
    assert d["damage_total"] == 1                                                      # 거리 3: 보너스 없음


def test_reach_flag(engine):
    s = hero_turn(engine, [("ashrian", "spiritspeaker"), ("avric_albright", "disciple")], "ashrian",
                  {"ashrian": (3, 6), "goblin_archer_1": (5, 6)})
    s, d = last_attack(engine, s, type="attack", actor="ashrian", target="goblin_archer_1", weapon="oak_staff",
                       dice=[{"damage": 1}, Z], defense=[0])
    assert d["distance"] == 2
    s = hero_turn(engine, [("ashrian", "spiritspeaker"), ("avric_albright", "disciple")], "avric_albright",
                  {"avric_albright": (3, 6), "goblin_archer_1": (5, 6)})
    assert "인접" in err(engine, s, type="attack", actor="avric_albright", target="goblin_archer_1", weapon="iron_mace",
                        dice=[{"damage": 1}, Z], defense=[0])


def test_skill_attack_rage(engine):
    s = hero_turn(engine, [(G, "berserker"), (J, "wildlander")], G, {G: (3, 6), "ettin_1": (4, 6)})
    s1, d = last_attack(engine, s, type="attack", actor=G, target="ettin_1", weapon="chipped_greataxe", skill_id="rage",
                        dice=[{"damage": 1, "range": 1}, {"damage": 1}], defense=[0, 0])
    assert d["damage_total"] == 3 and s1.heroes[G].fatigue == 1 and s1.actions_left == 1       # 기술 공격 = 행동 1회
    assert "공격을 하는" in err(engine, s, type="attack", actor=G, target="ettin_1", skill_id="agility",
                               dice=[{"damage": 1}], defense=[0, 0])
    s.heroes[G].fatigue = 4
    assert "기력" in err(engine, s, type="attack", actor=G, target="ettin_1", skill_id="rage",
                        dice=[{"damage": 1}], defense=[0, 0])


def test_skill_surge_with_fatigue_cost(engine):
    pairs = [("widow_tarha", "runemaster"), (G, "berserker")]
    s = hero_turn(engine, pairs, "widow_tarha", {"widow_tarha": (3, 6), "goblin_archer_2": (4, 6)})
    base = dict(type="attack", actor="widow_tarha", target="goblin_archer_2", weapon="arcane_bolt",
                dice=[{"damage": 1, "range": 2}, {"damage": 1, "surge": 1}], defense=[0], surges=["runic_knowledge"])
    s1, d = last_attack(engine, s, **base)
    assert d["damage_total"] == 4 and s1.heroes["widow_tarha"].fatigue == 1             # 룬 지식: [피로]1 내고 +2
    s.heroes["widow_tarha"].fatigue = 4
    assert "기력" in err(engine, s, **base)


# ------------------------------------------------------------------ 방어 · 몬스터 공격 · 합법성
def _overlord_attack_setup(engine, hero_pairs, hero_pos, mon, mon_pos):
    s, _ = build(engine, hero_pairs)
    s = to_overlord_turn(engine, s)
    for k, v in hero_pos.items():
        put(s, k, v)
    put(s, mon, mon_pos)
    return do(engine, s, type="activate_monster", monster=mon)


def test_monster_attack_with_shield_and_surge(engine):
    S = "syndrael"
    s = _overlord_attack_setup(engine, [(S, "knight"), (G, "berserker")], {S: (3, 6)}, "goblin_archer_1", (5, 6))
    base = dict(type="attack", actor="goblin_archer_1", target=S, dice=[{"damage": 2, "range": 3}, {"surge": 1}], defense=[{"shield": 1}])
    s1, d = last_attack(engine, s, **base, surges=["goblin_archer.minion#3"], defense_use=["wooden_shield"])
    assert (d["damage_total"], d["shields"], d["net"]) == (3, 2, 1)                      # 공격 2+1, 방어 1+방패 1
    assert s1.heroes[S].damage == 1 and s1.heroes[S].exhausted == ["wooden_shield"] and s1.attacked
    assert "한 번만" in err(engine, s1, **{**base, "dice": [{"damage": 1, "range": 3}, Z]})
    s.heroes[S].exhausted = ["wooden_shield"]
    assert "눕혀" in err(engine, s, **base, defense_use=["wooden_shield"])
    assert "사용할 수 없는" in err(engine, s, **base, surges=["recover_fatigue"])            # 몬스터는 [피로] 회복 불가
    s.heroes[G].exhausted = []
    assert "방어에 쓸 수 없는" in err(engine, s, **{**base, "target": G}, defense_use=["wooden_shield"], line_of_sight=True)


def test_monster_reach_and_melee_limits(engine):
    s = _overlord_attack_setup(engine, [(G, "berserker"), (J, "wildlander")], {G: (3, 6)}, "ettin_1", (5, 6))
    s1, d = last_attack(engine, s, type="attack", actor="ettin_1", target=G, dice=[{"damage": 1}, {"damage": 1}], defense=[0])
    assert d["distance"] == 2                                                              # 에틴 뻗기
    put(s, "ettin_1", (6, 6))
    assert "인접" in err(engine, s, type="attack", actor="ettin_1", target=G, dice=[{"damage": 1}, {"damage": 1}], defense=[0])


def test_line_of_sight_blocks_ranged(engine):
    s = hero_turn(engine, [(J, "wildlander"), (G, "berserker")], J, {J: (4, 2), "goblin_archer_1": (8, 2)})   # 사이에 장애물 (6,2)
    base = dict(type="attack", actor=J, target="goblin_archer_1", weapon="yew_shortbow",
                dice=[{"damage": 1, "range": 6}, Z], defense=[0])
    assert "시야선" in err(engine, s, **base)
    do(engine, s, **base, line_of_sight=True)                                             # 입력으로 덮어쓸 수 있음


def test_knock_out_by_attack_and_cannot_target_ko(engine):
    s = _overlord_attack_setup(engine, [(G, "berserker"), (J, "wildlander")], {G: (3, 6)}, "ettin_1", (4, 6))
    s.heroes[G].damage = 13
    s1, d = last_attack(engine, s, type="attack", actor="ettin_1", target=G, dice=[{"damage": 3}, {"damage": 3}], defense=[{"shield": 1}])
    h = s1.heroes[G]
    assert h.knocked_out and h.damage == h.max_health            # 초과 피해는 무시
    s1 = do(engine, s1, type="end_activation", monster="ettin_1")
    s1 = do(engine, s1, type="activate_monster", monster="goblin_archer_1")
    assert "쓰러진 영웅" in err(engine, s1, type="attack", actor="goblin_archer_1", target=G,
                              dice=[{"damage": 1}, Z], defense=[0], line_of_sight=True)
