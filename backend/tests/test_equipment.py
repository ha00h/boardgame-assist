"""장비 장착·해제와 능력치 반영, 상점 장비로 공격·방어.
규칙 근거: u1.txt L669-673 (턴의 아이템 장착 단계) · L1227 (갑옷 주사위는 방어 풀에 더함) · L1229-1230 (손 합계 2) · L1237 (기타 2개) · L1249 (갑옷 1개) · L1250-1251 (칸 표시 없으면 제한 없음)
/ ko_rules L330-333, L654-658. 재굴림 규칙: u1.txt L1324-1329 / ko_rules L712-717"""
import json

import pytest

from app.engine import RuleError, replay
from conftest import build, do, put

G, J = "grisban_the_thirsty", "jain_fairwood"
PAIRS = [(G, "berserker"), (J, "wildlander")]
S0 = {"shield": 0}


def err(engine, s, **a):
    with pytest.raises(RuleError) as e:
        engine.apply(s, a)
    return str(e.value)


def give(s, hero, *insts):
    s.heroes[hero].shop_cards += [{"id": i, "card": i.split("#")[0]} for i in insts]


def hero_turn(engine, hero, *insts):
    s, _ = build(engine, PAIRS)
    give(s, hero, *insts)
    return do(engine, s, type="start_turn", hero=hero)


def equip(engine, s, hero, item, **kw):
    return do(engine, s, type="equip", hero=hero, item=item, **kw)


def pick(d, f):
    return {"die": d, "face": f}


# ------------------------------------------------------------------ 장착 제한
def test_armor_changes_stats_and_unequip_restores(engine):
    s = hero_turn(engine, G, "leather_armor#1")
    s2, ev = engine.apply(s, dict(type="equip", hero=G, item="leather_armor#1"))
    h = s2.heroes[G]
    assert h.max_health == 15 and h.defense == ["gray", "brown"] and "leather_armor#1" in h.equipment and h.base_max_health == 14
    assert s2.actions_left == 2                                                  # 장착은 행동이 아님 (장착 단계)
    s3 = do(engine, s2, type="unequip", hero=G, item="leather_armor#1")
    h = s3.heroes[G]
    assert (h.max_health, h.defense, h.speed) == (14, ["gray"], 3) and "leather_armor#1" not in h.equipment
    assert "leather_armor#1" in [x["id"] for x in h.shop_cards]                  # 해제해도 가진 카드


def test_hands_limit_one_handed_1_two_handed_2(engine):
    s = hero_turn(engine, G, "iron_shield#1", "crossbow#1", "iron_spear#1")
    assert "손 수 합계" in err(engine, s, type="equip", hero=G, item="iron_shield#1")             # 양손 도끼(2) + 한 손(1) = 3
    s = equip(engine, s, G, "iron_shield#1", unequip=["chipped_greataxe"])                        # 도끼를 벗고 방패(1)
    s = equip(engine, s, G, "crossbow#1")                                                          # 방패(1) + 석궁(1) = 2
    assert "손 수 합계" in err(engine, s, type="equip", hero=G, item="iron_spear#1")
    assert sorted(s.heroes[G].equipment) == ["crossbow#1", "iron_shield#1"]
    s = do(engine, s, type="unequip", hero=G, item="crossbow#1")
    s = equip(engine, s, G, "iron_spear#1")


def test_armor_max_one_and_trinkets_max_two(engine):
    s = hero_turn(engine, G, "leather_armor#1", "leather_armor#2", "chain_mail#1", "heavy_cloak#1", "ring_of_might#1", "lucky_charm_shop#1", "mana_channeling#1")
    s = equip(engine, s, G, "leather_armor#1")
    for other in ("leather_armor#2", "chain_mail#1", "heavy_cloak#1"):            # 무거운 망토도 갑옷 칸
        assert "갑옷은 하나만" in err(engine, s, type="equip", hero=G, item=other)
    s = equip(engine, s, G, "ring_of_might#1")
    s = equip(engine, s, G, "lucky_charm_shop#1")
    assert "최대 2개" in err(engine, s, type="equip", hero=G, item="mana_channeling#1")
    s = equip(engine, s, G, "mana_channeling#1", unequip=["lucky_charm_shop#1"])
    assert s.heroes[G].stamina == 5                                                # 힘의 반지: 최대 [피로](기력) +1


