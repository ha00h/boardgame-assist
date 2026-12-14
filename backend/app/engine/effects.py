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
)
COST_KEYS = ("surge", "fatigue", "exhaust")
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
                elif k == "exhaust" and not isinstance(v, bool):
                    errs.append(f"{path}.cost.exhaust: bool 이어야 함")
                elif k != "exhaust" and (not isinstance(v, int) or isinstance(v, bool) or v < 0):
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
