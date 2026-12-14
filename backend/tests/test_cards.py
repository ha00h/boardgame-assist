"""오버로드 기본 카드 15장·수색 카드 12장: 데이터, 덱(입력 순서), 뽑기 시점, 카드 플레이 시점, 효과, 능력치 시험.
규칙 근거(줄 번호): u1.txt L526-529, L815-822, L1099-1103, L1565-1566, L1652-1675, L1679-1709, L1763-1765, L735-736, L1003-1012
ko_rules.pdftotext_layout.txt L226-227, L235-237, L533-535, L872, L908, L937-945, L959"""
import json

import pytest

from app.decks import overlord_deck, reshuffle_order, search_deck, shuffled
from app.engine import RuleError, validate_tree, replay
from conftest import ENTRANCE, build, do, put, to_overlord_turn

G, J = "grisban_the_thirsty", "jain_fairwood"
PAIRS = [(G, "berserker"), (J, "wildlander")]
S0 = {"shield": 0}


def err(engine, s, **a):
    with pytest.raises(RuleError) as e:
        engine.apply(s, a)
    return str(e.value)


def order(ids, first):
    """덱 순서: first 에 적은 카드를 맨 위에 두고 나머지는 그대로."""
    rest = [i for i in ids if i not in first]
    return list(first) + rest


def game(engine, ov_first=(), se_first=(), **kw):
    st = engine.static
    return build(engine, PAIRS, overlord_deck=order(overlord_deck(st, 1), ov_first),
                 search_deck=order(search_deck(st, 1), se_first), **kw)


def give(s, inst):
    """테스트용: 오버로드 덱에서 카드를 손으로."""
    if inst in s.overlord_hand:
        return
    s.overlord_deck.remove(inst)
    s.overlord_hand.append(inst)


def give_search(s, hero, inst):
    s.search_deck.remove(inst)
    s.heroes[hero].search_cards.append({"id": inst, "card": inst.split("#")[0], "flipped": False})


def overlord_turn(engine, s):
    return to_overlord_turn(engine, s)


# ------------------------------------------------------------------ 데이터
def test_card_data_counts_and_effects_valid(static):
    ov, se = static.overlord_cards, static.search_cards
    assert len(ov) == 10 and sum(c["count"] for c in ov.values()) == 15
    assert len(se) == 8 and sum(c["count"] for c in se.values()) == 12
    assert validate_tree(ov) == [] and validate_tree(se) == []
    assert all(c["xp"] == 0 and c["set"] == "기본" and c["source"] == "사용자 사진 확인 2026-12-14" for c in ov.values())
    assert all(c["timing"] == c["effects"]["trigger"] for c in list(ov.values()) + list(se.values()))
    assert {c["type"] for c in ov.values()} == {"사건", "마법", "함정"} and {c["type"] for c in se.values()} == {"포션", "아이템", "특수"}
    assert [c["gold"] for c in se.values()] == [25, 25, 50, 50, 0, 50, 0, 50]
    assert "스턴" in ov["pit_trap"]["text_ko"] and ov["pit_trap"]["terms"]["스턴"].startswith("기절")
    assert ov["pit_trap"]["effects"]["apply"][0]["params"]["on_fail"][1]["params"]["if_none_condition"] == "stunned"
    assert "shop_note" in se["treasure_chest"]


def test_deck_ids_and_seeded_shuffle(static):
    ids = static.overlord_deck_ids()
    assert len(ids) == 15 and len(set(ids)) == 15 and "dash#2" in ids and "pit_trap#2" not in ids
    assert len(static.search_deck_ids()) == 12
    assert shuffled(ids, 7) == shuffled(list(reversed(ids)), 7) != shuffled(ids, 8)      # seed 만으로 결정
    assert sorted(overlord_deck(static, 3)) == sorted(ids)


# ------------------------------------------------------------------ 덱 준비·뽑기
def test_setup_draws_hero_count_cards_in_given_order(engine):
    s, ev = game(engine, ov_first=("frenzy#1", "dash#2"))
    assert s.overlord_hand == ["frenzy#1", "dash#2"] and len(s.overlord_deck) == 13 and s.overlord_on
    assert [e["type"] for e in ev].count("overlord_card_drawn") == 2
    assert len(s.search_deck) == 12 and s.search_on


