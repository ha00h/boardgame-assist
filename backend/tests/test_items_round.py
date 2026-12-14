"""장비 칸 '기타'(other) · 행운의 부적 · 느릅나무 대궁 시야 · 석궁 대상 이동 · 마법 지팡이 범위 피해 · 조종당하는 영웅의 제한.
규칙 근거: 장비 칸 u1.txt L1220-1249 ('Other' 2개) / 시야 u1.txt L1292-1304, ko L669-683 / 칸 수 세기와 시야 u1.txt L1376-1382, ko L746-752
/ 방어 주사위는 공격에서만 u1.txt L1427-1429, ko L798-800 / 자질시험 u1.txt L1652-1659 / 어두운 매력 카드 글(overlord_cards.json)"""
import pytest
T = "tomble_burrowell"

from app.engine import RuleError, replay
from app.controller import RandomController
from conftest import build, do, put
from test_cards import G, J, S0, give as give_ov, game
from test_equipment import PAIRS, equip, err, give, hero_turn, pick
from test_overlord_choices import charmed, controlled


def gray(f):
    return pick("gray", f)


def black(f):
    return pick("black", f)


# ------------------------------------------------------------------ 장비 칸 '기타'
def test_slot_other_replaces_trinket_and_limit_is_two(engine, static):
    assert static.shop_cards["ring_of_might"]["slot"] == "other" and static.shop_cards["ring_of_might"]["slot_ko"] == "기타"
    assert static.shop_cards["lucky_charm_shop"]["kind_ko"] == "장신구"                  # 카드 종류 표기는 그대로
    s = hero_turn(engine, G, "ring_of_might#1", "lucky_charm_shop#1", "mana_channeling#1")
    for i in ("ring_of_might#1", "lucky_charm_shop#1"):
        s = equip(engine, s, G, i)
    assert "기타 장비는 최대 2개" in err(engine, s, type="equip", hero=G, item="mana_channeling#1")


# ------------------------------------------------------------------ 행운의 부적
def thief_turn(engine, *insts):
    s, _ = build(engine, [(T, "thief"), (J, "wildlander")])
    give(s, T, *insts)
    return do(engine, s, type="start_turn", hero=T)


def test_lucky_charm_rerolls_attribute_test_and_must_accept_new_result(engine):
    s = thief_turn(engine)                                                              # 도적 시작 장비: 행운의 부적
    assert "lucky_charm" in s.heroes[T].equipment
    a = dict(type="attribute_test", actor=T, attribute="might", dice=[gray(6), black(5)])   # 방패 3+3=6 > 힘 → 실패
    _, ev = engine.apply(s, a)
    assert next(e for e in ev if e["type"] == "attribute_test")["data"]["passed"] is False
    lc = {"item": "lucky_charm", "dice": [gray(1), black(1)]}
    s2, ev = engine.apply(s, {**a, "lucky_charm": lc})
    d = next(e for e in ev if e["type"] == "attribute_test")["data"]
    assert d["passed"] is True and d["shields"] == 0
    assert "lucky_charm" in s2.heroes[T].exhausted
    assert "눕혀져" in err(engine, s2, **a, lucky_charm=lc)
    # 새 결과가 더 나빠도 따라야 함
    _, ev = engine.apply(s, dict(type="attribute_test", actor=T, attribute="might", dice=[gray(1), black(1)], lucky_charm={"item": "lucky_charm", "dice": [gray(6), black(5)]}))
    assert next(e for e in ev if e["type"] == "attribute_test")["data"]["passed"] is False


def test_lucky_charm_requires_equipped_charm_and_dice_input(engine):
    s = hero_turn(engine, G, "lucky_charm_shop#1")                                     # 광전사는 부적이 없음
    a = dict(type="attribute_test", actor=G, attribute="might", dice=[gray(6), black(5)])
    assert "장착한 행운의 부적" in err(engine, s, **a, lucky_charm={"item": "lucky_charm_shop#1", "dice": [gray(1), black(1)]})
    s = equip(engine, s, G, "lucky_charm_shop#1")
    assert "장착한 행운의 부적" in err(engine, s, **a, lucky_charm={"item": "ring_of_might#1", "dice": [gray(1), black(1)]})
    assert "회색+검정 방어 주사위 2개" in err(engine, s, **a, lucky_charm={"item": "lucky_charm_shop#1", "dice": [gray(1)]})
    assert "주사위" in err(engine, s, type="attribute_test", actor=G, attribute="might", dice=None, lucky_charm={"item": "lucky_charm_shop#1", "dice": [gray(1), black(1)]})
    s2 = do(engine, s, **a, lucky_charm={"item": "lucky_charm_shop#1", "dice": [gray(1), black(1)]})
    assert "lucky_charm_shop#1" in s2.heroes[G].exhausted


