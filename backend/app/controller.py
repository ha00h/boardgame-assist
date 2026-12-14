"""어두운 매력: 오버로드가 조종하는 영웅의 '무작위 조종기' (엔진 밖, seed 로 결정적).

카드 글: 실패한 영웅을 이번 턴 오버로드의 몬스터인 것처럼 이동 또는 공격 행동을 시킬 수 있다. 강제로 [피로]를 받게 하거나 포션을 쓰게 할 수는 없지만,
영웅이 자기 자신을 공격하게 할 수는 있다.
이 도우미는 그 선택을 입력(행동 dict)으로 만들어 준다: 가능한 이동·공격 중 하나를 무작위로 골라 엔진에 시험해 보고(dry-run, 상태는 그대로)
통과한 것만 돌려준다. [피로]를 쓰는 추가 이동(gain_movement)·[서지] 능력·기술·수색 카드(포션)는 절대 고르지 않는다.
조종당하는 영웅은 이동과 장착한 무기로 하는 기본 공격만 한다(사용자 결정 2026-12-14). 무기 자신의 [서지] 능력은 엔진이 허용하지만 이 도우미는 고르지 않는다.
주사위는 눈 선택 입력({die, face})을 같은 seed 의 난수로 만든다 — 실물 주사위를 쓰려면 dice_roller 를 바꿔 끼우면 된다.
"""
from __future__ import annotations

import random
from collections import deque
from typing import Any, Callable

from .engine import Engine, GameState, RuleError
from .engine.grid import chebyshev

DiceRoller = Callable[[random.Random, list[str]], list[dict]]


def seeded_dice(rng: random.Random, colors: list[str]) -> list[dict]:
    return [{"die": c, "face": rng.randint(1, 6)} for c in colors]


class RandomController:
    def __init__(self, engine: Engine, seed: int | str, dice_roller: DiceRoller = seeded_dice, tries: int = 40):
        self.engine, self.rng, self.roll, self.tries = engine, random.Random(seed), dice_roller, tries

    # ---- 후보 만들기
    def _weapons(self, state: GameState, hid: str) -> list[str | None]:
        h = state.heroes[hid]
        ws: list[str | None] = [None]
        for iid in h.equipment:
            it = self.engine._item(h, iid)
            if it and it.get("attack_type") in ("melee", "ranged"):
                ws.append(iid)
        return ws[1:] if len(ws) > 1 else ws          # 장착한 무기가 있으면 그 무기로만 (맨손은 무기가 없을 때만)

    def _attack_candidates(self, state: GameState, hid: str) -> list[dict]:
        h = state.heroes[hid]
        out = []
        for t in sorted(state.heroes):
            if state.heroes[t].knocked_out:
                continue
            for w in self._weapons(state, hid):
                colors = list(self.engine._item(h, w)["attack"]) if w else ["blue"]
                out.append({"type": "attack", "actor": hid, "target": t, "weapon": w, "_colors": colors, "_dcolors": list(state.heroes[t].defense)})
        self.rng.shuffle(out)
        return out

    def _move_candidates(self, state: GameState, hid: str) -> list[dict]:
        eng, h = self.engine, state.heroes[hid]
        new_action = state.movement_points == 0
        mp = state.movement_points + (h.speed if new_action else 0)
        figs = eng._figures(state)
        start = h.position
        best = {start: 0}
        parent: dict = {}
        q = deque([start])
        while q:
            cur = q.popleft()
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    p = (cur[0] + dx, cur[1] + dy)
                    if (dx, dy) == (0, 0) or not eng.grid.passable(p):
                        continue
                    occ = figs.get(p)
                    if occ and occ in state.heroes:          # 영웅(적)은 지나갈 수 없음
                        continue
                    c = best[cur] + eng.grid.step_cost(p)
                    if c > mp or c >= best.get(p, 10 ** 9):
                        continue
                    best[p] = c
                    parent[p] = cur
                    q.append(p)
        cells = sorted(p for p in best if p != start and p not in figs)
        self.rng.shuffle(cells)
        out = []
        for c in cells:
            path = [c]
            while parent[path[-1]] != start:
                path.append(parent[path[-1]])
            out.append({"type": "move", "actor": hid, "path": [list(p) for p in reversed(path)], "new_action": new_action})
        return out

    def _legal(self, state: GameState, cands: list[dict]) -> dict | None:
        for c in cands[: self.tries]:
            act = {k: v for k, v in c.items() if not k.startswith("_")}
            if c["type"] == "attack":
                act["dice"] = self.roll(self.rng, c["_colors"])
                act["defense"] = self.roll(self.rng, c["_dcolors"])
                if act["weapon"] is None:
                    act.pop("weapon")
            try:
                self.engine.apply(state, act)
            except RuleError:
                continue
            return act
        return None

    # ---- 공개 API
    def next_action(self, state: GameState, hero_id: str) -> dict:
        """조종 중인 영웅의 다음 입력 하나 (공격/이동 중 무작위). 할 수 있는 게 없으면 end_control."""
        h = state.heroes[hero_id]
        if h.knocked_out or not state.control_active or state.active != hero_id:
            return {"type": "end_control", "hero": hero_id}
        opts = []
        if not state.attacked:
            a = self._legal(state, self._attack_candidates(state, hero_id))
            if a:
                opts.append(a)
        m = self._legal(state, self._move_candidates(state, hero_id))
        if m:
            opts.append(m)
        if not opts:
            return {"type": "end_control", "hero": hero_id}
        return self.rng.choice(opts)

    def play(self, state: GameState, hero_id: str, extra: dict[str, Any] | None = None) -> tuple[GameState, list[dict], list[dict]]:
        """control_hero 부터 end_control 까지 한 번에. (최종 상태, 이벤트, 쓴 입력 목록) — 입력 목록을 그대로 다시 넣으면 같은 결과.
        extra 는 공격 행동에 덧붙일 입력 (예: {"ko_draw": False})."""
        actions: list[dict] = [{"type": "control_hero", "hero": hero_id}]
        s, events = self.engine.apply(state, actions[0])
        for _ in range(8):
            act = self.next_action(s, hero_id)
            if extra and act["type"] == "attack":
                act = {**act, **extra}
            actions.append(act)
            s, ev = self.engine.apply(s, act)
            events += ev
            if not s.control_active:
                break
        return s, events, actions
