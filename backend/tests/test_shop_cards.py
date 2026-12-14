"""1막 상점 카드 20장(18종) 데이터와 보물 상자 → 상점 덱 연결.
규칙 근거: u1.txt L1208-1212, L1220-1249 (장비 칸 제한) / ko_rules L636-658; 보물 상자 카드 글 (search_cards.json)"""
import json

import pytest

from app.decks import search_deck, shop_deck
from app.engine import RuleError, replay, validate_block, validate_tree
from conftest import build, do, put

G, J = "grisban_the_thirsty", "jain_fairwood"
PAIRS = [(G, "berserker"), (J, "wildlander")]


def with_first(ids, first):
    return list(first) + [i for i in ids if i not in first]


def chest_game(engine, shop_first=("sunbeam#1",), shop=True):
    st = engine.static
    kw = {"shop_deck": with_first(shop_deck(st, 1), shop_first)} if shop else {}
    s, ev = build(engine, PAIRS, search_deck=with_first(search_deck(st, 1), ("treasure_chest#1",)), search_tokens=[{"pos": (1, 6)}], **kw)
    return s, ev


def test_shop_data_counts_slots_and_corrections(static):
    c = static.shop_cards
    assert len(c) == 18 and sum(x["count"] for x in c.values()) == 20
    assert validate_tree(c) == []
    assert {x["slot"] for x in c.values()} == {"one_hand", "two_hands", "armor", "trinket"}
    assert {x["slot_ko"] for x in c.values()} == {"한 손", "양손", "갑옷", "장신구"}
    assert c["heavy_cloak"]["slot"] == "armor" and c["heavy_cloak"]["defense"] == []
    assert c["leather_armor"]["count"] == 2 and c["leather_armor"]["price"] == 75 and c["leather_armor"]["defense"] == ["brown"]
    assert c["chain_mail"]["defense"] == ["gray"] and c["chain_mail"]["price"] == 150
    ring = c["ring_of_might"]
    assert ring["slot"] == "trinket" and "체력" in ring["text_ko"] and "Stamina" in ring["text_ko_note"]
    assert ring["abilities"][0]["effects"]["apply"][0]["params"] == {"stat": "stamina", "amount": 1}
    assert c["leather_armor"]["abilities"][0]["effects"]["apply"][0]["params"] == {"stat": "max_health", "amount": 1}
    mail = [e["params"] for a in c["chain_mail"]["abilities"] for e in a["effects"]["apply"]]
    assert {"type": "rune"} in mail and {"value": 4} in mail


def test_weapon_dice_and_surge_effects(static):
    c = static.shop_cards
    assert (c["iron_battleaxe"]["attack_type"], c["iron_battleaxe"]["hands"], c["iron_battleaxe"]["attack"]) == ("melee", "two_handed", ["blue", "red"])
    assert (c["crossbow"]["attack_type"], c["crossbow"]["slot"], c["crossbow"]["traits"]) == ("ranged", "one_hand", ["exotic"])
    surges = [a["effects"] for a in c["sling"]["abilities"]]
    assert all(b["trigger"] == "on_surge" and b["cost"] == {"surge": 1} for b in surges)
    assert surges[1]["apply"][0]["params"] == {"condition": "stunned", "target": "defender"}      # 스턴 = 기절
    assert "스턴" in c["sling"]["text_ko"] and "terms" in c["sling"]
    assert c["iron_shield"]["abilities"][0]["effects"]["apply"][0]["type"] == "one_of"
    assert c["lucky_charm_shop"]["abilities"][0]["effects"] is None and c["lucky_charm_shop"]["abilities"][0]["effects_note"]
    assert c["magic_staff"]["attack"] == ["blue", "red"] and c["elm_longbow"]["attack"] == ["blue", "yellow"]
    assert {x["id"] for x in c.values()}.isdisjoint({i["id"] for cl in static.classes.values() for i in cl["starting_equipment"] if "id" in i})


