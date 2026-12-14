"""effects 레이어: 스키마 검증 · 레지스트리 · 해석기 · 데이터만 바꿔서 동작이 바뀌는지."""
import pytest

from app.engine import EFFECT_TYPES, RectGrid, effect_type, validate_block, validate_tree
from app.engine.effects import AttackCtx, check_condition, resolve_block
from conftest import build, do, put

G, J = "grisban_the_thirsty", "jain_fairwood"


def block(*apply, trigger="on_surge", cost=None, condition=None):
    return {"trigger": trigger, "cost": cost, "condition": condition,
            "apply": [{"type": t, "params": p} for t, p in apply]}


# ------------------------------------------------------------------ 데이터 검증
def test_all_static_effects_are_valid(static):
    for name, data in (("classes", static.classes), ("shared", static.shared_equipment), ("monsters", static.monsters),
                       ("lieutenants", static.lieutenants)):
        assert validate_tree(data) == [], name


def test_registry_has_required_types():
    need = {"damage", "range", "pierce", "apply_condition", "heal", "suffer_fatigue", "recover_fatigue",
            "defense_bonus", "reach", "attack", "custom"}
    assert need <= set(EFFECT_TYPES)


def test_validate_block_reports_problems():
    assert validate_block(block(("damage", {"amount": 1}), cost={"surge": 1})) == []
    bad = validate_block({"trigger": "x", "cost": {"gold": 1}, "condition": {"foo": 1},
                          "apply": [{"type": "nope", "params": {}}, {"type": "damage", "params": {}},
                                    {"type": "damage", "params": {"amount": 1, "zzz": 1}},
                                    {"type": "custom", "params": {"todo": "t"}}]})
    text = "\n".join(bad)
    for needle in ("트리거", "cost", "조건 키", "등록되지 않은", "필수 params", "알 수 없는 params", "text_ko"):
        assert needle in text, needle
    assert validate_tree({"a": {"effects": None}}) != []                         # null 이면 effects_note 필요
    assert validate_tree({"a": {"effects": None, "effects_note": "이유"}}) == []


def test_null_effects_have_notes(static):
    for k in static.classes.values():
        for s in k["starting_skills"]:
            assert s["effects"] is None or s["effects"]["trigger"]
            if s["effects"] is None:
                assert s["effects_note"]


# ------------------------------------------------------------------ 해석기
def test_resolver_each_builtin_type():
    c = AttackCtx()
    resolve_block(block(("damage", {"amount": 2}), ("range", {"amount": 3}), ("pierce", {"amount": 1}),
                        ("apply_condition", {"condition": "stunned"}), ("heal", {"amount": 1}),
                        ("suffer_fatigue", {"amount": 2}), ("recover_fatigue", {"amount": 1}),
                        ("defense_bonus", {"amount": 1}), ("reach", {}),
                        ("attack", {"weapon_attack_type": "melee", "bonus_damage": 1}),
                        ("custom", {"todo": "나중에", "text_ko": "원문"})), c)
    assert (c.damage, c.range, c.pierce, c.conditions, c.heal_self) == (3, 3, 1, ["stunned"], 1)
    assert (c.suffer_fatigue_self, c.recover_fatigue_self, c.defense_bonus, c.reach) == (2, 1, 1, True)
    assert c.attack_type_required == "melee" and c.manual == ["원문"]


def test_check_condition_grammar():
    f = {"target_adjacent": True, "weapon_type": "rune", "weapon_traits": ["magic"], "weapon_attack_type": "ranged"}
    assert check_condition(None, f)
    assert check_condition({"target_adjacent": True}, f) and not check_condition({"target_adjacent": False}, f)
    assert check_condition({"any": [{"weapon_type": "staff"}, {"weapon_trait": "magic"}]}, f)
    assert not check_condition({"all": [{"weapon_type": "staff"}, {"weapon_trait": "magic"}]}, f)
    assert not check_condition({"weapon_attack_type": "melee"}, f)


