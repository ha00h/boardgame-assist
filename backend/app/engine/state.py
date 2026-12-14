"""디지털 트윈 상태 모델과 이벤트 리듀서.

상태는 이벤트를 차례로 reduce 한 결과다 (state = fold(events)). 난수·시간·I/O 없음.
이벤트: {"seq": int, "type": str, "text": 한국어 요약, "data": {...}}
"""
from __future__ import annotations

import copy
import json
from dataclasses import asdict, dataclass, field
from typing import Callable

Pos = tuple[int, int]


def tpos(v) -> Pos | None:
    return None if v is None else (int(v[0]), int(v[1]))


@dataclass
class Hero:
    id: str
    class_id: str
    name: str
    archetype: str
    speed: int
    max_health: int
    stamina: int
    defense: list[str]
    attributes: dict[str, int]
    equipment: list[str]
    position: Pos | None = None          # 쓰러지면 None (영웅 토큰 위치는 token_pos)
    token_pos: Pos | None = None
    damage: int = 0
    fatigue: int = 0
    conditions: list[str] = field(default_factory=list)
    knocked_out: bool = False
    exhausted: list[str] = field(default_factory=list)   # 눕힌 카드 id
    heroic_feat_used: bool = False


@dataclass
class Monster:
    id: str
    group: str
    rank: str                              # minion / master / lieutenant
    name: str
    speed: int
    max_health: int
    defense: list[str]
    attack: list[str]
    attack_type: str
    abilities: list[dict]
    attributes: dict[str, int] | None
    position: Pos
    damage: int = 0
    conditions: list[str] = field(default_factory=list)
    is_mauler: bool = False
    size: str | None = None                # "large" 또는 null(크기 원문 없음 → 1칸 처리)
    footprint: list[int] = field(default_factory=lambda: [1, 1])   # 기본 [가로, 세로] 칸 수
    cells: list[Pos] = field(default_factory=list)                 # 점유한 모든 칸 (position = 그중 좌상단 기준 칸)


def occupied(f) -> list[Pos]:
    """말이 차지한 칸 목록. 영웅·작은 몬스터는 한 칸, 거대 몬스터는 점유한 모든 칸."""
    cells = getattr(f, "cells", None)
    return list(cells) if cells else [f.position]


@dataclass
class GameState:
    quest_id: str = ""
    hero_count: int = 0
    round: int = 0
    phase: str = "setup"                   # setup / hero_turn / overlord_turn / ended
    heroes: dict[str, Hero] = field(default_factory=dict)
    monsters: dict[str, Monster] = field(default_factory=dict)
    active: str | None = None              # 지금 턴/활성화 중인 영웅 또는 몬스터 id
    actions_left: int = 0
    movement_points: int = 0
    rested: bool = False                   # 이번 턴에 휴식 선언
    attacked: bool = False                 # 몬스터: 이번 활성화에서 공격했는가
    done_heroes: list[str] = field(default_factory=list)
    activated: list[str] = field(default_factory=list)   # 이번 오버로드 턴에 활성화한 몬스터 id
    current_group: str | None = None
    search_tokens: list[dict] = field(default_factory=list)   # {"pos": [x,y], "unique": bool}
    overlord_fatigue_tokens: int = 0
    mauler_id: str | None = None
    winner: str | None = None              # heroes / overlord
    log: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        """JSON 으로 그대로 보낼 수 있는 dict (좌표는 [x, y] 목록)."""
        return json.loads(json.dumps(asdict(self)))

    def clone(self) -> "GameState":
        return copy.deepcopy(self)


Reducer = Callable[[GameState, dict], None]
REDUCERS: dict[str, Reducer] = {}


def reducer(name: str):
    def deco(fn: Reducer):
        REDUCERS[name] = fn
        return fn
    return deco


def reduce_event(state: GameState, ev: dict) -> None:
    """이벤트 하나를 상태에 반영. 정보용 이벤트(attack_resolved 등)는 로그에만 남는다."""
    fn = REDUCERS.get(ev["type"])
    if fn:
        fn(state, ev["data"])
    state.log.append(ev)


def _actor(s: GameState, i: str):
    return s.heroes.get(i) or s.monsters.get(i)


@reducer("game_created")
def _(s, d):
    s.quest_id, s.hero_count, s.phase = d["quest_id"], d["hero_count"], "setup"


