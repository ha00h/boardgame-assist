"""오버로드 합법 행동 후보 (PoC-4 토대).

LLM은 좌표나 행동 JSON을 만들지 않는다. 엔진이 현재 상태에서 합법 후보를
만들고, LLM(또는 휴리스틱)은 candidate_id 하나를 고른다. 실행할 때 엔진이
다시 검증하므로, 잘못된 후보 ID나 규칙 위반 행동은 게임 상태에 들어가지 않는다.

범위 (v1):
- 몬스터 한 마리의 활성화 시작 시점 후보만 만든다.
- 후보 종류: escape / attack / move_attack / move_exit / move_hero /
  discard_stun / wait
- 오버로드 카드 플레이는 아직 후보에 넣지 않는다.
- 공격 주사위는 후보 선택 뒤 실행 시점에 입력한다 (실물 주사위 또는 seed).
"""
from __future__ import annotations

import heapq
import json
import math
import random
from pathlib import Path
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

from ..engine import Engine, GameState, RuleError
from ..engine.grid import chebyshev
from ..engine.state import Monster, occupied

Pos = tuple[int, int]

DEFAULT_WEIGHTS = {
    "escape": 100.0, "attack": 60.0, "move_attack": 55.0,
    "move_exit": 30.0, "move_hero": 20.0, "discard_stun": 10.0, "wait": 0.0,
}
_PERSONALITIES = json.loads(
    (Path(__file__).parent / "personalities.json").read_text(encoding="utf-8")
)


def personality(name: str | None) -> dict:
    return _PERSONALITIES.get(name or "balanced", _PERSONALITIES["balanced"])


def _policy(engine: Engine) -> dict:
    return getattr(engine.quest, "overlord_policy", {}) or {}


def _weight(engine: Engine, kind: str) -> float:
    weights = _policy(engine).get("weights") or {}
    return float(weights.get(kind, DEFAULT_WEIGHTS[kind]))


def _attack_score(engine: Engine, kind: str, hero) -> float:
    policy = _policy(engine)
    hp_left = hero.max_health - hero.damage
    score = _weight(engine, kind) - float(policy.get("weak_target_bonus", 1.0)) * hp_left
    if hp_left <= 3:
        score += float(policy.get("ko_bonus", 0))
    return score


def _exit_score(engine: Engine, state: GameState, gained: int) -> float:
    policy = _policy(engine)
    urgency = max(0, state.round - 4) * 2.0
    return _weight(engine, "move_exit") + float(policy.get("progress_bonus", 1.0)) * gained + urgency

DiceRoller = Callable[[list[str]], list[dict]]


@dataclass(frozen=True)
class Candidate:
    candidate_id: str
    monster_id: str
    kind: str
    summary_ko: str
    target_id: str | None = None
    destination: list[int] | None = None
    movement_cost: int = 0
    distance_to_target: int | None = None
    score_hint: float = 0.0
    features: dict[str, Any] = field(default_factory=dict)
    actions: tuple[dict, ...] = ()

    def public_dict(self) -> dict:
        """LLM 프롬프트용. 실행용 행동 경로와 휴리스틱 점수는 빼고 선택에 필요한 정보만 준다."""
        data = asdict(self)
        data.pop("actions", None)
        data.pop("score_hint", None)
        return data


# --------------------------------------------------------------------- 상태 요약
def state_view(state: GameState, monster_id: str) -> dict:
    """오버로드 의사결정 입력 요약. JSON으로 그대로 보낼 수 있다."""
    return {
        "round": state.round,
        "phase": state.phase,
        "overlord_fatigue_tokens": state.overlord_fatigue_tokens,
        "active_monster_id": monster_id,
        "heroes": [
            {
                "id": h.id,
                "name": h.name,
                "position": list(h.position) if h.position else None,
                "health_left": h.max_health - h.damage,
                "max_health": h.max_health,
                "fatigue": h.fatigue,
                "stamina": h.stamina,
                "conditions": list(h.conditions),
                "knocked_out": h.knocked_out,
            }
            for h in state.heroes.values()
        ],
        "monsters": [
            {
                "id": m.id,
                "name": m.name,
                "group": m.group,
                "rank": m.rank,
                "position": list(m.position),
                "cells": [list(c) for c in occupied(m)],
                "health_left": m.max_health - m.damage,
                "max_health": m.max_health,
                "conditions": list(m.conditions),
                "is_mauler": m.is_mauler,
                "activated": m.id in state.activated,
            }
            for m in state.monsters.values()
        ],
        "overlord_hand_count": len(state.overlord_hand),
        "overlord_deck_count": len(state.overlord_deck),
    }