def test_deck_validation_and_off_by_default(engine):
    ids = engine.static.overlord_deck_ids()
    with pytest.raises(RuleError, match="15장"):
        build(engine, PAIRS, overlord_deck=ids[:14])
    with pytest.raises(RuleError, match="12장"):
        build(engine, PAIRS, search_deck=["nothing#1"])
    s, _ = build(engine, PAIRS)
    assert not s.overlord_on and s.overlord_hand == []
    s = to_overlord_turn(engine, s)
    assert s.overlord_hand == []                                             # 덱을 안 주면 카드 기능 꺼짐


def test_draw_at_overlord_turn_start_and_when_hero_knocked_out(engine):
    s, _ = game(engine, ov_first=("dash#1", "dash#2", "frenzy#1", "frenzy#2"))
    s = overlord_turn(engine, s)
    assert s.overlord_hand == ["dash#1", "dash#2", "frenzy#1"]               # 턴 시작에 1장 (u1 L815-822)
    s = do(engine, s, type="activate_monster", monster="ettin_1")
    put(s, "ettin_1", (5, 6)); put(s, G, (4, 6))
    s.heroes[G].damage = 13
    s2, ev = engine.apply(s, dict(type="attack", actor="ettin_1", target=G, dice=[{"damage": 3}, {"damage": 3}], defense=[S0], ko_draw=True))
    assert s2.heroes[G].knocked_out and len(s2.overlord_hand) == 4           # 쓰러지면 1장 더 (u1 L1565-1566)
    s3, _ = engine.apply(s, dict(type="attack", actor="ettin_1", target=G, dice=[{"damage": 3}, {"damage": 3}], defense=[S0], ko_draw=False))
    assert len(s3.overlord_hand) == 3                                        # 'may' — 건너뛸 수 있음


def test_no_hand_limit_and_reshuffle_when_deck_runs_out(engine):
    s, _ = game(engine)
    while s.overlord_deck:                                                   # 덱을 전부 손으로: 손 제한 없음 (u1 L1763)
        s.overlord_hand.append(s.overlord_deck.pop(0))
    assert len(s.overlord_hand) == 15
    s.overlord_discard, s.overlord_hand = s.overlord_hand[:6], s.overlord_hand[6:]     # 일부를 버린 더미로 (덱은 빔)
    for h in (G, J):
        s = do(engine, s, type="start_turn", hero=h)
        if h == J:
            assert "reshuffle" in err(engine, s, type="end_turn", hero=J)    # 덱이 비면 버린 더미를 섞어 새 덱 (u1 L1763-1765)
            break
        s = do(engine, s, type="end_turn", hero=h)
    order_ = reshuffle_order(s.overlord_discard, 5)
    assert sorted(order_) == sorted(s.overlord_discard)
    assert "버림 더미" in err(engine, s, type="end_turn", hero=J, reshuffle=order_[:-1])
    s3, ev = engine.apply(s, dict(type="end_turn", hero=J, reshuffle=order_))
    assert s3.overlord_hand[-1] == order_[0] and s3.overlord_discard == [] and s3.overlord_deck == order_[1:]


# ------------------------------------------------------------------ 오버로드 카드: 시점과 효과
def ov_turn_with(engine, *cards, ov_first=("dash#1",), **kw):
    s, _ = game(engine, ov_first=ov_first, **kw)
    s = overlord_turn(engine, s)
    for c in cards:
        give(s, c)
    return s


def test_dash_extra_move_action_and_same_name_limit(engine):
    s = ov_turn_with(engine, "dash#1", "dash#2")
    s = do(engine, s, type="activate_monster", monster="goblin_archer_1")
    assert "활성화 중인 몬스터" in err(engine, s, type="play_overlord_card", card="dash#1", target="goblin_archer_2")
    s = do(engine, s, type="play_overlord_card", card="dash#1", target="goblin_archer_1")
    assert s.bonus_actions["move"] == 1 and "dash#1" in s.overlord_discard
    assert "같은 이름" in err(engine, s, type="play_overlord_card", card="dash#2", target="goblin_archer_1")       # u1 L1706-1708
    x = 11
    for _ in range(3):                                                       # 일반 행동 2 + 질주의 추가 이동 1
        x -= 1
        s = do(engine, s, type="move", actor="goblin_archer_1", path=[[x, 4]], new_action=True)
    assert s.actions_left == 0 and s.bonus_actions["move"] == 0
    assert "남은 행동이 없습니다" in err(engine, s, type="move", actor="goblin_archer_1", path=[[x - 1, 4]], new_action=True)