def test_registry_is_extensible():
    @effect_type("test_double_damage", (), doc="테스트용")
    def _(ctx, p):
        ctx.damage *= 2
    try:
        assert validate_block(block(("test_double_damage", {}))) == []
        c = AttackCtx(damage=2)
        resolve_block(block(("test_double_damage", {})), c)
        assert c.damage == 4
    finally:
        del EFFECT_TYPES["test_double_damage"]
    assert validate_block(block(("test_double_damage", {}))) != []


# ------------------------------------------------------------------ 데이터만 바꿔 동작 변경
def test_adding_data_changes_attack_behaviour(engine, monkeypatch):
    s, _ = build(engine, [(G, "berserker"), (J, "wildlander")])
    put(s, G, (3, 6)); put(s, "ettin_1", (4, 6))
    s = do(engine, s, type="start_turn", hero=G)
    ab = engine.static.classes["berserker"]["starting_equipment"][0]["abilities"][0]
    new = block(("damage", {"amount": 3}), ("suffer_fatigue", {"amount": 1}), cost={"surge": 1})
    assert validate_block(new) == []
    monkeypatch.setitem(ab, "effects", new)                                              # 코드 수정 없이 데이터만 교체
    s2, ev = engine.apply(s, dict(type="attack", actor=G, target="ettin_1", weapon="chipped_greataxe",
                                  dice=[{"damage": 1}, {"surge": 1}], defense=[0, 0], surges=["chipped_greataxe#0"]))
    assert s2.monsters["ettin_1"].damage == 4 and s2.heroes[G].fatigue == 1


def test_unstructured_ability_is_not_selectable(engine, monkeypatch):
    s, _ = build(engine, [(G, "berserker"), (J, "wildlander")])
    put(s, G, (3, 6)); put(s, "ettin_1", (4, 6))
    s = do(engine, s, type="start_turn", hero=G)
    ab = engine.static.classes["berserker"]["starting_equipment"][0]["abilities"][0]
    monkeypatch.setitem(ab, "effects", None)
    ids = [o["id"] for o in engine.surge_options(s, G, "chipped_greataxe")]
    assert "chipped_greataxe#0" not in ids and "chipped_greataxe#1" in ids


def test_custom_effect_is_recorded_not_applied(engine):
    s, _ = build(engine, [("syndrael", "knight"), (J, "wildlander")])
    put(s, "syndrael", (3, 6)); put(s, "ettin_1", (4, 6))
    s = do(engine, s, type="start_turn", hero="syndrael")
    s2, ev = engine.apply(s, dict(type="attack", actor="syndrael", target="ettin_1", weapon="iron_longsword",
                                  dice=[{"damage": 1}, {"surge": 1}], defense=[0, 0], surges=["iron_longsword#0"]))
    d = next(e for e in ev if e["type"] == "attack_resolved")["data"]
    assert d["manual"] and "방어 주사위" in d["manual"][0] and d["net"] == 1               # 원문만 남기고 수동 처리


# ------------------------------------------------------------------ 시야선 (지도 교체 가능성 확인)
def test_rectgrid_line_of_sight_rules():
    g = RectGrid(8, 8, obstacles=[(3, 2)])
    assert not g.line_of_sight((0, 2), (6, 2), [])                         # 같은 줄: 장애물 (3,2) 이 가림
    assert g.line_of_sight((1, 1), (2, 2), [(1, 2)])                       # 인접은 항상 보임
    assert g.line_of_sight((0, 0), (5, 5), [(3, 2)])                       # 어딘가 모서리 선이 비켜감
    wall = RectGrid(8, 8, obstacles=[(3, y) for y in range(8)])
    assert not wall.line_of_sight((1, 3), (5, 3), [])                      # 벽을 가로지르면 막힘
    open_ = RectGrid(8, 8)
    assert open_.line_of_sight((0, 0), (7, 7), [])
    assert not open_.line_of_sight((0, 0), (2, 0), [(1, 0)])               # 한 줄 사이에 말