def test_lucky_charm_on_overlord_card_test_and_start_of_turn_condition_test(engine):
    s, _ = game(engine, ov_first=("dash#1", "dash#2"))
    give(s, G, "lucky_charm_shop#1")
    s = do(engine, s, type="start_turn", hero=G)
    s = equip(engine, s, G, "lucky_charm_shop#1")
    s = do(engine, s, type="end_turn", hero=G)
    s = do(engine, s, type="start_turn", hero=J)
    s = do(engine, s, type="end_turn", hero=J)
    give_ov(s, "dark_charm#1")
    fail = [gray(6), black(5)]
    LC = "lucky_charm_shop#1"
    s1, ev = engine.apply(s, dict(type="play_overlord_card", card="dark_charm#1", target=G, test=fail))
    assert s1.charmed_hero == G
    s2, ev = engine.apply(s, dict(type="play_overlord_card", card="dark_charm#1", target=G, test=fail, lucky_charm={"item": LC, "dice": [S0, S0]}))
    assert s2.charmed_hero is None and LC in s2.heroes[G].exhausted                  # 다시 굴려 통과 → 조종 안 됨
    # 턴 시작 상태 시험
    t_ = s
    for m in list(t_.monsters):
        t_ = do(engine, t_, type="activate_monster", monster=m)
        t_ = do(engine, t_, type="end_activation", monster=m)
    t_ = do(engine, t_, type="end_overlord_turn").clone()
    t_.heroes[G].conditions.append("diseased")
    base = dict(type="start_turn", hero=G, tests={"diseased": fail})
    _, ev = engine.apply(t_, base)
    assert next(e for e in ev if e["type"] == "condition_test")["data"]["passed"] is False
    t2, ev = engine.apply(t_, {**base, "lucky_charm": {"condition": "diseased", "item": LC, "dice": [S0, S0]}})
    assert next(e for e in ev if e["type"] == "condition_test")["data"]["passed"] is True and LC in t2.heroes[G].exhausted
    assert "diseased" not in t2.heroes[G].conditions
    assert "다시 굴릴 상태 시험" in err(engine, t_, **base, lucky_charm={"condition": "nope", "item": LC, "dice": [S0, S0]})


# ------------------------------------------------------------------ 느릅나무 대궁
def los_setup(engine, with_bow):
    s = hero_turn(engine, J, "elm_longbow#1")
    if with_bow:
        s = equip(engine, s, J, "elm_longbow#1", unequip=["yew_shortbow"])
    put(s, J, (0, 0)); put(s, G, (0, 1)); put(s, "goblin_archer_1", (0, 3))          # 제인과 고블린 사이에 영웅(0,1)
    return s


def test_elm_longbow_adjacent_figures_do_not_block_los(engine):
    plain = los_setup(engine, False)
    atk = dict(type="attack", actor=J, target="goblin_archer_1", dice=[{"damage": 2, "range": 5}, {"damage": 1, "range": 3}],
               defense=[S0] * len(plain.monsters["goblin_archer_1"].defense))
    assert "시야선" in err(engine, plain, **atk, weapon="yew_shortbow")
    bow = los_setup(engine, True)
    _, ev = engine.apply(bow, {**atk, "weapon": "elm_longbow#1"})
    assert next(e for e in ev if e["type"] == "attack_resolved")["data"]["miss"] is False
    # 인접하지 않은 말은 여전히 막음: 막는 영웅을 (0,2) 로 (제인과 인접하지 않음)
    far = bow.clone()
    put(far, J, (0, 0)); put(far, G, (0, 2)); put(far, "goblin_archer_1", (0, 4))     # 막는 영웅이 제인에게서 2칸
    assert "시야선" in err(engine, far, **atk, weapon="elm_longbow#1")