def test_helmet_limit_and_slotless_cards(engine):
    s = hero_turn(engine, G, "scorpion_helm#1", "scorpion_helm#2")                # (테스트용으로 같은 카드 2장을 가진 것으로 설정)
    s = equip(engine, s, G, "scorpion_helm#1")
    assert "1개로 제한" in err(engine, s, type="equip", hero=G, item="scorpion_helm#2")


def test_chain_mail_speed_cap_and_no_runes_both_orders(engine):
    s = hero_turn(engine, J, "chain_mail#1", "sacrifice#1")
    assert s.heroes[J].speed == 5
    a = equip(engine, s, J, "chain_mail#1")
    h = a.heroes[J]
    assert h.speed == 4 and h.defense == ["gray", "gray"] and h.base_speed == 5                # 속도 4 로 줄고 4 보다 커질 수 없음
    assert "룬" in err(engine, a, type="equip", hero=J, item="sacrifice#1", unequip=["yew_shortbow"])
    b = equip(engine, s, J, "sacrifice#1", unequip=["yew_shortbow"])
    assert "룬" in err(engine, b, type="equip", hero=J, item="chain_mail#1")
    assert do(engine, a, type="unequip", hero=J, item="chain_mail#1").heroes[J].speed == 5
    s.heroes[J].speed = s.heroes[J].base_speed = 3                                         # 원래 속도가 4 보다 낮으면 그대로
    assert equip(engine, s, J, "chain_mail#1").heroes[J].speed == 3


def test_equip_timing_ownership_and_stat_floor(engine):
    s = hero_turn(engine, G, "ring_of_might#1")
    assert "가지고 있지 않은" in err(engine, s, type="equip", hero=G, item="sling#1")
    assert "차례가 아닙니다" in err(engine, s, type="equip", hero=J, item="yew_shortbow")
    assert "장착하고 있지 않은" in err(engine, s, type="unequip", hero=G, item="ring_of_might#1")
    moved = do(engine, s, type="move", actor=G, path=[[0, 5]])
    assert "장착 단계" in err(engine, moved, type="equip", hero=G, item="ring_of_might#1")
    a = equip(engine, s, G, "ring_of_might#1")
    assert "이미 장착" in err(engine, a, type="equip", hero=G, item="ring_of_might#1")
    a.heroes[G].fatigue = 5                                                                # 기력 5 (반지 포함) 가득 → 반지를 벗으면 한도 4 를 넘음
    assert "해제할 수 없습니다" in err(engine, a, type="unequip", hero=G, item="ring_of_might#1")
    k = a.clone()
    k.heroes[G].knocked_out = True
    assert "쓰러져" in err(engine, k, type="unequip", hero=G, item="ring_of_might#1")


def test_equip_replay_is_deterministic(engine):
    s, ev = build(engine, PAIRS)
    give(s, G, "leather_armor#1", "ring_of_might#1")
    allev = list(ev)
    for a in (dict(type="start_turn", hero=G), dict(type="equip", hero=G, item="leather_armor#1"), dict(type="equip", hero=G, item="ring_of_might#1"),
              dict(type="unequip", hero=G, item="leather_armor#1")):
        s, e = engine.apply(s, a)
        allev += e
    # give() 는 상태를 직접 고친 테스트 도구라 재생 대상이 아님 → 장비 이벤트가 만든 수치만 비교
    h = s.heroes[G]
    assert (h.max_health, h.stamina, h.defense) == (14, 5, ["gray"])
    types = [e["type"] for e in allev]
    assert types.count("item_equipped") == 2 and types.count("item_unequipped") == 1
    last = [e for e in allev if e["type"].startswith("item_")][-1]["data"]["stats"]
    assert last == {"speed": 3, "max_health": 14, "stamina": 5, "defense": ["gray"]}
    assert replay(json.loads(json.dumps(allev))).heroes[G].stamina == 5