@reducer("hero_added")
def _(s, d):
    h = Hero(**{**d["hero"], "position": tpos(d["hero"]["position"])})
    s.heroes[h.id] = h


@reducer("monster_added")
def _(s, d):
    md = d["monster"]
    pos = tpos(md["position"])
    m = Monster(**{**md, "position": pos, "cells": [tpos(c) for c in md.get("cells") or [pos]]})
    s.monsters[m.id] = m
    if d.get("mauler"):
        s.mauler_id = m.id


@reducer("search_token_added")
def _(s, d):
    s.search_tokens.append({"pos": list(d["pos"]), "unique": bool(d.get("unique"))})


@reducer("round_started")
def _(s, d):
    s.round, s.phase = d["round"], "hero_turn"
    s.done_heroes, s.active = [], None


@reducer("turn_started")
def _(s, d):
    s.active, s.actions_left, s.movement_points, s.rested = d["hero"], 2, 0, False
    s.heroes[d["hero"]].exhausted = []   # 턴 시작: 눕힌 카드 회복


@reducer("action_spent")
def _(s, d):
    s.actions_left -= 1


@reducer("movement_gained")
def _(s, d):
    s.movement_points += d["points"]


@reducer("moved")
def _(s, d):
    a = _actor(s, d["actor"])
    a.position = tpos(d.get("anchor") or d["to"])
    if isinstance(a, Monster):
        a.cells = [tpos(c) for c in d.get("cells") or [d["to"]]]
    s.movement_points -= d["cost"]


@reducer("damage_changed")
def _(s, d):
    _actor(s, d["target"]).damage += d["delta"]


@reducer("fatigue_changed")
def _(s, d):
    s.heroes[d["target"]].fatigue += d["delta"]


@reducer("condition_added")
def _(s, d):
    c = _actor(s, d["target"]).conditions
    if d["condition"] not in c:
        c.append(d["condition"])


@reducer("condition_removed")
def _(s, d):
    c = _actor(s, d["target"]).conditions
    if d["condition"] in c:
        c.remove(d["condition"])


@reducer("hero_knocked_out")
def _(s, d):
    h = s.heroes[d["hero"]]
    h.token_pos, h.position, h.knocked_out = h.position, None, True
    h.fatigue, h.damage, h.conditions = h.stamina, h.max_health, []


@reducer("hero_stood_up")
def _(s, d):
    h = s.heroes[d["hero"]]
    h.position, h.token_pos, h.knocked_out = tpos(d["position"]), None, False


@reducer("item_exhausted")
def _(s, d):
    s.heroes[d["hero"]].exhausted.append(d["item"])


@reducer("rest_declared")
def _(s, d):
    s.rested = True


@reducer("search_token_removed")
def _(s, d):
    s.search_tokens = [t for t in s.search_tokens if tuple(t["pos"]) != tuple(d["pos"])]


@reducer("turn_ended")
def _(s, d):
    s.done_heroes.append(d["hero"])
    s.active, s.actions_left, s.movement_points, s.rested = None, 0, 0, False


@reducer("phase_changed")
def _(s, d):
    s.phase = d["phase"]
    if d["phase"] == "overlord_turn":
        s.activated, s.current_group, s.active = [], None, None


@reducer("monster_activation_started")
def _(s, d):
    s.active, s.actions_left, s.movement_points, s.attacked = d["monster"], 2, 0, False
    s.current_group = d["group"]
    s.activated.append(d["monster"])


@reducer("monster_attack_declared")
def _(s, d):
    s.attacked = True


@reducer("monster_activation_ended")
def _(s, d):
    s.active, s.actions_left, s.movement_points, s.attacked = None, 0, 0, False


@reducer("monster_removed")
def _(s, d):
    s.monsters.pop(d["monster"], None)
    if s.active == d["monster"]:
        s.active, s.actions_left, s.movement_points, s.attacked = None, 0, 0, False


@reducer("overlord_tokens_changed")
def _(s, d):
    s.overlord_fatigue_tokens += d["delta"]


@reducer("game_over")
def _(s, d):
    s.phase, s.winner, s.active = "ended", d["winner"], None


def replay(events: list[dict]) -> GameState:
    """이벤트 목록으로 처음부터 상태를 재현한다 (결정적)."""
    s = GameState()
    for ev in events:
        reduce_event(s, copy.deepcopy(ev))
    return s