def test_new_effect_types_validate():
    ok = {"trigger": "on_defend", "cost": {"exhaust": True}, "condition": None,
          "apply": [{"type": "one_of", "params": {"options": [[{"type": "defense_bonus", "params": {"amount": 1}}], [{"type": "reroll", "params": {"count": 1}}]]}}]}
    assert validate_block(ok) == []
    bad = json.loads(json.dumps(ok)); bad["apply"][0]["params"]["options"] = [[{"type": "defense_bonus", "params": {}}]]
    assert validate_block(bad)
    assert validate_block({"trigger": "passive", "cost": None, "condition": None, "apply": [{"type": "stat_bonus", "params": {"stat": "stamina"}}]})
    assert validate_block({"trigger": "after_attack_roll", "cost": {"exhaust": True}, "condition": None, "apply": [{"type": "add_surge", "params": {"amount": 1}}]}) == []


def test_shop_deck_ids_and_seed(static):
    ids = static.shop_deck_ids()
    assert len(ids) == 20 and len(set(ids)) == 20 and "leather_armor#2" in ids and "sling#2" not in ids
    assert shop_deck(static, 5) == shop_deck(static, 5) != shop_deck(static, 6) and sorted(shop_deck(static, 5)) == sorted(ids)


def test_shop_deck_input_validation(engine):
    with pytest.raises(RuleError, match="중복 없이"):
        build(engine, PAIRS, shop_deck=["sling#1", "sling#1"])
    with pytest.raises(RuleError, match="중복 없이"):
        build(engine, PAIRS, shop_deck=["sling#2"])
    s, ev = build(engine, PAIRS, shop_deck=["sling#1", "leather_armor#2"])      # 이미 산 카드가 빠진 부분 덱도 가능
    assert s.shop_on and s.shop_deck == ["sling#1", "leather_armor#2"]
    s, _ = build(engine, PAIRS)
    assert not s.shop_on


def test_treasure_chest_draws_top_shop_card_into_hero(engine):
    s, _ = chest_game(engine, shop_first=("sunbeam#1", "sling#1"))
    n = len(s.shop_deck)
    s = do(engine, s, type="start_turn", hero=G)
    s2, ev = engine.apply(s, dict(type="search", hero=G, pos=[1, 6]))
    assert s2.heroes[G].shop_cards == [{"id": "sunbeam#1", "card": "sunbeam"}] and s2.shop_deck[0] == "sling#1" and len(s2.shop_deck) == n - 1
    assert s2.heroes[G].search_cards == [] and s2.search_discard == ["treasure_chest#1"]       # 상자는 즉시 버림
    assert [e["data"]["card"] for e in ev if e["type"] == "shop_card_drawn"] == ["sunbeam#1"]
    assert not [e for e in ev if e["type"] == "shop_card_unsupported"]
    other, _ = chest_game(engine, shop_first=("heavy_cloak#1",))                              # 덱 순서(입력)가 뽑히는 카드를 정한다
    other = do(engine, other, type="start_turn", hero=G)
    other = do(engine, other, type="search", hero=G, pos=[1, 6])
    assert other.heroes[G].shop_cards[0]["card"] == "heavy_cloak"


def test_treasure_chest_without_shop_deck_or_with_empty_deck(engine):
    s, _ = chest_game(engine, shop=False)
    s = do(engine, s, type="start_turn", hero=G)
    s2, ev = engine.apply(s, dict(type="search", hero=G, pos=[1, 6]))
    assert s2.heroes[G].shop_cards == [] and any(e["type"] == "shop_card_unsupported" for e in ev)
    s, _ = chest_game(engine)
    s.shop_deck.clear()
    s = do(engine, s, type="start_turn", hero=G)
    s2, ev = engine.apply(s, dict(type="search", hero=G, pos=[1, 6]))
    assert s2.heroes[G].shop_cards == [] and any(e["type"] == "shop_deck_empty" for e in ev)


def test_replay_reproduces_shop_draw(engine):
    s, ev = chest_game(engine)
    allev = list(ev)
    for a in (dict(type="start_turn", hero=G), dict(type="search", hero=G, pos=[1, 6])):
        s, e = engine.apply(s, a)
        allev += e
    r = replay(json.loads(json.dumps(allev)))
    assert r.to_dict() == s.to_dict() and r.heroes[G].shop_cards[0]["card"] == "sunbeam"