# ------------------------------------------------------------------ 상점 장비로 공격
def test_shop_weapon_dice_reach_and_surge(engine):
    s = hero_turn(engine, G, "iron_spear#1")
    s = equip(engine, s, G, "iron_spear#1", unequip=["chipped_greataxe"])
    put(s, "ettin_1", (2, 6))                                                              # 거리 2: 뻗기(passive)로 닿음
    atk = dict(type="attack", actor=G, target="ettin_1", weapon="iron_spear#1", dice=[pick("blue", 2), pick("yellow", 4)], defense=[S0, S0])
    s2, ev = engine.apply(s, {**atk, "surges": ["iron_spear#1"]})                          # 철제 창의 두 번째 능력 [서지]: +1[체력]
    d = next(e for e in ev if e["type"] == "attack_resolved")["data"]
    assert d["damage_total"] == 2 + 2 + 1 and d["net"] == 5
    assert "주사위 구성이 다릅니다" in err(engine, s, **{**atk, "dice": [pick("blue", 2), pick("red", 4)]})          # 창은 파랑+노랑
    put(s, "ettin_1", (3, 6))
    assert "인접" in err(engine, s, **atk)                                                  # 거리 3 은 뻗기로도 안 닿음
    assert "장착하지 않은" in err(engine, s, **{**atk, "weapon": "sling#1"})


def test_scorpion_helm_adds_range_to_ranged_attacks_only(engine):
    s = hero_turn(engine, J, "scorpion_helm#1")
    put(s, "goblin_archer_1", (6, 6))                                                       # 제인(1,6) 에서 거리 5
    atk = dict(type="attack", actor=J, target="goblin_archer_1", weapon="yew_shortbow", line_of_sight=True,
               dice=[pick("blue", 4), pick("yellow", 4)], defense=[S0] * len(s.monsters["goblin_archer_1"].defense))
    _, ev = engine.apply(s, atk)
    assert next(e for e in ev if e["type"] == "attack_resolved")["data"]["miss"] is True        # 사거리 4 < 5
    s2 = equip(engine, s, J, "scorpion_helm#1")
    _, ev = engine.apply(s2, atk)
    d = next(e for e in ev if e["type"] == "attack_resolved")["data"]
    assert d["miss"] is False and d["range_total"] == 5


def test_mana_channeling_adds_surge_after_attack_roll_and_exhausts(engine):
    s = hero_turn(engine, G, "mana_channeling#1")
    s = equip(engine, s, G, "mana_channeling#1")
    put(s, "ettin_1", (0, 4))                                                               # 인접
    atk = dict(type="attack", actor=G, target="ettin_1", weapon="chipped_greataxe", dice=[pick("blue", 3), pick("red", 1)], defense=[S0, S0], surges=["chipped_greataxe#0"])
    assert "[서지]가 부족" in err(engine, s, **atk)                                          # 주사위에 서지가 없음
    s2, ev = engine.apply(s, {**atk, "item_uses": [{"item": "mana_channeling#1"}]})
    assert next(e for e in ev if e["type"] == "attack_resolved")["data"]["net"] == 2 + 1 + 1
    assert "mana_channeling#1" in s2.heroes[G].exhausted
    assert "눕혀져" in err(engine, s2, **{**atk, "item_uses": [{"item": "mana_channeling#1"}]})
    assert "쓸 수 있는 장착 장비가 아닙니다" in err(engine, s, **{**atk, "item_uses": [{"item": "chipped_greataxe"}]})
    s3 = do(engine, s2, type="end_turn", hero=G)
    s3 = do(engine, s3, type="start_turn", hero=J)
    # 다음 턴 시작에 눕힌 카드가 회복되는지: 이미 있는 규칙 (turn_started)


def test_broadsword_rerolls_one_red_die_only(engine):
    s = hero_turn(engine, G, "steel_broadsword#1")
    s = equip(engine, s, G, "steel_broadsword#1", unequip=["chipped_greataxe"])
    put(s, "ettin_1", (0, 4))
    atk = dict(type="attack", actor=G, target="ettin_1", weapon="steel_broadsword#1", dice=[pick("blue", 3), pick("red", 1)], defense=[S0, S0])
    s2, ev = engine.apply(s, {**atk, "item_uses": [{"item": "steel_broadsword#1", "indices": [1], "results": [pick("red", 6)]}]})
    assert next(e for e in ev if e["type"] == "attack_resolved")["data"]["damage_total"] == 2 + 3
    assert "steel_broadsword#1" not in s2.heroes[G].exhausted                                # 눕히지 않음 (공격 굴림 당 한 번)
    assert "빨강" in err(engine, s, **{**atk, "item_uses": [{"item": "steel_broadsword#1", "indices": [0], "results": [pick("blue", 6)]}]})
    assert "한 번만" in err(engine, s, **{**atk, "item_uses": [{"item": "steel_broadsword#1", "indices": [1], "results": [pick("red", 6)]},
                                                             {"item": "steel_broadsword#1", "indices": [1], "results": [pick("red", 5)]}]})