# ------------------------------------------------------------------ 석궁
def crossbow_setup(engine):
    s = hero_turn(engine, G, "crossbow#1")
    s = equip(engine, s, G, "crossbow#1", unequip=["chipped_greataxe"])
    put(s, "goblin_archer_1", (0, 3))
    return s


CB = "crossbow#2"       # [서지]: +1[체력] 그리고 대상을 1 칸 움직인다


def cb_atk(s, **kw):
    return dict(type="attack", actor=G, target="goblin_archer_1", weapon="crossbow#1", dice=[{"damage": 0, "range": 5, "surge": 1}, {"damage": 0, "range": 3}],
                defense=[S0] * len(s.monsters["goblin_archer_1"].defense), **kw)


def test_crossbow_surge_moves_target_one_square_by_attacker_input(engine):
    s = crossbow_setup(engine)
    assert "push_to" in err(engine, s, **cb_atk(s, surges=[CB]))
    s2, ev = engine.apply(s, cb_atk(s, surges=[CB], push_to=[1, 3]))
    assert s2.monsters["goblin_archer_1"].position == (1, 3) and s2.monsters["goblin_archer_1"].cells == [(1, 3)]
    assert any(e["type"] == "figure_pushed" for e in ev)
    assert next(e for e in ev if e["type"] == "attack_resolved")["data"]["damage_total"] >= 1
    assert "인접한 칸이 아닙니다" in err(engine, s, **cb_atk(s, surges=[CB], push_to=[2, 3]))
    assert "push_to 는" in err(engine, s, **cb_atk(s, push_to=[1, 3]))
    blocked = s.clone()
    put(blocked, J, (1, 3))
    assert "다른 말이 있어" in err(engine, blocked, **cb_atk(s, surges=[CB], push_to=[1, 3]))


def test_crossbow_push_not_when_target_defeated_and_large_monster_unsupported(engine):
    s = crossbow_setup(engine)
    s.monsters["goblin_archer_1"].damage = s.monsters["goblin_archer_1"].max_health - 1
    s2, ev = engine.apply(s, cb_atk(s, surges=[CB], push_to=[1, 3]))
    assert "goblin_archer_1" not in s2.monsters and not any(e["type"] == "figure_pushed" for e in ev)
    big = crossbow_setup(engine)
    put(big, "ettin_1", (2, 2))
    a = dict(type="attack", actor=G, target="ettin_1", weapon="crossbow#1", dice=[{"damage": 0, "range": 5, "surge": 1}, {"damage": 0, "range": 3}], defense=[S0, S0],
             surges=[CB], push_to=[1, 3], line_of_sight=True)
    assert "거대 몬스터" in err(engine, big, **a)


# ------------------------------------------------------------------ 마법 지팡이
MS = "magic_staff#0"    # [서지]: 대상의 3 칸 이내에 있는 다른 몬스터에게 1[체력]


def staff_setup(engine):
    s = hero_turn(engine, J, "magic_staff#1")
    s = equip(engine, s, J, "magic_staff#1", unequip=["yew_shortbow"])
    put(s, J, (0, 0)); put(s, "goblin_archer_1", (0, 3)); put(s, "goblin_archer_2", (2, 3))
    return s


def ms_atk(s, **kw):
    return dict(type="attack", actor=J, target="goblin_archer_1", weapon="magic_staff#1", line_of_sight=True,
                dice=[{"damage": 2, "range": 5, "surge": 1}, {"damage": 1}], defense=[S0] * len(s.monsters["goblin_archer_1"].defense), **kw)