def decision_view(state: GameState, monster_id: str, candidates: list[Candidate]) -> dict:
    """LLM에게 줄 전체 입력: 상태 요약 + 후보 목록."""
    return {
        "state": state_view(state, monster_id),
        "candidates": [c.public_dict() for c in candidates],
        "output_format": {
            "candidate_id": "후보 중 하나의 candidate_id",
            "reason": "선택 이유 한 문장",
            "dialogue": "오버로드 대사 1~2문장",
        },
    }


def compact_decision_prompt(state: GameState, monster_id: str, candidates: list[Candidate]) -> str:
    """학습·추론 효율을 위해 핵심 전략 정보만 압축한 텍스트 프롬프트(~350~450토큰)."""
    m = state.monsters[monster_id]
    m_hp = m.max_health - m.damage
    m_tag = f"{m.id}({m.name}, HP {m_hp}/{m.max_health}" + (", 마울러" if m.is_mauler else "") + ")"
    hero_parts = []
    for h in state.heroes.values():
        hp = h.max_health - h.damage
        st = "쓰러짐" if h.knocked_out else f"HP {hp}/{h.max_health}"
        hero_parts.append(f"{h.id}({st})")
    maulers = [x for x in state.monsters.values() if x.is_mauler]
    mauler_str = (
        ", ".join(f"{x.id}(HP {x.max_health - x.damage}/{x.max_health})" for x in maulers)
        if maulers
        else "없음"
    )
    lines = [
        f"R{state.round} | 피로토큰 {state.overlord_fatigue_tokens}/5 | 활성: {m_tag}",
        f"영웅: {', '.join(hero_parts)}",
        f"마울러: {mauler_str}",
        "후보:",
    ]
    for c in candidates:
        extra = []
        if c.target_id and c.target_id in state.heroes:
            th = state.heroes[c.target_id]
            extra.append(f"대상={th.id}(HP {th.max_health - th.damage})")
        if c.distance_to_target is not None:
            extra.append(f"거리={c.distance_to_target}")
        if c.kind == "escape":
            extra.append("탈출(토큰+1)")
        info = f" ({', '.join(extra)})" if extra else ""
        lines.append(f"- {c.candidate_id} | {c.kind}{info}")
    return "\n".join(lines)