def test_frenzy_extra_attack_action(engine):
    s = ov_turn_with(engine, "frenzy#1")
    put(s, G, (7, 6))
    s = do(engine, s, type="activate_monster", monster="goblin_archer_1")
    atk = dict(type="attack", actor="goblin_archer_1", target=G, dice=[{"damage": 1, "range": 9}, {"damage": 0}], defense=[S0] * len(s.heroes[G].defense), line_of_sight=True)
    s = do(engine, s, **atk)
    assert "한 번만" in err(engine, s, **atk)
    s = do(engine, s, type="play_overlord_card", card="frenzy#1", target="goblin_archer_1")      # 활성화 도중에도 가능 (ko L950-955 예시)
    s = do(engine, s, **atk)
    assert s.bonus_actions["attack"] == 0 and s.actions_left == 1 and "한 번만" in err(engine, s, **atk)


def test_start_of_turn_window_closes_after_first_activation(engine):
    s = ov_turn_with(engine, "word_of_pain#1", "dark_charm#1")
    s2 = do(engine, s, type="play_overlord_card", card="word_of_pain#1")
    assert s2.pain_word
    assert "활성화 중인 몬스터" in err(engine, s, type="play_overlord_card", card="dash#1", target="goblin_archer_1")
    s = do(engine, s, type="activate_monster", monster="goblin_archer_1")
    assert "첫 몬스터를 활성화하기 전에" in err(engine, s, type="play_overlord_card", card="word_of_pain#1")
    s = do(engine, s, type="end_activation", monster="goblin_archer_1")
    s = do(engine, s, type="activate_monster", monster="goblin_archer_2")
    assert "첫 몬스터를" in err(engine, s, type="play_overlord_card", card="dark_charm#1", target=G, test=[S0, S0])


def test_word_of_pain_adds_fatigue_per_damage_until_turn_end(engine):
    s = ov_turn_with(engine, "word_of_pain#1")
    s = do(engine, s, type="play_overlord_card", card="word_of_pain#1")
    put(s, "ettin_1", (5, 6)); put(s, G, (4, 6))
    s = do(engine, s, type="activate_monster", monster="ettin_1")
    s, ev = engine.apply(s, dict(type="attack", actor="ettin_1", target=G, dice=[{"damage": 2}, {"damage": 1}], defense=[S0]))
    assert s.heroes[G].damage == 3 and s.heroes[G].fatigue == 1              # [체력]을 받았으니 추가 [피로] 1
    for m in list(s.monsters):
        if m not in s.activated:
            s = do(engine, s, type="activate_monster", monster=m) if s.active is None else s
    s.pain_word = True
    s2 = do(engine, to_round_end(engine, s), type="start_turn", hero=G)
    assert not s2.pain_word


def to_round_end(engine, s):
    s = do(engine, s, type="end_activation", monster=s.active) if s.active else s
    for m in list(s.monsters):
        if m not in s.activated:
            s = do(engine, s, type="activate_monster", monster=m)
            s = do(engine, s, type="end_activation", monster=m)
    return do(engine, s, type="end_overlord_turn")