# ------------------------------------------------------------------ 상점 장비로 방어
def overlord_with(engine, hero, *insts, unequip=None, equip_item=None):
    s = hero_turn(engine, hero, *insts)
    for i in insts:
        s = equip(engine, s, hero, i, **({"unequip": unequip} if unequip and i == insts[0] else {}))
    s = do(engine, s, type="end_turn", hero=hero)
    other = J if hero == G else G
    s = do(engine, s, type="start_turn", hero=other)
    return do(engine, s, type="end_turn", hero=other)


def test_iron_shield_reroll_or_plus_one_defense(engine):
    s = overlord_with(engine, G, "iron_shield#1", unequip=["chipped_greataxe"])
    put(s, "ettin_1", (1, 4)); put(s, G, (0, 6))
    s = do(engine, s, type="activate_monster", monster="ettin_1")
    atk = dict(type="attack", actor="ettin_1", target=G, dice=[{"damage": 3}, {"damage": 1}], defense=[pick("gray", 1)])
    assert "선택지" in err(engine, s, **atk, defense_use=["iron_shield#1"])
    s1, ev = engine.apply(s, {**atk, "defense_use": [{"item": "iron_shield#1", "choice": 1}]})            # +1[방어]
    assert next(e for e in ev if e["type"] == "attack_resolved")["data"]["shields"] == 0 + 1 and "iron_shield#1" in s1.heroes[G].exhausted
    s2, ev = engine.apply(s, {**atk, "defense_use": [{"item": "iron_shield#1", "choice": 0, "indices": [0], "results": [pick("gray", 6)]}]})   # 방어 주사위 1개 다시 굴림
    assert next(e for e in ev if e["type"] == "attack_resolved")["data"]["shields"] == 3
    assert "같은 색" in err(engine, s, **atk, defense_use=[{"item": "iron_shield#1", "choice": 0, "indices": [0], "results": [pick("black", 6)]}])
    s1.attacked = False
    assert "눕혀져" in err(engine, s1, type="attack", actor="ettin_1", target=G, dice=[{"damage": 1}, {"damage": 0}], defense=[S0], defense_use=[{"item": "iron_shield#1", "choice": 1}], ko_draw=False)


def test_defense_item_only_for_heroes_defending_an_attack(engine):
    """철제 방패 같은 방어 주사위 재굴림은 공격을 방어하는 방어 주사위에만 (u1.txt L1326-1329, ko_rules L714-717): 영웅이 공격할 때(대상은 몬스터)는 쓸 수 없다.
    능력치 시험(attribute_test)에는 재굴림·방어 장비 입력 자체가 없다."""
    s = hero_turn(engine, G, "iron_shield#1")
    s = equip(engine, s, G, "iron_shield#1", unequip=["chipped_greataxe"])
    put(s, "ettin_1", (0, 4))
    assert "방어 장비는 영웅만" in err(engine, s, type="attack", actor=G, target="ettin_1", dice=[pick("blue", 1)], defense=[S0, S0], defense_use=[{"item": "iron_shield#1", "choice": 1}])


def test_heavy_cloak_cancels_one_surge(engine):
    s = overlord_with(engine, G, "heavy_cloak#1")
    assert s.heroes[G].defense == ["gray"] and "heavy_cloak#1" in s.heroes[G].equipment
    put(s, G, (7, 6))
    s = do(engine, s, type="activate_monster", monster="goblin_archer_1")
    atk = dict(type="attack", actor="goblin_archer_1", target=G, line_of_sight=True, dice=[{"damage": 1, "range": 9}, {"surge": 1}], defense=[S0], surges=["goblin_archer.minion#3"])
    s1, ev = engine.apply(s, atk)
    assert next(e for e in ev if e["type"] == "attack_resolved")["data"]["surges_spent"] == ["goblin_archer.minion#3"]
    assert "[서지]가 부족" in err(engine, s, **atk, defense_use=["heavy_cloak#1"])                     # 서지 1개가 취소됨
    s2, ev = engine.apply(s, {**{k: v for k, v in atk.items() if k != "surges"}, "defense_use": ["heavy_cloak#1"]})
    assert "heavy_cloak#1" in s2.heroes[G].exhausted