# --------------------------------------------------------------------- 이동 탐색
class _MoveSearch:
    """몬스터 한 마리가 이동 행동 1~2회로 닿을 수 있는 위치를 찾는다."""

    def __init__(self, engine: Engine, state: GameState, monster: Monster):
        self.engine = engine
        self.state = state
        self.monster = monster
        self.grid = engine.grid
        self.figs = engine._figures(state)
        self.large = len(occupied(monster)) > 1
        self._dijkstra()

    def _dijkstra(self) -> None:
        """점유 칸들을 출발점으로, 한 칸짜리 말 기준 이동 비용과 경로를 구한다.

        영웅 칸은 지나갈 수 없고, 아군 몬스터 칸은 지나갈 수 있다.
        거대 몬스터는 이 경로에 최종 배치(place)를 붙여 엔진이 다시 검증한다.
        """
        starts = occupied(self.monster)
        self.best: dict[Pos, int] = {p: 0 for p in starts}
        self.parent: dict[Pos, Pos] = {}
        self.source: dict[Pos, Pos] = {p: p for p in starts}
        pq: list[tuple[int, Pos]] = [(0, p) for p in starts]
        heapq.heapify(pq)
        while pq:
            cost, cur = heapq.heappop(pq)
            if cost != self.best.get(cur):
                continue
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if dx == dy == 0:
                        continue
                    p = (cur[0] + dx, cur[1] + dy)
                    if not self.grid.passable(p):
                        continue
                    occ = self.figs.get(p)
                    if occ and occ in self.state.heroes:
                        continue
                    new_cost = cost + self.grid.step_cost(p)
                    if new_cost >= self.best.get(p, 10 ** 9):
                        continue
                    self.best[p] = new_cost
                    self.parent[p] = cur
                    self.source[p] = self.source[cur]
                    heapq.heappush(pq, (new_cost, p))

    def path_to(self, dest: Pos) -> list[Pos]:
        path = [dest]
        while path[-1] in self.parent:
            path.append(self.parent[path[-1]])
        path.reverse()
        return path[1:]   # 출발 칸 제외

    def _split_moves(self, path: list[Pos], exit_map: bool = False) -> list[dict] | None:
        """경로를 이동 행동 단위(속도만큼)로 나눈다. 행동 2회를 넘으면 None."""
        speed = self.monster.speed
        chunks: list[list[Pos]] = []
        chunk: list[Pos] = []
        cost = 0
        for p in path:
            step = self.grid.step_cost(p)
            if cost + step > speed:
                if not chunk:
                    return None
                chunks.append(chunk)
                chunk, cost = [], 0
            chunk.append(p)
            cost += step
        if chunk or exit_map:
            chunks.append(chunk)
        if exit_map:
            # 탈출은 마지막 이동 행동 안에서 이동 점수 1을 더 쓴다.
            last_cost = sum(self.grid.step_cost(p) for p in chunks[-1])
            if last_cost + 1 > speed:
                if len(chunks) >= 2:
                    return None
                chunks.append([])
        if len(chunks) > 2:
            return None
        actions = []
        for i, part in enumerate(chunks):
            action: dict[str, Any] = {
                "type": "move",
                "actor": self.monster.id,
                "path": [list(p) for p in part],
            }
            if i > 0:
                action["new_action"] = True
            if exit_map and i == len(chunks) - 1:
                action["exit_map"] = True
            actions.append(action)
        return actions

    def destinations(self, max_actions: int = 1) -> list[dict]:
        """이동 행동 max_actions회 안에 끝낼 수 있는 위치 목록.

        각 항목: {anchor, cells, cost, actions}
        anchor는 몬스터 position 기준 칸(거대 몬스터는 좌상단), cells는 점유 칸.
        """
        monster = self.monster
        limit = monster.speed * max_actions
        out: list[dict] = []
        if not self.large:
            for dest, cost in sorted(self.best.items(), key=lambda kv: (kv[1], kv[0])):
                if dest == monster.position or cost > limit:
                    continue
                if dest in self.figs:
                    continue
                actions = self._split_moves(self.path_to(dest))
                if actions is None or len(actions) > max_actions:
                    continue
                out.append({"anchor": dest, "cells": [dest], "cost": cost, "actions": actions})
            return out

        # 거대 몬스터: 가능한 모든 배치(anchor)를 보고, 그 배치 안의 한 칸까지의
        # 이동 비용이 가장 싼 것을 고른다. 최종 배치는 엔진이 검증한다.
        width = max(c[0] for c in occupied(monster)) - min(c[0] for c in occupied(monster)) + 1
        height = max(c[1] for c in occupied(monster)) - min(c[1] for c in occupied(monster)) + 1
        anchors = set()
        for (x, y) in self.grid.cells if hasattr(self.grid, "cells") else self.best:
            for dx in range(width):
                for dy in range(height):
                    anchors.add((x - dx, y - dy))
        for anchor in sorted(anchors):
            cells = [(anchor[0] + i, anchor[1] + j) for j in range(height) for i in range(width)]
            if anchor == monster.position:
                continue
            if any(not self.grid.passable(c) for c in cells):
                continue
            if any(self.figs.get(c) not in (None, monster.id) for c in cells):
                continue
            reachable = [(self.best[c], c) for c in cells if c in self.best]
            if not reachable:
                continue
            cost, end_cell = min(reachable)
            if cost > limit:
                continue
            path = self.path_to(end_cell)
            actions = self._split_moves(path)
            if actions is None or len(actions) > max_actions:
                continue
            # 거대 몬스터 이동은 from_cell/place가 필요하다. 두 번 나눠 이동하면
            # 중간 배치도 필요하므로 v1에서는 이동 행동 1회짜리만 후보로 낸다.
            if len(actions) != 1:
                continue
            actions[0]["from_cell"] = list(self.source[end_cell])
            actions[0]["place"] = list(anchor)
            out.append({"anchor": anchor, "cells": cells, "cost": cost, "actions": actions})
        out.sort(key=lambda d: (d["cost"], d["anchor"]))
        return out

    def escape_actions(self) -> tuple[list[dict], int] | None:
        """출구로 탈출하는 이동 행동 목록과 총 이동 비용. 불가능하면 None."""
        monster = self.monster
        if self.large or monster.group not in self.engine.quest.escape_groups:
            return None
        exits = [e for e in self.grid.exit_cells
                 if e in self.best and self.figs.get(e) in (None, monster.id)]
        if not exits:
            return None
        dest = min(exits, key=lambda e: self.best[e])
        actions = self._split_moves(self.path_to(dest), exit_map=True)
        if actions is None:
            return None
        return actions, self.best[dest] + 1