def test_dark_fortune_rerolls_one_overlord_die(engine):
    s, _ = game(engine, ov_first=("dark_fortune#1", "dark_fortune#2"))
    put(s, G, (4, 6)); put(s, "ettin_1", (5, 6))
    s = do(engine, s, type="start_turn", hero=G)
    atk = dict(type="attack", actor=G, target="ettin_1", weapon="chipped_greataxe", dice=[{"damage": 3}, {"damage": 0}], defense=[{"shield": 2}, {"shield": 1}])
    assert err(engine, s, **atk, overlord_cards=[{"card": "dark_fortune#1", "pool": "attack", "indices": [0], "results": [S0]}]).startswith("다시 굴릴 수 있는 것은")
    s2, ev = engine.apply(s, {**atk, "overlord_cards": [{"card": "dark_fortune#1", "pool": "defense", "indices": [0], "results": [S0]}]})
    d = next(e for e in ev if e["type"] == "attack_resolved")["data"]
    assert d["shields"] == 1 and d["net"] == 2 and d["cards"] == ["어두운 행운"] and "dark_fortune#1" in s2.overlord_discard
    assert "1개까지" in err(engine, s, **atk, overlord_cards=[{"card": "dark_fortune#1", "pool": "defense", "indices": [0, 1], "results": [S0, S0]}])
    assert "같은 이름" in err(engine, s, **atk, overlord_cards=[{"card": "dark_fortune#1", "pool": "defense", "indices": [0], "results": [S0]},
                                                                {"card": "dark_fortune#2", "pool": "defense", "indices": [1], "results": [S0]}])
    assert "손에 없는" in err(engine, s, **atk, overlord_cards=[{"card": "dash#1", "pool": "defense", "indices": [0], "results": [S0]}])


def test_dark_fortune_face_pick_must_keep_die_colour(engine):
    s, _ = game(engine, ov_first=("dark_fortune#1", "dark_fortune#2"))
    put(s, G, (4, 6)); put(s, "ettin_1", (5, 6))
    s = do(engine, s, type="start_turn", hero=G)
    pick = lambda d, f: {"die": d, "face": f}
    atk = dict(type="attack", actor=G, target="ettin_1", weapon="chipped_greataxe", dice=[pick("blue", 2), pick("red", 6)], defense=[pick("gray", 5), pick("gray", 6)])
    bad = [{"card": "dark_fortune#1", "pool": "defense", "indices": [0], "results": [pick("black", 2)]}]
    assert "같은 색" in err(engine, s, **atk, overlord_cards=bad)
    ok = [{"card": "dark_fortune#1", "pool": "defense", "indices": [0], "results": [pick("gray", 1)]}]
    s2, ev = engine.apply(s, {**atk, "overlord_cards": ok})
    assert next(e for e in ev if e["type"] == "attack_resolved")["data"]["shields"] == 3


def goblin_attack(engine, s, **extra):
    s = do(engine, s, type="activate_monster", monster="goblin_archer_1")
    return engine.apply(s, dict(type="attack", actor="goblin_archer_1", target=G, line_of_sight=True,
                                defense=[S0] * len(s.heroes[G].defense), **extra))


def test_dark_power_adds_a_surge_and_deadly_strike_grants_surge_damage(engine):
    s = ov_turn_with(engine, "dark_power#1", "deadly_strike#1")
    put(s, G, (7, 6))
    base = dict(dice=[{"damage": 1, "range": 9}, {"damage": 0}])
    assert "서지" in err(engine, do(engine, s, type="activate_monster", monster="goblin_archer_1"), type="attack", actor="goblin_archer_1", target=G, line_of_sight=True,
                       defense=[S0] * len(s.heroes[G].defense), **base, surges=["goblin_archer.minion#3"])
    s1, ev = goblin_attack(engine, s, **base, surges=["goblin_archer.minion#3"], overlord_cards=[{"card": "dark_power#1"}])
    d = next(e for e in ev if e["type"] == "attack_resolved")["data"]
    assert d["surges_spent"] == ["goblin_archer.minion#3"] and d["cards"] == ["어두운 힘"]
    s2, ev = goblin_attack(engine, s, dice=[{"damage": 1, "range": 9}, {"surge": 1}], surges=["card:deadly_strike#1"], overlord_cards=[{"card": "deadly_strike#1"}])
    assert next(e for e in ev if e["type"] == "attack_resolved")["data"]["net"] == 1 + 3 and s2.heroes[G].damage == 4


