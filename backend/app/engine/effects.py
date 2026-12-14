"""효과(effects) 스키마 · 레지스트리 · 해석기.

카드 한 장(또는 능력 한 줄)의 효과는 JSON 의 `effects` 필드로 적는다. 구조는 docs/effects-schema.md 참고.

    "effects": {
      "trigger": "on_surge",               # TRIGGERS 중 하나
      "cost": {"surge": 1},                # 선택: surge / fatigue / exhaust
      "condition": null,                   # 선택: CONDITION 문법
      "apply": [{"type": "damage", "params": {"amount": 1}}]
    }

새 효과 종류를 늘리려면 아래 @effect_type 으로 등록만 하면 된다 (JSON 검증기도 같은 레지스트리를 쓴다).
카드 글만으로 뜻이 분명하지 않은 효과는 type "custom" 으로 두고 원문을 params.text_ko 에 보존한다 (TODO).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

TRIGGERS = (
    "on_surge",            # 공격 굴림의 [서지]를 쓸 때 (cost.surge 개 사용)
    "on_attack",           # 공격할 때마다 자동 (condition 만족 시)
    "on_defend",           # 방어 굴림을 굴린 뒤 (cost.exhaust 로 카드를 눕힘)
    "on_defeat_monster",   # 이 영웅이 몬스터를 쓰러뜨렸을 때
    "passive",             # 항상 적용되는 표시(플래그)
    "action",              # [행동] 으로 사용 (cost.fatigue)
    "start_of_turn",       # 턴 시작
    "end_of_turn",         # 턴 끝
    # --- 오버로드 카드가 플레이되는 시점(창). u1.txt L1706 "Each card specifies when it may be played"
    "overlord_start_of_turn",        # 오버로드 턴 시작 (첫 몬스터 활성화 전)
    "overlord_activate_monster",     # 몬스터를 활성화할 때 (그 몬스터에게)
    "overlord_after_roll",           # 오버로드가 주사위를 굴린 뒤
    "overlord_after_attack_roll",    # 몬스터가 공격 주사위를 굴린 뒤
    "hero_enters_empty_space",       # 영웅이 이동 행동 중 빈 칸에 들어올 때
    "hero_opens_door_or_searches",   # 영웅이 문을 열거나 수색을 할 때
    # --- 수색 카드가 쓰이는 시점
    "own_turn",                      # 자기 턴 중 (행동 아님)
    "after_attack",                  # 공격을 실행하고 난 뒤
    "after_defense_roll",            # 방어 주사위를 굴린 뒤
    "on_draw",                       # 뽑았을 때
    # --- 상점 카드(장비)가 쓰이는 시점
    "after_attack_roll",             # 영웅이 공격 주사위를 굴린 뒤 (장비 사용)
    "after_attribute_test",          # 자질시험을 굴린 뒤 (행운의 부적)
)
COST_KEYS = ("surge", "fatigue", "exhaust", "flip")
CONDITION_LEAVES = {
    "target_adjacent": bool,     # 대상이 인접한 칸인가
    "weapon_type": str,          # 사용 무기 type (예: rune, staff)
    "weapon_trait": str,         # 사용 무기 traits 항목 (예: magic)
    "weapon_attack_type": str,   # melee / ranged
}


@dataclass
class AttackCtx:
    """한 번의 공격 해석 중 효과가 쌓아 가는 값."""
    damage: int = 0
    range: int = 0
    pierce: int = 0
    reach: bool = False
    blast: bool = False
    surge_bonus: int = 0          # 오버로드 카드 등이 결과에 더하는 [서지]
    defense_bonus: int = 0
    conditions: list[str] = field(default_factory=list)   # 대상에게 줄 상태
    heal_self: int = 0
    suffer_fatigue_self: int = 0
    recover_fatigue_self: int = 0
    attack_type_required: str | None = None
    manual: list[str] = field(default_factory=list)        # 자동 처리하지 못한 효과(원문)


@dataclass
class EffectType:
    name: str
    required: tuple[str, ...]
    optional: tuple[str, ...]
    apply: Callable[[AttackCtx, dict], None]
    doc: str = ""


REGISTRY: dict[str, EffectType] = {}


def effect_type(name: str, required: tuple[str, ...] = (), optional: tuple[str, ...] = (), doc: str = ""):
    """효과 종류 등록 데코레이터. 함수 시그니처: fn(ctx: AttackCtx, params: dict) -> None"""
    def deco(fn):
        REGISTRY[name] = EffectType(name, required, optional, fn, doc)
        return fn
    return deco


@effect_type("damage", ("amount",), doc="+N[체력] (공격 피해 증가)")
def _damage(ctx, p):
    ctx.damage += int(p["amount"])


@effect_type("range", ("amount",), doc="+N 사거리")
def _range(ctx, p):
    ctx.range += int(p["amount"])


@effect_type("pierce", ("amount",), doc="관통 N: 방어 결과 N개를 무시")
def _pierce(ctx, p):
    ctx.pierce += int(p["amount"])


@effect_type("apply_condition", ("condition",), ("target",), doc="대상에게 상태 부여 (피해가 1 이상일 때만 실제 부여)")
def _apply_condition(ctx, p):
    ctx.conditions.append(p["condition"])


@effect_type("heal", ("amount",), ("target",), doc="[체력] N 회복 (target 기본 self)")
def _heal(ctx, p):
    ctx.heal_self += int(p["amount"])


@effect_type("suffer_fatigue", ("amount",), ("target",), doc="[피로] N 받음 (기력 초과분은 피해로 바뀜)")
def _suffer_fatigue(ctx, p):
    ctx.suffer_fatigue_self += int(p["amount"])


@effect_type("recover_fatigue", ("amount",), ("target",), doc="[피로] N 회복")
def _recover_fatigue(ctx, p):
    ctx.recover_fatigue_self += int(p["amount"])


@effect_type("defense_bonus", ("amount",), doc="방어 결과에 N[방어] 더함")
def _defense_bonus(ctx, p):
    ctx.defense_bonus += int(p["amount"])


@effect_type("reach", (), doc="뻗기: 근접 공격이 2칸까지 닿음 (플래그)")
def _reach(ctx, p):
    ctx.reach = True


@effect_type("blast", (), doc="폭발(Blast): 대상 칸에 인접한 칸의 모든 말도 같은 공격 결과를 받음, 말마다 방어는 따로 굴림 (플래그)")
def _blast(ctx, p):
    ctx.blast = True


@effect_type("attack", ("weapon_attack_type",), ("bonus_damage",), doc="[행동]: 해당 종류 무기로 한 번 공격(+N[체력])")
def _attack(ctx, p):
    ctx.attack_type_required = p["weapon_attack_type"]
    ctx.damage += int(p.get("bonus_damage", 0))


# --- 카드 전용 효과 종류: 스키마 검증용 등록. 실제 처리는 engine 의 카드 해석기가 한다 (공격 ctx 와 무관해서 no-op).
def _card_only(name, required=(), optional=(), doc=""):
    @effect_type(name, required, optional, doc=doc)
    def _noop(ctx, p):
        return None
    return _noop


_card_only("extra_action", ("kind",), ("count",), "몬스터에게 추가 행동 (kind: move/attack). 활성화당 일반 행동 2회에 더해짐")
_card_only("reroll", ("count",), ("pool", "die", "limit"), "주사위 다시 굴림 (count: 정수 또는 'any'/'all'). 새 결과는 입력으로 받음")
_card_only("add_surge", ("amount",), (), "공격 결과에 [서지] N 더함")
_card_only("grant_surge", ("effects",), (), "이 공격이 [서지] 능력을 얻음 (effects: on_surge 블록)")
_card_only("attribute_test", ("attributes",), ("chosen_by", "on_pass", "on_fail"), "능력치 시험 (회색+검정 방어 주사위, 방패 수 <= 능력치면 통과)")
_card_only("draw_overlord_card", (), ("count",), "오버로드 카드 N장 뽑기")
_card_only("suffer_damage", ("amount",), ("target",), "[체력] N 피해 (target 기본 시험한 영웅)")
_card_only("lose_movement", ("amount",), ("if_none_condition",), "이동 점수 N 잃음. 잃을 점수가 없으면 if_none_condition 상태가 됨")
_card_only("end_move_action", (), (), "이 이동 행동을 끝냄 (남은 이동 점수를 잃음; [피로]로 더 이동하거나 두 번째 이동 행동은 가능)")
_card_only("fatigue_on_damage", ("amount",), ("duration",), "영웅이 [체력]을 받을 때마다 추가로 [피로] N")
_card_only("control_hero", ("duration",), ("actions", "forbid", "allow"), "영웅을 이번 턴 오버로드의 몬스터처럼 조종 — 엔진 미구현(TODO)")
_card_only("recover_all_health", (), ("target",), "[체력] 모두 회복")
_card_only("recover_all_fatigue", (), ("target",), "[피로] 모두 회복")
_card_only("remove_condition", (), ("count", "target"), "상태 카드 N장 제거")
_card_only("item_attack", ("attack_type", "dice"), ("surge_effects",), "이 아이템으로 공격 (주사위 색과 [서지] 능력)")
_card_only("discard", (), (), "이 카드를 버림")
_card_only("stat_bonus", ("stat", "amount"), (), "장착 중 영웅 수치 +N (stat: max_health=최대 [체력], stamina=최대 [피로]) — 엔진 미구현(장착 없음)")
_card_only("speed_cap", ("value",), (), "속도가 value 로 줄고 value 보다 커질 수 없음 (사슬갑옷) — 엔진 미구현")
_card_only("forbid_equip", ("type",), (), "이 카드를 장착하면 해당 type 장비를 장착할 수 없음 — 엔진 미구현")
_card_only("equip_limit", ("trait", "max"), (), "해당 종류 장비는 한 번에 max 개까지만 장착 (투구 1개) — 엔진 미구현")
_card_only("cancel_surge", ("amount",), (), "공격 결과의 [서지] N 개를 취소 (무거운 망토) — 엔진 미구현")
_card_only("one_of", ("options",), (), "options 중 하나를 고름 (각 option 은 효과 목록)")
_card_only("draw_shop_card", (), ("act", "supported"), "현재 막의 상점 카드 1장을 무작위(입력 덱 순서의 맨 위)로 뽑아 영웅이 보유")
_card_only("reroll_attribute_test", (), (), "자질시험 한 번을 다시 굴림 — 새 결과는 입력으로 받고 반드시 따름 (행운의 부적)")
_card_only("ignore_adjacent_los_block", (), (), "공격자에게 인접한 말은 이 무기의 공격 시야를 막지 않음 (느릅나무 대궁)")
_card_only("move_target", ("spaces",), (), "공격 대상을 N 칸 옮김 — 옮길 칸은 입력(push_to), 공격자가 고름 (석궁 [서지])")
_card_only("damage_near_target", ("amount", "within"), ("who",), "대상의 within 칸 이내에 있는 다른 몬스터 하나에게 [체력] amount 피해 — 대상은 입력(splash_target) (마법 지팡이 [서지])")


@effect_type("custom", ("todo",), ("text_ko",), doc="아직 구조화하지 않은 효과 — 원문 보존, 자동 처리 안 함(TODO)")
def _custom(ctx, p):
    ctx.manual.append(p.get("text_ko") or p["todo"])


# ---------------------------------------------------------------- 검증


def validate_condition(cond: Any, path: str = "condition") -> list[str]:
    if cond is None:
        return []
    errs: list[str] = []
    if not isinstance(cond, dict) or not cond:
        return [f"{path}: 비어 있지 않은 객체여야 함"]
    for k, v in cond.items():
        if k in ("any", "all"):
            if not isinstance(v, list) or not v:
                errs.append(f"{path}.{k}: 비어 있지 않은 목록이어야 함")
            else:
                for i, sub in enumerate(v):
                    errs += validate_condition(sub, f"{path}.{k}[{i}]")
        elif k in CONDITION_LEAVES:
            if not isinstance(v, CONDITION_LEAVES[k]):
                errs.append(f"{path}.{k}: 형식 오류")
        else:
            errs.append(f"{path}: 알 수 없는 조건 키 '{k}'")
    return errs


def validate_block(block: Any, path: str = "effects") -> list[str]:
    """effects 블록 하나를 검사해 오류 문자열 목록을 돌려준다."""
    if not isinstance(block, dict):
        return [f"{path}: 객체여야 함"]
    errs: list[str] = []
    for k in block:
        if k not in ("trigger", "cost", "condition", "apply"):
            errs.append(f"{path}: 알 수 없는 키 '{k}'")
    if block.get("trigger") not in TRIGGERS:
        errs.append(f"{path}.trigger: 알 수 없는 트리거 {block.get('trigger')!r}")
    cost = block.get("cost")
    if cost is not None:
        if not isinstance(cost, dict):
            errs.append(f"{path}.cost: 객체여야 함")
        else:
            for k, v in cost.items():
                if k not in COST_KEYS:
                    errs.append(f"{path}.cost: 알 수 없는 키 '{k}'")
                elif k in ("exhaust", "flip") and not isinstance(v, bool):
                    errs.append(f"{path}.cost.{k}: bool 이어야 함")
                elif k not in ("exhaust", "flip") and (not isinstance(v, int) or isinstance(v, bool) or v < 0):
                    errs.append(f"{path}.cost.{k}: 0 이상의 정수여야 함")
    errs += validate_condition(block.get("condition"), f"{path}.condition")
    items = block.get("apply")
    if not isinstance(items, list) or not items:
        errs.append(f"{path}.apply: 비어 있지 않은 목록이어야 함")
        return errs
    for i, e in enumerate(items):
        p = f"{path}.apply[{i}]"
        if not isinstance(e, dict) or set(e) != {"type", "params"}:
            errs.append(f"{p}: {{type, params}} 형식이어야 함")
            continue
        spec = REGISTRY.get(e["type"])
        if spec is None:
            errs.append(f"{p}: 등록되지 않은 효과 종류 '{e['type']}'")
            continue
        params = e["params"] if isinstance(e["params"], dict) else None
        if params is None:
            errs.append(f"{p}.params: 객체여야 함")
            continue
        for r in spec.required:
            if r not in params:
                errs.append(f"{p}: '{e['type']}' 에 필수 params '{r}' 없음")
        for k in params:
            if k not in spec.required and k not in spec.optional:
                errs.append(f"{p}: '{e['type']}' 에 알 수 없는 params '{k}'")
        if e["type"] == "custom" and not params.get("text_ko"):
            errs.append(f"{p}: custom 은 원문 text_ko 를 보존해야 함")
        # 중첩 효과: on_pass/on_fail 은 {type, params} 목록, effects/surge_effects 는 블록
        for key in ("on_pass", "on_fail"):
            if key in params:
                errs += _validate_list(params[key], f"{p}.params.{key}")
        if "options" in params and e["type"] == "one_of":
            if not isinstance(params["options"], list) or len(params["options"]) < 2:
                errs.append(f"{p}.params.options: 선택지 2개 이상의 목록이어야 함")
            else:
                for oi, opt in enumerate(params["options"]):
                    errs += _validate_list(opt, f"{p}.params.options[{oi}]")
        for key in ("effects", "surge_effects"):
            if key in params and e["type"] in ("grant_surge", "item_attack"):
                errs += validate_block(params[key], f"{p}.params.{key}")
    return errs


def _validate_list(items: Any, path: str) -> list[str]:
    if not isinstance(items, list):
        return [f"{path}: 목록이어야 함"]
    errs: list[str] = []
    for i, e in enumerate(items):
        p = f"{path}[{i}]"
        if not isinstance(e, dict) or set(e) != {"type", "params"} or e["type"] not in REGISTRY or not isinstance(e["params"], dict):
            errs.append(f"{p}: 올바른 {{type, params}} 가 아님")
            continue
        spec = REGISTRY[e["type"]]
        for r_ in spec.required:
            if r_ not in e["params"]:
                errs.append(f"{p}: '{e['type']}' 에 필수 params '{r_}' 없음")
        for k in e["params"]:
            if k not in spec.required and k not in spec.optional:
                errs.append(f"{p}: '{e['type']}' 에 알 수 없는 params '{k}'")
    return errs


def validate_tree(data: Any, path: str = "$") -> list[str]:
    """JSON 전체를 훑어 'effects' 키가 있는 곳을 모두 검사.
    effects 가 null 이면 같은 객체에 effects_note(이유) 가 있어야 한다."""
    errs: list[str] = []
    if isinstance(data, dict):
        if "effects" in data:
            if data["effects"] is None:
                if not data.get("effects_note"):
                    errs.append(f"{path}: effects 가 null 이면 effects_note 가 필요함")
            else:
                errs += validate_block(data["effects"], f"{path}.effects")
        for k, v in data.items():
            errs += validate_tree(v, f"{path}.{k}")
    elif isinstance(data, list):
        for i, v in enumerate(data):
            errs += validate_tree(v, f"{path}[{i}]")
    return errs


# ---------------------------------------------------------------- 해석


def check_condition(cond: dict | None, facts: dict) -> bool:
    """facts 예: {"target_adjacent": True, "weapon_type": "rune", "weapon_traits": ["magic"], "weapon_attack_type": "ranged"}"""
    if cond is None:
        return True
    for k, v in cond.items():
        if k == "any":
            ok = any(check_condition(c, facts) for c in v)
        elif k == "all":
            ok = all(check_condition(c, facts) for c in v)
        elif k == "target_adjacent":
            ok = bool(facts.get("target_adjacent")) == v
        elif k == "weapon_type":
            ok = facts.get("weapon_type") == v
        elif k == "weapon_trait":
            ok = v in (facts.get("weapon_traits") or [])
        elif k == "weapon_attack_type":
            ok = facts.get("weapon_attack_type") == v
        else:
            ok = False
        if not ok:
            return False
    return True


def resolve_block(block: dict, ctx: AttackCtx) -> None:
    """블록의 apply 목록을 차례로 ctx 에 반영. 선택/비용/조건 확인은 호출자가 한다."""
    for e in block["apply"]:
        REGISTRY[e["type"]].apply(ctx, e["params"])