def _path_distances(engine: Engine, targets: list[Pos]) -> dict[Pos, int]:
    """목표 칸까지의 실제 이동 비용(벽·물 반영, 말은 무시). 직선 거리보다 정확하다."""
    grid = engine.grid
    best: dict[Pos, int] = {target: 0 for target in targets}
    pq: list[tuple[int, Pos]] = [(0, target) for target in targets]
    heapq.heapify(pq)
    while pq:
        cost, cur = heapq.heappop(pq)
        if cost != best.get(cur):
            continue
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx == dy == 0:
                    continue
                nxt = (cur[0] + dx, cur[1] + dy)
                if not grid.passable(nxt):
                    continue
                new_cost = cost + grid.step_cost(nxt)
                if new_cost >= best.get(nxt, 10 ** 9):
                    continue
                best[nxt] = new_cost
                heapq.heappush(pq, (new_cost, nxt))
    return best


def _remaining(distances: dict[Pos, int], cells: list[Pos]) -> int:
    return min(distances.get(c, 10 ** 9) for c in cells)

# --------------------------------------------------------------------- 후보 생성
def _max_range_faces(engine: Engine, colors: list[str]) -> list[dict]:
    """사거리가 가장 길게 나오는 눈. 후보 합법성 확인용이다."""
    dice = []
    for color in colors:
        faces = engine.static.dice[color]["faces"]
        face = max(faces, key=lambda f: (f.get("range", 0), f.get("damage", 0)))
        dice.append({"die": color, "face": face["face"]})
    return dice


def _max_range(engine: Engine, colors: list[str]) -> int:
    total = 0
    for color in colors:
        total += max(f.get("range", 0) for f in engine.static.dice[color]["faces"])
    return total


def _dry_run(engine: Engine, state: GameState, monster_id: str,
             actions: tuple[dict, ...], activation_tests: dict | None) -> bool:
    """후보 행동 전체를 엔진에 시험 적용한다. 공격은 최대 사거리 눈으로 본다."""
    try:
        current = state
        if current.active is None:
            activation: dict[str, Any] = {"type": "activate_monster", "monster": monster_id}
            if activation_tests:
                activation["tests"] = activation_tests
            current, _ = engine.apply(current, activation)
        for action in actions:
            current, _ = engine.apply(current, action)
        if monster_id in current.monsters and current.active == monster_id \
                and current.phase != "ended":
            current, _ = engine.apply(current, {"type": "end_activation", "monster": monster_id})
        return True
    except RuleError:
        return False


def _attack_action(engine: Engine, state: GameState, monster: Monster, hero_id: str) -> dict:
    return {
        "type": "attack",
        "actor": monster.id,
        "target": hero_id,
        "dice": _max_range_faces(engine, list(monster.attack)),
        "defense": [{"die": c, "face": 1} for c in state.heroes[hero_id].defense],
    }


def _distance(cells: list[Pos], target: Pos) -> int:
    return min(chebyshev(c, target) for c in cells)