def test_cards_only_in_their_window(engine):
    s = ov_turn_with(engine, "dark_power#1", "snare_trap#1")
    s = do(engine, s, type="activate_monster", monster="ettin_1")
    assert "이 시점에 플레이할 수 없습니다" in err(engine, s, type="play_overlord_card", card="snare_trap#1", target="ettin_1")
    put(s, "ettin_1", (5, 6)); put(s, G, (4, 6))
    assert "이 시점에" in err(engine, s, type="attack", actor="ettin_1", target=G, dice=[S0, S0], defense=[S0], overlord_cards=[{"card": "snare_trap#1"}])


def hero_move_setup(engine, *cards):
    s, _ = game(engine)
    for c in cards:
        give(s, c)
    return do(engine, s, type="start_turn", hero=G)


def test_snare_trap_awareness_test_fail_ends_move_action(engine):
    s = hero_move_setup(engine, "snare_trap#1")
    sp = s.heroes[G].speed
    fail, ok = [{"shield": 3}, {"shield": 0}], [{"shield": 0}, {"shield": 1}]      # 감지력 1: 방패 3 > 1 실패, 1 <= 1 통과
    mv = dict(type="move", actor=G, path=[[1, 5], [2, 5]])
    s1, ev = engine.apply(s, {**mv, "traps": [{"card": "snare_trap#1", "cell": [2, 5], "test": fail}]})
    t = next(e for e in ev if e["type"] == "attribute_test")["data"]
    assert (t["attribute"], t["shields"], t["value"], t["passed"]) == ("awareness", 3, 1, False)
    assert s1.movement_points == 0 and s1.actions_left == 1 and s1.heroes[G].position == (2, 5)
    s1 = do(engine, s1, type="gain_movement", actor=G, fatigue=1)                           # [피로]로 계속 이동 가능
    s1 = do(engine, s1, type="move", actor=G, path=[[3, 5]], new_action=False)
    assert s1.heroes[G].position == (3, 5)
    s2 = do(engine, s, **mv, traps=[{"card": "snare_trap#1", "cell": [2, 5], "test": ok}])
    assert s2.movement_points == sp - 2
    assert "그 칸에서 이동 행동을 끝내야" in err(engine, s, **{**mv, "path": [[1, 5], [2, 5], [3, 5]]}, traps=[{"card": "snare_trap#1", "cell": [1, 5], "test": fail}])
    assert "이동 경로에 없습니다" in err(engine, s, **mv, traps=[{"card": "snare_trap#1", "cell": [1, 6], "test": fail}])


def test_pit_trap_damage_and_movement_loss_or_stun(engine):
    s = hero_move_setup(engine, "pit_trap#1")
    sp = s.heroes[G].speed
    fail = [{"shield": 3}, {"shield": 0}]
    path = [[1, 5], [2, 5]]
    s1 = do(engine, s, type="move", actor=G, path=path, traps=[{"card": "pit_trap#1", "cell": [2, 5], "test": fail}])
    assert s1.heroes[G].damage == 1 and s1.movement_points == sp - 2 - 1 and "stunned" not in s1.heroes[G].conditions
    full = [[1, 5], [2, 5], [3, 5]][:sp]
    s2 = do(engine, s, type="move", actor=G, path=full, traps=[{"card": "pit_trap#1", "cell": full[-1], "test": fail}])
    assert s2.movement_points == 0 and s2.heroes[G].damage == 1 and "stunned" in s2.heroes[G].conditions     # 잃을 점수가 없으면 스턴(기절)
    s3 = do(engine, s, type="move", actor=G, path=full, traps=[{"card": "pit_trap#1", "cell": full[-1], "test": [S0, S0]}])
    assert s3.heroes[G].damage == 0 and not s3.heroes[G].conditions