def test_magic_staff_surge_damages_another_monster_within_three_without_defense(engine):
    s = staff_setup(engine)
    assert "splash_target" in err(engine, s, **ms_atk(s, surges=[MS]))
    assert "다른 몬스터여야" in err(engine, s, **ms_atk(s, surges=[MS], splash_target="goblin_archer_1"))
    s2, ev = engine.apply(s, ms_atk(s, surges=[MS], splash_target="goblin_archer_2"))
    assert s2.monsters["goblin_archer_2"].damage == 1
    assert any(e["type"] == "splash_damage" for e in ev)
    far = s.clone()
    put(far, "goblin_archer_2", (4, 3))                                                  # 대상에서 거리 4
    assert "3칸 이내에 있지 않습니다" in err(engine, far, **ms_atk(s, surges=[MS], splash_target="goblin_archer_2"))
    assert "splash_target 은" in err(engine, s, **ms_atk(s, splash_target="goblin_archer_2"))
    # 대상이 쓰러져도 범위 피해는 적용 (애매 — 현재 동작)
    dead = s.clone()
    dead.monsters["goblin_archer_1"].damage = dead.monsters["goblin_archer_1"].max_health - 1
    s3, _ = engine.apply(dead, ms_atk(s, surges=[MS], splash_target="goblin_archer_2"))
    assert "goblin_archer_1" not in s3.monsters and s3.monsters["goblin_archer_2"].damage == 1


# ------------------------------------------------------------------ 조종당하는 영웅 제한
def test_controlled_hero_only_moves_and_basic_attacks_with_equipped_weapon(engine):
    s = controlled(engine)
    for a in (dict(type="rest", hero=G), dict(type="search", hero=G, pos=[2, 2]), dict(type="use_skill", hero=G, skill_id="rage"),
              dict(type="equip", hero=G, item="leather_armor#1"), dict(type="use_search_card", hero=G, card="potion_life#1"),
              dict(type="gain_movement", actor=G, fatigue=1), dict(type="discard_condition", actor=G)):
        assert "조종당하는 영웅은 이동과" in err(engine, s, **a), a
    atk = dict(type="attack", actor=G, target=G, dice=[{"damage": 1}, {"damage": 0, "surge": 1}], defense=[S0])
    assert "장착한 무기로 공격합니다" in err(engine, s, **atk)                              # 무기가 있는데 맨손
    s2, ev = engine.apply(s, {**atk, "weapon": "chipped_greataxe", "dice": [{"damage": 1}, {"damage": 0}]})
    assert s2.heroes[G].damage == 1
    assert "기술" in err(engine, s, **atk, weapon="chipped_greataxe", surges=["recover_fatigue"]) or "사용할 수 없는" in err(engine, s, **atk, weapon="chipped_greataxe", surges=["recover_fatigue"])
    assert "사용할 수 없는" in err(engine, s, **atk, weapon="chipped_greataxe", surges=["recover_fatigue"])


def test_controlled_hero_may_use_own_weapon_surge(engine):
    s = controlled(engine)
    s2, ev = engine.apply(s, dict(type="attack", actor=G, target=J, weapon="chipped_greataxe", dice=[{"damage": 1, "surge": 1}, {"damage": 1}],
                                  defense=[S0], surges=["chipped_greataxe#0"]))
    assert s2.heroes[J].damage > 0


def test_random_controller_uses_equipped_weapon_only(engine):
    base = charmed(engine)
    for seed in range(10):
        _s, _ev, acts = RandomController(engine, seed).play(base, G)
        for a in acts:
            assert a["type"] in ("control_hero", "attack", "move", "end_control")
            if a["type"] == "attack":
                assert a.get("weapon") == "chipped_greataxe" and not a.get("surges")


def test_lucky_charm_on_trap_test_during_move(engine):
    from test_cards import hero_move_setup
    s = hero_move_setup(engine, "snare_trap#1")
    give(s, G, "lucky_charm_shop#1")
    s = equip(engine, s, G, "lucky_charm_shop#1")
    fail, ok = [{"shield": 3}, {"shield": 0}], [S0, S0]
    mv = dict(type="move", actor=G, path=[[1, 5], [2, 5], [3, 5]])
    assert "그 칸에서 이동 행동을 끝내야" in err(engine, s, **mv, traps=[{"card": "snare_trap#1", "cell": [1, 5], "test": fail}])
    s2, ev = engine.apply(s, {**mv, "traps": [{"card": "snare_trap#1", "cell": [1, 5], "test": fail,
                                               "lucky_charm": {"item": "lucky_charm_shop#1", "dice": ok}}]})
    assert s2.heroes[G].position == (3, 5) and "lucky_charm_shop#1" in s2.heroes[G].exhausted
    assert next(e for e in ev if e["type"] == "attribute_test")["data"]["passed"] is True