def generate_candidates(engine: Engine, state: GameState, monster_id: str,
                        activation_tests: dict | None = None) -> list[Candidate]:
    """몬스터 활성화 시작 시점의 합법 행동 후보를 만든다."""
    if state.phase != "overlord_turn":
        raise RuleError("오버로드 턴이 아닙니다.")
    if monster_id not in state.monsters:
        raise RuleError(f"알 수 없는 몬스터입니다: {monster_id}")
    monster = state.monsters[monster_id]
    if state.active not in (None, monster_id):
        raise RuleError(f"지금은 {state.active} 활성화 중입니다.")
    if state.active == monster_id and (state.actions_left != 2 or state.movement_points != 0
                                       or state.attacked):
        raise RuleError("후보 생성은 몬스터 활성화 시작 시점에만 지원합니다 (v1).")

    # 활성화 자체가 가능한지 먼저 확인한다 (무리 순서, 상태 시험 등).
    if state.active is None:
        activation: dict[str, Any] = {"type": "activate_monster", "monster": monster_id}
        if activation_tests:
            activation["tests"] = activation_tests
        engine.apply(state, activation)   # 불가능하면 RuleError가 그대로 올라간다

    search = _MoveSearch(engine, state, monster)
    heroes = [h for h in state.heroes.values() if not h.knocked_out and h.position]
    candidates: list[Candidate] = []

    def add(candidate: Candidate) -> bool:
        if any(c.candidate_id == candidate.candidate_id for c in candidates):
            return False
        if _dry_run(engine, state, monster_id, candidate.actions, activation_tests):
            candidates.append(candidate)
            return True
        return False

    # 1) 탈출 — 퀘스트 승리에 직접 닿는 후보
    escape = search.escape_actions()
    if escape:
        actions, cost = escape
        add(Candidate(
            candidate_id=f"{monster_id}:escape",
            monster_id=monster_id,
            kind="escape",
            summary_ko=f"{monster.name}이(가) 출구로 탈출해 오버로드 피로 토큰을 얻는다",
            movement_cost=cost,
            score_hint=_weight(engine, "escape"),
            features={"gains_token": True, "tokens_after": state.overlord_fatigue_tokens + 1},
            actions=tuple(actions),
        ))

    # 2) 공격 — 제자리 공격을 먼저, 안 되면 이동 후 공격 중 가장 싼 위치
    destinations_1 = search.destinations(max_actions=1)
    for hero in heroes:
        attack = _attack_action(engine, state, monster, hero.id)
        dist_now = _distance(occupied(monster), hero.position)
        if monster.attack_type != "ranged" or dist_now <= _max_range(engine, list(monster.attack)):
            if _dry_run(engine, state, monster_id, (attack,), activation_tests):
                add(Candidate(
                    candidate_id=f"{monster_id}:attack:{hero.id}",
                    monster_id=monster_id,
                    kind="attack",
                    summary_ko=f"{monster.name}이(가) 제자리에서 {hero.name}을(를) 공격한다",
                    target_id=hero.id,
                    destination=list(monster.position),
                    distance_to_target=dist_now,
                    score_hint=_attack_score(engine, "attack", hero),
                    features={"target_health_left": hero.max_health - hero.damage},
                    actions=(attack,),
                ))
                continue
        best = None
        for dest in destinations_1:
            dist = _distance(dest["cells"], hero.position)
            if monster.attack_type == "ranged" and dist > _max_range(engine, list(monster.attack)):
                continue
            actions = tuple(dest["actions"]) + (attack,)
            if not _dry_run(engine, state, monster_id, actions, activation_tests):
                continue
            key = (dest["cost"], dist, dest["anchor"])
            if best is None or key < best[0]:
                best = (key, dest, dist, actions)
        if best:
            _, dest, dist, actions = best
            add(Candidate(
                candidate_id=f"{monster_id}:move_attack:{hero.id}:{dest['anchor'][0]},{dest['anchor'][1]}",
                monster_id=monster_id,
                kind="move_attack",
                summary_ko=f"{monster.name}이(가) {list(dest['anchor'])}로 이동해 {hero.name}을(를) 공격한다",
                target_id=hero.id,
                destination=list(dest["anchor"]),
                movement_cost=dest["cost"],
                distance_to_target=dist,
                score_hint=_attack_score(engine, "move_attack", hero),
                features={"target_health_left": hero.max_health - hero.damage},
                actions=actions,
            ))

    # 3) 이동만 — 출구 쪽 / 영웅 쪽으로 가장 많이 다가가는 위치
    destinations_2 = search.destinations(max_actions=2)
    if monster.group in engine.quest.escape_groups and engine.grid.exit_cells:
        exits = list(engine.grid.exit_cells)
        exit_distances = _path_distances(engine, exits)
        current_dist = _remaining(exit_distances, occupied(monster))
        options = []
        for dest in destinations_2:
            dist = _remaining(exit_distances, dest["cells"])
            if dist < current_dist:
                options.append((dist, dest["cost"], dest))
        options.sort(key=lambda x: (x[0], x[1], x[2]["anchor"]))
        for dist, _, dest in options:
            if add(Candidate(
                candidate_id=f"{monster_id}:move_exit:{dest['anchor'][0]},{dest['anchor'][1]}",
                monster_id=monster_id,
                kind="move_exit",
                summary_ko=f"{monster.name}이(가) 출구 쪽 {list(dest['anchor'])}로 이동한다",
                destination=list(dest["anchor"]),
                movement_cost=dest["cost"],
                distance_to_target=dist,
                score_hint=_exit_score(engine, state, current_dist - dist),
                features={"exit_distance_before": current_dist, "exit_distance_after": dist},
                actions=tuple(dest["actions"]),
            )):
                break

    for hero in heroes:
        if any(c.target_id == hero.id and c.kind in ("attack", "move_attack") for c in candidates):
            continue
        hero_distances = _path_distances(engine, [hero.position])
        current_dist = _remaining(hero_distances, occupied(monster))
        options = []
        for dest in destinations_2:
            dist = _remaining(hero_distances, dest["cells"])
            if dist < current_dist:
                options.append((dist, dest["cost"], dest))
        options.sort(key=lambda x: (x[0], x[1], x[2]["anchor"]))
        for dist, _, dest in options:
            if add(Candidate(
                candidate_id=f"{monster_id}:move_hero:{hero.id}:{dest['anchor'][0]},{dest['anchor'][1]}",
                monster_id=monster_id,
                kind="move_hero",
                summary_ko=f"{monster.name}이(가) {hero.name} 쪽 {list(dest['anchor'])}로 이동한다",
                target_id=hero.id,
                destination=list(dest["anchor"]),
                movement_cost=dest["cost"],
                distance_to_target=dist,
                score_hint=_weight(engine, "move_hero") + (current_dist - dist),
                features={"target_health_left": hero.max_health - hero.damage},
                actions=tuple(dest["actions"]),
            )):
                break

    # 4) 기절 버리기 / 대기 — 항상 마지막 선택지로 남긴다
    if "stunned" in monster.conditions:
        add(Candidate(
            candidate_id=f"{monster_id}:discard_stun",
            monster_id=monster_id,
            kind="discard_stun",
            summary_ko=f"{monster.name}이(가) 행동을 써서 기절을 버린다",
            score_hint=_weight(engine, "discard_stun"),
            actions=({"type": "discard_condition", "actor": monster_id},),
        ))
    add(Candidate(
        candidate_id=f"{monster_id}:wait",
        monster_id=monster_id,
        kind="wait",
        summary_ko=f"{monster.name}이(가) 아무것도 하지 않고 활성화를 마친다",
        destination=list(monster.position),
        score_hint=_weight(engine, "wait"),
        actions=(),
    ))
    return candidates