def test_poison_arrow_on_search_pass_and_fail(engine):
    s, _ = game(engine, ov_first=("dash#1", "dash#2"), se_first=("potion_life#1",))
    give(s, "poison_arrow#1")
    put(s, G, (2, 3))
    s = do(engine, s, type="start_turn", hero=G)
    base = dict(type="search", hero=G, pos=[2, 2])
    fail = {"card": "poison_arrow#1", "attribute": "might", "test": [{"shield": 3}, {"shield": 4}]}      # 힘 5, 방패 7 > 5
    assert "능력치를 골라" in err(engine, s, **base, trap={"card": "poison_arrow#1", "test": [S0, S0]})
    s1 = do(engine, s, **base, trap=fail)
    h = s1.heroes[G]
    assert (h.damage, h.fatigue, "poisoned" in h.conditions) == (1, 1, True) and h.search_cards[0]["id"] == "potion_life#1"
    n = len(s.overlord_hand)
    s2 = do(engine, s, **base, trap={"card": "poison_arrow#1", "attribute": "awareness", "test": [S0, {"shield": 1}]})
    assert s2.heroes[G].damage == 0 and len(s2.overlord_hand) == n - 1 + 1       # 카드를 내고 1장 뽑음


def test_dark_charm_pass_draws_fail_marks_hero_controlled_todo(engine):
    s = ov_turn_with(engine, "dark_charm#1")
    n = len(s.overlord_hand)
    assert "영웅 하나" in err(engine, s, type="play_overlord_card", card="dark_charm#1", test=[S0, S0])
    sp, ev = engine.apply(s, dict(type="play_overlord_card", card="dark_charm#1", target=G, test=[{"shield": 1}, {"shield": 1}]))   # 정신력 3, 방패 2 → 통과
    assert len(sp.overlord_hand) == n - 1 + 1 and sp.charmed_hero is None
    sf, ev = engine.apply(s, dict(type="play_overlord_card", card="dark_charm#1", target=G, test=[{"shield": 3}, {"shield": 4}]))
    assert sf.charmed_hero == G and any(e["type"] == "hero_charmed" and e["data"]["hero"] == G for e in ev)


# ------------------------------------------------------------------ 능력치 시험 (u1 L1652-1675)
def test_attribute_test_gray_black_shields_not_more_than_attribute(engine):
    s, _ = build(engine, PAIRS)
    pick = lambda d, f: {"die": d, "face": f}
    def t(attr, raw):
        s2, ev = engine.apply(s, dict(type="attribute_test", actor=G, attribute=attr, dice=raw))
        return next(e for e in ev if e["type"] == "attribute_test")["data"]
    d = t("might", [pick("gray", 6), pick("black", 3)])                        # 방패 3 + 2 = 5, 힘 5 → 통과 (같으면 통과)
    assert (d["shields"], d["value"], d["passed"]) == (5, 5, True)
    d = t("might", [pick("gray", 6), pick("black", 5)])                        # 3 + 3 = 6 > 5
    assert (d["shields"], d["passed"]) == (6, False)
    assert t("awareness", [pick("gray", 1), pick("black", 1)])["passed"] is True      # 0 <= 1
    assert "주사위 구성" in err(engine, s, type="attribute_test", actor=G, attribute="might", dice=[pick("gray", 1), pick("gray", 2)])
    assert "알 수 없는 능력치" in err(engine, s, type="attribute_test", actor=G, attribute="luck", dice=[S0, S0])
    d = t("willpower", [S0, S0])
    assert d["passed"]
    s2, ev = engine.apply(s, dict(type="attribute_test", actor="goblin_archer_1", attribute="might", dice=[S0, S0]))
    assert next(e for e in ev if e["type"] == "attribute_test")["data"]["passed"] is False      # 부하 몬스터는 자동 실패 (u1 L1671-1675)


def test_condition_tests_accept_dice_results(engine):
    s, _ = build(engine, PAIRS)
    s.heroes[G].conditions.append("poisoned")                                 # 중독: 힘 시험
    s, ev = engine.apply(s, dict(type="start_turn", hero=G, tests={"poisoned": [{"shield": 3}, {"shield": 4}]}))
    assert any(e["type"] == "condition_test" and not e["data"]["passed"] for e in ev) and s.heroes[G].damage + s.heroes[G].fatigue > 0