def adjusted_score(candidate: Candidate, personality_name: str | None = None,
                   round_no: int = 1) -> float:
    preset = personality(personality_name)
    mult = (preset.get("multipliers") or {}).get(candidate.kind, 1.0)
    score = candidate.score_hint * mult
    # 튜토리얼 난이도: 초반 라운드에는 탈출을 서두르지 않는다
    delay = preset.get("escape_delay_rounds", 0)
    if candidate.kind in ("escape", "move_exit") and round_no <= delay:
        score -= 80.0
    return score


def heuristic_choice(
    candidates: list[Candidate],
    personality_name: str | None = None,
    temperature: float | None = None,
    rng: random.Random | None = None,
    round_no: int = 1,
) -> Candidate:
    """성향 프리셋과 온도를 적용해 후보를 고른다.

    온도 0이면 최고 점수, 높을수록 하위 후보도 확률적으로 뽑힌다.
    합법 후보만 대상이므로 어떤 선택도 규칙을 어기지 않는다.
    """
    if not candidates:
        raise RuleError("선택할 후보가 없습니다.")
    preset = personality(personality_name)
    temp = preset.get("temperature", 0.0) if temperature is None else temperature
    scored = [(adjusted_score(c, personality_name, round_no), c) for c in candidates]
    if not temp or temp <= 0:
        return max(scored, key=lambda x: (x[0], x[1].candidate_id))[1]
    rng = rng or random.Random()
    # 점수 스케일이 크므로 온도를 점수 단위로 환산한다 (온도 0.3 ≈ 점수차 3에서 약 10배 차이)
    scale = max(temp * 10.0, 0.1)
    top = max(s for s, _ in scored)
    weights = [math.exp((s - top) / scale) for s, _ in scored]
    return rng.choices([c for _, c in scored], weights=weights, k=1)[0]