# ------------------------------------------------------------------ 수색 (u1 L735-736, L1003-1012)
def test_search_draws_top_card_discards_token_and_requires_adjacency(engine):
    s, _ = game(engine, se_first=("potion_power#1", "ward_charm#1"))
    s = do(engine, s, type="start_turn", hero=G)
    assert "인접" in err(engine, s, type="search", hero=G, pos=[2, 2])
    put(s, G, (2, 3))
    s2, ev = engine.apply(s, dict(type="search", hero=G, pos=[2, 2]))
    assert s2.search_tokens == [] and s2.search_deck[0] == "ward_charm#1" and len(s2.search_deck) == 11
    assert s2.heroes[G].search_cards == [{"id": "potion_power#1", "card": "potion_power", "flipped": False}] and s2.actions_left == 1
    put(s, G, (2, 2))                                                         # 토큰이 있는 칸에서도 가능
    do(engine, s, type="search", hero=G, pos=[2, 2])


def test_unique_token_draws_no_card_and_empty_deck_is_ambiguous_error(engine):
    s, _ = game(engine, search_tokens=[{"pos": (2, 2), "unique": True}])
    put(s, G, (2, 3))
    s = do(engine, s, type="start_turn", hero=G)
    s2 = do(engine, s, type="search", hero=G, pos=[2, 2])
    assert len(s2.search_deck) == 12 and s2.heroes[G].search_cards == []
    s, _ = game(engine)
    s.search_deck.clear()
    put(s, G, (2, 3))
    s = do(engine, s, type="start_turn", hero=G)
    assert "애매" in err(engine, s, type="search", hero=G, pos=[2, 2])


def test_nothing_and_treasure_chest_are_discarded_on_draw(engine):
    for card in ("nothing#1", "treasure_chest#1"):
        s, _ = game(engine, se_first=(card,))
        put(s, G, (2, 3))
        s = do(engine, s, type="start_turn", hero=G)
        s2, ev = engine.apply(s, dict(type="search", hero=G, pos=[2, 2]))
        assert s2.heroes[G].search_cards == [] and s2.search_discard == [card]
        assert any(e["type"] == "shop_card_unsupported" for e in ev) == (card == "treasure_chest#1")


def hero_with(engine, *cards, **kw):
    s, _ = game(engine, **kw)
    for c in cards:
        give_search(s, G, c)
    put(s, G, (4, 6)); put(s, J, (4, 7))
    return do(engine, s, type="start_turn", hero=G)


def test_life_potion_is_an_action_and_flips(engine):
    s = hero_with(engine, "potion_life#1", "potion_life#2")
    s.heroes[G].damage = 5; s.heroes[J].damage = 4
    s2 = do(engine, s, type="use_search_card", hero=G, card="potion_life#1", target=J)       # 인접 영웅
    assert s2.heroes[J].damage == 0 and s2.actions_left == 1 and s2.heroes[G].search_cards[0]["flipped"]
    assert "뒤집힌" in err(engine, s2, type="use_search_card", hero=G, card="potion_life#1")
    s3 = do(engine, s2, type="use_search_card", hero=G, card="potion_life#2")
    assert s3.heroes[G].damage == 0 and s3.actions_left == 0
    put(s, J, (9, 7))
    assert "인접" in err(engine, s, type="use_search_card", hero=G, card="potion_life#1", target=J)


def test_vigor_potion_costs_no_action_and_doll_removes_condition(engine):
    s = hero_with(engine, "potion_vigor#1", "curse_doll#1")
    s.heroes[G].fatigue = 3; s.heroes[G].conditions = ["poisoned", "diseased"]
    s2 = do(engine, s, type="use_search_card", hero=G, card="potion_vigor#1")
    assert s2.heroes[G].fatigue == 0 and s2.actions_left == 2
    assert "상태 카드가 없습니다" in err(engine, s, type="use_search_card", hero=G, card="curse_doll#1", condition="stunned")
    s3 = do(engine, s, type="use_search_card", hero=G, card="curse_doll#1", condition="poisoned")
    assert s3.heroes[G].conditions == ["diseased"] and s3.actions_left == 1


def test_power_potion_rerolls_some_attack_dice_after_attack(engine):
    s = hero_with(engine, "potion_power#1")
    put(s, "ettin_1", (5, 6))
    atk = dict(type="attack", actor=G, target="ettin_1", weapon="chipped_greataxe", dice=[{"damage": 1}, {"damage": 0}], defense=[S0, S0])
    s2, ev = engine.apply(s, {**atk, "search_cards": [{"card": "potion_power#1", "indices": [0, 1], "results": [{"damage": 3}, {"damage": 2}]}]})
    assert next(e for e in ev if e["type"] == "attack_resolved")["data"]["net"] == 5 and s2.heroes[G].search_cards[0]["flipped"]
    assert "같은 개수" in err(engine, s, **atk, search_cards=[{"card": "potion_power#1", "indices": [0], "results": []}])


def test_ward_charm_adds_two_defense_when_defending(engine):
    s, _ = game(engine, ov_first=("dash#1", "dash#2"))
    give_search(s, G, "ward_charm#1")
    s = overlord_turn(engine, s)
    put(s, "ettin_1", (5, 6)); put(s, G, (4, 6))
    s = do(engine, s, type="activate_monster", monster="ettin_1")
    atk = dict(type="attack", actor="ettin_1", target=G, dice=[{"damage": 3}, {"damage": 1}], defense=[S0])
    s1, ev = engine.apply(s, {**atk, "search_cards": [{"card": "ward_charm#1"}]})
    d = next(e for e in ev if e["type"] == "attack_resolved")["data"]
    assert (d["shields"], d["net"]) == (2, 2) and s1.heroes[G].search_cards[0]["flipped"]
    put(s, J, (5, 7))
    assert "수색 카드가 아닙니다" in err(engine, s, **{**atk, "target": J}, search_cards=[{"card": "ward_charm#1"}])


def test_molotov_ranged_attack_with_blast_surge(engine):
    s = hero_with(engine, "molotov#1")
    put(s, "goblin_archer_1", (4, 3)); put(s, "goblin_archer_2", (5, 3)); put(s, "ettin_1", (10, 0))
    nd = len(s.monsters["goblin_archer_2"].defense)
    atk = dict(type="attack", actor=G, target="goblin_archer_1", item_card="molotov#1", dice=[{"damage": 2, "range": 6}, {"surge": 1}],
               defense=[S0] * len(s.monsters["goblin_archer_1"].defense), line_of_sight=True)
    s2, ev = engine.apply(s, {**atk, "surges": ["molotov#1#surge"], "blast_defense": {"goblin_archer_2": [S0] * nd}})
    assert [e["data"]["victim"] for e in ev if e["type"] == "blast_hit"] == ["goblin_archer_2"]     # 폭파 = 폭발(Blast)
    assert ("goblin_archer_2" not in s2.monsters or s2.monsters["goblin_archer_2"].damage == 2) and s2.heroes[G].search_cards[0]["flipped"]
    s3, ev = engine.apply(s, atk)                                              # 서지를 안 쓰면 폭발 없음
    assert not [e for e in ev if e["type"] == "blast_hit"]
    s.heroes[G].search_cards[0]["flipped"] = True
    assert "뒤집힌" in err(engine, s, **atk)
    assert "함께 고를 수 없습니다" in err(engine, hero_with(engine, "molotov#1"), **{**atk, "weapon": "chipped_greataxe"})


def test_replay_reproduces_card_state(engine):
    s, ev = game(engine, se_first=("potion_life#1",), ov_first=("dash#1", "word_of_pain#1"), search_tokens=[{"pos": (1, 6)}])
    allev = list(ev)
    steps = [dict(type="start_turn", hero=G), dict(type="search", hero=G, pos=[1, 6]), dict(type="end_turn", hero=G),
             dict(type="start_turn", hero=J), dict(type="end_turn", hero=J),
             dict(type="play_overlord_card", card="word_of_pain#1"), dict(type="activate_monster", monster="goblin_archer_1"),
             dict(type="play_overlord_card", card="dash#1", target="goblin_archer_1")]
    for a in steps:
        s, e = engine.apply(s, a)
        allev += e
    assert s.pain_word and s.bonus_actions["move"] == 1 and s.heroes[G].search_cards
    a, b = replay(json.loads(json.dumps(allev))).to_dict(), s.to_dict()
    for k in a["heroes"]:
        for f in a["heroes"][k]:
            assert a["heroes"][k][f] == b["heroes"][k][f], (k, f, a["heroes"][k][f], b["heroes"][k][f])
    assert a == b