# --------------------------------------------------------------------- 후보 실행
def _choose_surges(engine: Engine, state: GameState, monster_id: str,
                   attack_dice: list[dict], distance: int | None) -> list[str]:
    """굴린 서지를 단순 규칙으로 쓴다: 사거리가 모자라면 사거리, 아니면 피해."""
    surge_total = 0
    range_total = 0
    for die in attack_dice:
        face = next(f for f in engine.static.dice[die["die"]]["faces"]
                    if f["face"] == die["face"])
        if face.get("miss"):
            return []
        surge_total += face.get("surge", 0)
        range_total += face.get("range", 0)
    if surge_total < 1:
        return []
    options = engine.surge_options(state, monster_id)
    range_option = next((o for o in options if "Range" in o["text"] or "사거리" in o["text"]), None)
    damage_option = next((o for o in options if "[체력]" in o["text"]), None)
    if distance is not None and range_total < distance and range_option:
        return [range_option["id"]]
    if damage_option:
        return [damage_option["id"]]
    return [range_option["id"]] if range_option else []


def execute_candidate(engine: Engine, state: GameState, candidate: Candidate,
                      dice_roller: DiceRoller | None = None,
                      activation_tests: dict | None = None,
                      defense_pending: bool = False) -> tuple[GameState, list[dict], list[dict]]:
    """선택된 후보를 실제로 실행한다. (새 상태, 이벤트, 적용한 행동 목록)

    공격 후보는 dice_roller(colors) -> [{die, face}, ...] 로 주사위를 입력받는다.
    실물 주사위 결과를 넣어도 되고, seed 기반 롤러를 넣어도 된다.
    """
    monster_id = candidate.monster_id
    if monster_id not in state.monsters:
        raise RuleError(f"알 수 없는 몬스터입니다: {monster_id}")
    if state.active not in (None, monster_id):
        raise RuleError(f"지금은 {state.active} 활성화 중입니다.")

    current = state
    events: list[dict] = []
    applied: list[dict] = []

    def apply(action: dict) -> None:
        nonlocal current
        current, new_events = engine.apply(current, action)
        events.extend(new_events)
        applied.append(action)

    if current.active is None:
        activation: dict[str, Any] = {"type": "activate_monster", "monster": monster_id}
        if activation_tests:
            activation["tests"] = activation_tests
        apply(activation)

    for action in candidate.actions:
        if action["type"] == "attack":
            if dice_roller is None:
                raise RuleError("공격 후보 실행에는 주사위 입력(dice_roller)이 필요합니다.")
            monster = current.monsters[monster_id]
            target = current.heroes[action["target"]]
            attack_dice = dice_roller(list(monster.attack))
            if defense_pending:
                current.defense_pending = {
                    "attacker": monster_id,
                    "target": action["target"],
                    "attack_dice": attack_dice,
                    "candidate_actions": candidate.actions,
                }
                events.append({"type": "defense_pending", "text": f"{monster.name} 공격 선언: 방어 주사위 대기", "data": dict(current.defense_pending)})
                return current, events, applied
            attack = {
                "type": "attack",
                "actor": monster_id,
                "target": action["target"],
                "dice": attack_dice,
                "defense": dice_roller(list(target.defense)),
            }
            surges = _choose_surges(engine, current, monster_id,
                                    attack["dice"], candidate.distance_to_target)
            if surges:
                attack["surges"] = surges
            apply(attack)
        else:
            apply(dict(action))
        if current.phase == "ended":
            break

    if current.phase != "ended" and monster_id in current.monsters \
            and current.active == monster_id:
        apply({"type": "end_activation", "monster": monster_id})
    return current, events, applied
