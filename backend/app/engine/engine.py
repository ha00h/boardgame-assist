"""결정적 게임 엔진: apply(state, action) -> (new_state, events).

- 난수 없음: 주사위·시험 결과는 모두 행동(action)의 입력으로 받는다.
- 검증 오류는 RuleError(한국어 메시지). 오류가 나면 입력 state 는 바뀌지 않는다.
- 상태 변화는 모두 이벤트로 기록되고 state.reduce 로만 적용된다 -> replay(events) 로 재현.
행동 형식은 backend/app/engine/README.md 참고.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .effects import AttackCtx, check_condition, resolve_block
from .errors import RuleError
from .grid import GridMap, Pos, chebyshev
from .quest import QuestRules
from .state import GameState, Hero, Monster, occupied, reduce_event, replay as _replay
from .static import StaticData

COND_KO = {"diseased": "질병", "poisoned": "중독", "immobilized": "이동불가", "stunned": "기절"}
RECOVER_FATIGUE = {"trigger": "on_surge", "cost": {"surge": 1}, "condition": None,
                   "apply": [{"type": "recover_fatigue", "params": {"amount": 1}}]}
RECOVER_FATIGUE_ID = "recover_fatigue"


@dataclass
class Ab:
    id: str
    text: str
    block: dict


def _pos(v: Any) -> Pos:
    try:
        if len(v) == 2 and all(isinstance(i, int) and not isinstance(i, bool) for i in v):
            return (v[0], v[1])
    except TypeError:
        pass
    raise RuleError(f"좌표 형식이 잘못되었습니다: {v!r} ([x, y] 정수 두 개)")


class _Run:
    """한 번의 apply 작업. 상태 복사본에 이벤트를 즉시 반영해 가며 쌓는다."""

    def __init__(self, state: GameState):
        self.s = state.clone()
        self.events: list[dict] = []

    def emit(self, type_: str, text: str, **data) -> None:
        ev = {"seq": len(self.s.log) + 1, "type": type_, "text": text, "data": data}
        reduce_event(self.s, ev)
        self.events.append(ev)

    def hero(self, i: str) -> Hero:
        if i not in self.s.heroes:
            raise RuleError(f"알 수 없는 영웅입니다: {i}")
        return self.s.heroes[i]

    def monster(self, i: str) -> Monster:
        if i not in self.s.monsters:
            raise RuleError(f"지도에 없는 몬스터입니다: {i}")
        return self.s.monsters[i]


class Engine:
    def __init__(self, static: StaticData, grid: GridMap, quest: QuestRules | None = None, quest_id: str = "first_blood"):
        self.static, self.grid = static, grid
        self.quest = quest or QuestRules.from_json(static.quests[quest_id])
        self._handlers = {
            "start_turn": self._start_turn, "move": self._move, "gain_movement": self._gain_movement,
            "attack": self._attack, "rest": self._rest, "search": self._search, "stand_up": self._stand_up,
            "revive": self._revive, "discard_condition": self._discard_condition, "use_skill": self._use_skill,
            "end_turn": self._end_turn_action, "activate_monster": self._activate_monster,
            "end_activation": self._end_activation, "end_overlord_turn": self._end_overlord_turn,
        }

    # ------------------------------------------------------------ 공개 API
    def apply(self, state: GameState, action: dict) -> tuple[GameState, list[dict]]:
        if state.phase == "ended":
            raise RuleError("게임이 이미 끝났습니다.")
        if state.phase == "setup":
            raise RuleError("게임이 아직 시작되지 않았습니다.")
        h = self._handlers.get(action.get("type"))
        if h is None:
            raise RuleError(f"알 수 없는 행동입니다: {action.get('type')!r}")
        r = _Run(state)
        h(r, action)
        self._check_victory(r)
        return r.s, r.events

    @staticmethod
    def replay(events: list[dict]) -> GameState:
        return _replay(events)

    def new_game(self, heroes: list[dict], monsters: list[dict], mauler: str | None = None,
                 search_tokens: list[dict] | None = None) -> tuple[GameState, list[dict]]:
        """heroes: [{hero_id, class_id, position}], monsters: [{group, rank, position}]."""
        q, st = self.quest, self.static
        n = len(heroes)
        if not q.hero_min <= n <= q.hero_max:
            raise RuleError(f"이 퀘스트는 영웅 {q.hero_min}~{q.hero_max}명으로 플레이합니다 (현재 {n}명).")
        r = _Run(GameState())
        r.emit("game_created", f"게임 시작: {q.quest_id}, 영웅 {n}명", quest_id=q.quest_id, hero_count=n)
        used: set[Pos] = set()
        entrance = self.grid.region(q.entrance_region) if q.entrance_region else frozenset()
        seen_h, seen_c = set(), set()
        for h in heroes:
            hd, cd = st.hero(h["hero_id"]), st.hero_class(h["class_id"])
            if cd["archetype"] != hd["archetype"]:
                raise RuleError(f"{hd['name_ko'] or hd['name_en']}의 직업 계열({hd['archetype_ko']})과 맞지 않는 직업입니다.")
            if h["hero_id"] in seen_h or h["class_id"] in seen_c:
                raise RuleError("같은 영웅이나 같은 직업을 두 번 고를 수 없습니다.")
            seen_h.add(h["hero_id"]); seen_c.add(h["class_id"])
            p = _pos(h["position"])
            self._check_free_cell(p, used)
            if entrance and p not in entrance:
                raise RuleError("영웅은 입구 지도조각 위에 시작해야 합니다.")
            used.add(p)
            items = st.class_items(h["class_id"])
            if sum({"one_handed": 1, "two_handed": 2}.get(i.get("hands"), 0) for i in items.values()) > 2:
                raise RuleError("시작 장비의 손 수가 2를 넘습니다.")
            snap = {
                "id": hd["id"], "class_id": cd["id"], "name": hd["name_ko"] or hd["name_en"], "archetype": hd["archetype"],
                "speed": hd["speed"], "max_health": hd["health"], "stamina": hd["stamina"], "defense": list(hd["defense"]),
                "attributes": dict(hd["attributes"]), "equipment": list(items), "position": list(p),
            }
            r.emit("hero_added", f"영웅 배치: {snap['name']} ({cd['name_ko']})", hero=snap)
        counts: dict[tuple[str, str], int] = {}
        per_group: dict[str, int] = {}
        for m in monsters:
            g, rank = m["group"], m["rank"]
            if g not in st.monsters and g not in st.lieutenants:
                raise RuleError(f"알 수 없는 몬스터 무리입니다: {g}")
            p = _pos(m["position"])
            prof = st.monster_profile(g, rank, n)
            # 거대 몬스터: position 은 좌상단 칸, 점유하는 모든 칸이 비어 있고 지도 안이며 구역 안에 있어야 한다
            cells = self._rect(p, prof["footprint"], bool(m.get("rotate")))
            for c in cells:
                self._check_free_cell(c, used)
            region = self.grid.region(q.spawn_regions[g]) if g in q.spawn_regions else frozenset()
            if region and any(c not in region for c in cells):
                raise RuleError(f"{g} 은(는) 점유하는 모든 칸이 지정된 구역({q.spawn_regions[g]}) 안에 있어야 합니다.")
            used.update(cells)
            per_group[g] = per_group.get(g, 0) + 1
            counts[(g, rank)] = counts.get((g, rank), 0) + 1
            mid = f"{g}_{per_group[g]}"
            is_m = mid == mauler
            if is_m:
                if g != q.mauler_group or q.mauler_extra_health_per_hero is None:
                    raise RuleError("마울러로 지정할 수 없는 몬스터입니다.")
                prof["max_health"] += q.mauler_extra_health_per_hero * n
            snap = {"id": mid, "position": list(p), "cells": [list(c) for c in cells], "is_mauler": is_m, **prof}
            r.emit("monster_added", f"몬스터 배치: {prof['name']} ({mid})", monster=snap, mauler=is_m)
        for g in q.required_groups:
            mn, ms = st.group_limit(g, n)
            if (counts.get((g, "minion"), 0), counts.get((g, "master"), 0)) != (mn, ms):
                raise RuleError(f"{g} 의 {n}명 기준 몬스터 무리 구성은 부하 {mn}, 두목 {ms} 입니다.")
        if q.mauler_group and mauler is None:
            raise RuleError("마울러로 쓸 에틴을 오버로드가 골라야 합니다 (mauler 입력).")
        if mauler and r.s.mauler_id != mauler:
            raise RuleError(f"마울러 몬스터를 찾을 수 없습니다: {mauler}")
        for t in search_tokens or []:
            r.emit("search_token_added", "수색 토큰 배치", pos=list(_pos(t["pos"])), unique=bool(t.get("unique")))
        r.emit("round_started", "1라운드 시작: 영웅 턴", round=1)
        return r.s, r.events

    def surge_options(self, state: GameState, attacker_id: str, weapon: str | None = None) -> list[dict]:
        """공격자가 쓸 수 있는 [서지] 능력 목록 (UI 선택지용). 조건은 대상이 정해져야 알 수 있어 weapon 기준 전체를 돌려준다."""
        if attacker_id in state.heroes:
            h = state.heroes[attacker_id]
            item = self.static.class_items(h.class_id).get(weapon) if weapon else None
            abs_ = self._hero_abilities(h, item)
            opts = [a for a in abs_ if a.block["trigger"] == "on_surge"]
            opts.append(Ab(RECOVER_FATIGUE_ID, "[서지]: [피로] 1 회복", RECOVER_FATIGUE))
        else:
            opts = [a for a in self._monster_abilities(state.monsters[attacker_id]) if a.block["trigger"] == "on_surge"]
        return [{"id": a.id, "text": a.text, "cost": a.block.get("cost")} for a in opts]

    # ------------------------------------------------------------ 공통 도우미
    def _check_free_cell(self, p: Pos, used: set[Pos]) -> None:
        if not self.grid.passable(p):
            raise RuleError(f"지도 밖이거나 막힌 칸입니다: {list(p)}")
        if p in used:
            raise RuleError(f"이미 다른 말이 있는 칸입니다: {list(p)}")

    @staticmethod
    def _figures(s: GameState) -> dict[Pos, str]:
        """지도 위 말 (쓰러진 영웅의 토큰은 빈 칸으로 취급)."""
        out = {c: m.id for m in s.monsters.values() for c in occupied(m)}
        out.update({h.position: h.id for h in s.heroes.values() if h.position is not None})
        return out

    @staticmethod
    def _rect(anchor: Pos, dims, rotate: bool = False) -> list[Pos]:
        """좌상단 칸 anchor 에서 시작하는 가로 x 세로 직사각형 칸 목록 (rotate 면 가로·세로 맞바꿈)."""
        w, h = (dims[1], dims[0]) if rotate else (dims[0], dims[1])
        return [(anchor[0] + i, anchor[1] + j) for j in range(h) for i in range(w)]

    @staticmethod
    def _dims(cells: list[Pos]) -> tuple[int, int]:
        xs, ys = [c[0] for c in cells], [c[1] for c in cells]
        return max(xs) - min(xs) + 1, max(ys) - min(ys) + 1

    @staticmethod
    def _need_phase(s: GameState, phase: str) -> None:
        if s.phase != phase:
            raise RuleError("지금은 영웅 턴이 아닙니다." if phase == "hero_turn" else "지금은 오버로드 턴이 아닙니다.")

    @staticmethod
    def _need_active(s: GameState, actor_id: str) -> None:
        if s.active != actor_id:
            raise RuleError(f"지금은 {actor_id} 의 차례가 아닙니다." if s.active else "진행 중인 턴이 없습니다. 먼저 턴을 시작해 주세요.")

    def _actor(self, r: _Run, aid: str):
        if aid in r.s.heroes:
            return r.s.heroes[aid]
        if aid in r.s.monsters:
            return r.s.monsters[aid]
        raise RuleError(f"알 수 없는 행동 주체입니다: {aid}")

    def _need_action(self, r: _Run, actor, action_name: str) -> None:
        """행동 1회를 쓸 수 있는지 확인 (기절·쓰러짐·남은 행동)."""
        s = r.s
        self._need_active(s, actor.id)
        if isinstance(actor, Hero) and actor.knocked_out:
            raise RuleError(f"{actor.name} 은(는) 쓰러져 있어 '일어서기'만 할 수 있습니다.")
        if "stunned" in actor.conditions and action_name != "discard_condition":
            raise RuleError("기절 상태입니다. 먼저 [행동]으로 기절을 버려야 다른 행동을 할 수 있습니다.")
        if s.actions_left < 1:
            raise RuleError("남은 행동이 없습니다.")

    def _spend_action(self, r: _Run, actor, what: str) -> None:
        r.emit("action_spent", f"{actor.name}: {what} (행동 1회 사용)", actor=actor.id, action=what)

    def _name(self, s: GameState, i: str) -> str:
        a = s.heroes.get(i) or s.monsters.get(i)
        return f"{a.name}({i})" if isinstance(a, Monster) else (a.name if a else i)

    # --- 피해/피로/기절 처리 ---
    def _hurt(self, r: _Run, target, n: int, why: str = "") -> None:
        if n <= 0:
            return
        if isinstance(target, Hero):
            n = min(n, target.max_health - target.damage)
            if n <= 0:
                return
            r.emit("damage_changed", f"{target.name}: [체력] {n} 피해{why}", target=target.id, delta=n)
            if target.damage >= target.max_health:
                self._knock_out(r, target)
        else:
            r.emit("damage_changed", f"{self._name(r.s, target.id)}: [체력] {n} 피해{why}", target=target.id, delta=n)
            if target.damage >= target.max_health:
                r.emit("monster_removed", f"{self._name(r.s, target.id)} 쓰러짐(제거)" + (" — 마울러!" if target.is_mauler else ""),
                       monster=target.id, reason="defeated")

    def _suffer_fatigue(self, r: _Run, target, n: int) -> None:
        """강제로 [피로]를 받음. 기력을 넘는 만큼은 피해로 바뀐다(몬스터는 전부 피해)."""
        if n <= 0:
            return
        if isinstance(target, Monster):
            self._hurt(r, target, n, " ([피로]는 피해로 바뀜)")
            return
        f = min(n, target.stamina - target.fatigue)
        if f > 0:
            r.emit("fatigue_changed", f"{target.name}: [피로] {f} 받음", target=target.id, delta=f)
        self._hurt(r, target, n - f, " (기력 초과분)")

    def _pay_fatigue(self, r: _Run, hero: Hero, n: int) -> None:
        if n > 0:
            r.emit("fatigue_changed", f"{hero.name}: [피로] {n} 사용", target=hero.id, delta=n)

    def _knock_out(self, r: _Run, h: Hero) -> None:
        # TODO: 쓰러질 때 오버로드가 카드 1장 뽑기(오버로드 카드 데이터 없음)
        r.emit("hero_knocked_out", f"{h.name} 쓰러짐 (기력·[체력] 한계까지 받고 상태 카드 버림)", hero=h.id)
        if r.s.active == h.id:
            self._end_turn(r, h, forced=True)

    def _add_condition(self, r: _Run, target, cond: str) -> None:
        if cond not in self.static.conditions:
            raise RuleError(f"알 수 없는 상태입니다: {cond}")
        if isinstance(target, Hero) and target.knocked_out:
            return
        if cond not in target.conditions:
            r.emit("condition_added", f"{self._name(r.s, target.id)}: {COND_KO[cond]} 상태", target=target.id, condition=cond)

    def _run_tests(self, r: _Run, actor, tests: dict) -> None:
        """턴/활성화 시작의 상태 시험(질병·중독). 영웅·부관은 시험 결과를 입력받고, 부하/두목 몬스터는 자동 실패."""
        for cid in list(actor.conditions):
            if isinstance(actor, Hero) and actor.knocked_out:
                return
            cd = self.static.conditions[cid]
            if not cd["test_attribute"]:
                continue
            auto_fail = isinstance(actor, Monster) and actor.rank != "lieutenant"
            passed = False if auto_fail else bool(tests[cid])
            r.emit("condition_test", f"{self._name(r.s, actor.id)}: {COND_KO[cid]} 시험 {'통과' if passed else '실패'}"
                   + (" (몬스터는 자동 실패)" if auto_fail else ""), target=actor.id, condition=cid, passed=passed)
            if passed:
                r.emit("condition_removed", f"{COND_KO[cid]} 해제", target=actor.id, condition=cid)
                continue
            suffer = cd["on_fail"]["suffer"]
            if suffer.get("fatigue"):
                self._suffer_fatigue(r, actor, suffer["fatigue"])
            if suffer.get("damage"):
                self._hurt(r, actor, suffer["damage"], f" ({COND_KO[cid]})")
            if actor.id not in r.s.heroes and actor.id not in r.s.monsters:
                return

    def _need_tests(self, actor, tests: dict) -> None:
        if isinstance(actor, Monster) and actor.rank != "lieutenant":
            return
        for cid in actor.conditions:
            if self.static.conditions[cid]["test_attribute"] and cid not in tests:
                attr = self.static.conditions[cid]["test_attribute"]
                raise RuleError(f"{COND_KO[cid]} 시험 결과가 필요합니다: tests.{cid} 에 통과면 true, 실패면 false 를 넣어 주세요 ({attr}).")

    # ------------------------------------------------------------ 영웅 턴
    def _start_turn(self, r: _Run, a: dict) -> None:
        s = r.s
        self._need_phase(s, "hero_turn")
        if s.active:
            raise RuleError("이미 진행 중인 턴이 있습니다. 먼저 턴을 끝내 주세요.")
        h = r.hero(a["hero"])
        if h.id in s.done_heroes:
            raise RuleError(f"{h.name} 은(는) 이번 라운드 턴을 이미 마쳤습니다.")
        tests = a.get("tests") or {}
        if not h.knocked_out:
            self._need_tests(h, tests)
        r.emit("turn_started", f"{h.name} 턴 시작 (행동 2회)", hero=h.id)
        if h.knocked_out:
            return
        self._run_tests(r, h, tests)

    def _end_turn(self, r: _Run, h: Hero, forced: bool = False) -> None:
        s = r.s
        if s.rested and h.fatigue:
            r.emit("fatigue_changed", f"{h.name}: 휴식으로 [피로] 모두 회복", target=h.id, delta=-h.fatigue)
        if "immobilized" in h.conditions:
            r.emit("condition_removed", "이동불가: 턴이 끝나 해제", target=h.id, condition="immobilized")
        r.emit("turn_ended", f"{h.name} 턴 종료" + (" (쓰러져 남은 행동 잃음)" if forced else ""), hero=h.id)
        if len(s.done_heroes) == len(s.heroes):
            # TODO: 오버로드 턴 시작: 오버로드 카드 1장 뽑기 (카드 데이터 없음)
            r.emit("phase_changed", "모든 영웅 턴 끝: 오버로드 턴 시작", phase="overlord_turn")

    def _end_turn_action(self, r: _Run, a: dict) -> None:
        self._need_phase(r.s, "hero_turn")
        h = r.hero(a["hero"])
        self._need_active(r.s, h.id)
        self._end_turn(r, h)

    def _gain_movement(self, r: _Run, a: dict) -> None:
        """추가 이동: [피로] 1개당 이동 점수 1 (기력 한도, 영웅만, 행동 소모 없음)."""
        s = r.s
        self._need_phase(s, "hero_turn")
        h = r.hero(a["actor"])
        self._need_active(s, h.id)
        n = a.get("fatigue", 0)
        if not isinstance(n, int) or n < 1:
            raise RuleError("추가 이동에 쓸 [피로]는 1 이상의 정수여야 합니다.")
        if h.knocked_out or "stunned" in h.conditions:
            raise RuleError("지금은 추가 이동을 할 수 없습니다.")
        if "immobilized" in h.conditions:
            raise RuleError("이동불가 상태에서는 [피로]를 받고 이동 점수를 얻을 수 없습니다.")
        if h.fatigue + n > h.stamina:
            raise RuleError(f"기력({h.stamina})을 넘어 [피로]를 받을 수 없습니다 (현재 [피로] {h.fatigue}).")
        r.emit("fatigue_changed", f"{h.name}: 추가 이동으로 [피로] {n} 받음", target=h.id, delta=n)
        r.emit("movement_gained", f"{h.name}: 이동 점수 +{n}", actor=h.id, points=n)

    def _move(self, r: _Run, a: dict) -> None:
        s = r.s
        actor = self._actor(r, a["actor"])
        is_hero = isinstance(actor, Hero)
        self._need_phase(s, "hero_turn" if is_hero else "overlord_turn")
        self._need_active(s, actor.id)
        if is_hero and actor.knocked_out:
            raise RuleError(f"{actor.name} 은(는) 쓰러져 있어 '일어서기'만 할 수 있습니다.")
        if "stunned" in actor.conditions:
            raise RuleError("기절 상태입니다. 먼저 [행동]으로 기절을 버려야 합니다.")
        if "immobilized" in actor.conditions:
            raise RuleError("이동불가 상태에서는 이동 행동을 할 수 없습니다.")
        new_action = a.get("new_action")
        if new_action is None:
            new_action = s.movement_points == 0
        if new_action and s.actions_left < 1:
            raise RuleError("남은 행동이 없습니다.")
        if not new_action and s.movement_points < 1:
            raise RuleError("남은 이동 점수가 없습니다. new_action 으로 이동 행동을 새로 시작하세요.")
        path = [_pos(p) for p in a.get("path", [])]
        exit_map = bool(a.get("exit_map"))
        if not path and not exit_map:
            raise RuleError("이동 경로가 비어 있습니다.")
        mp = s.movement_points + (actor.speed if new_action else 0)
        figs = self._figures(s)
        large = (not is_hero) and len(actor.cells) > 1
        start = actor.position
        if large:
            # 거대 몬스터: 점유한 칸 중 하나를 골라 한 칸짜리 말처럼 센다 (u1 L1746-1748, ko L984-986)
            if exit_map:
                if actor.group not in self.quest.escape_groups:
                    raise RuleError("이 말은 출구로 지도 밖에 나갈 수 없습니다.")
                raise RuleError("거대 몬스터가 출구로 나가는 규칙은 원문에 없어 지원하지 않습니다 (애매 TODO).")
            if a.get("from_cell") is None:
                raise RuleError("거대 몬스터는 점유한 칸 중 이동을 세기 시작할 칸(from_cell)을 골라야 합니다.")
            start = _pos(a["from_cell"])
            if start not in actor.cells:
                raise RuleError(f"from_cell {list(start)} 은(는) 이 몬스터가 점유한 칸이 아닙니다.")
            if a.get("place") is None:
                raise RuleError("거대 몬스터는 이동을 마치고(잠시 멈출 때도) 놓을 위치(place: 좌상단 칸)를 알려 주세요.")
        cur, cost = start, 0
        for p in path:
            if chebyshev(cur, p) != 1:
                raise RuleError(f"{list(cur)} 에서 {list(p)} 로는 한 칸씩(대각선 포함) 이동해야 합니다.")
            if not self.grid.passable(p):
                raise RuleError(f"{list(p)} 은(는) 지나갈 수 없는 칸입니다.")
            occ = figs.get(p)
            if occ and ((is_hero and occ in s.monsters) or (not is_hero and occ in s.heroes)):
                raise RuleError(f"{list(p)} 에 적 {self._name(s, occ)} 이(가) 있어 지나갈 수 없습니다.")
            c = self.grid.step_cost(p)
            if cost + c > mp:
                raise RuleError(f"이동 점수가 부족합니다 ({list(p)} 진입에 {c} 필요, 남은 {mp - cost}).")
            cost += c
            cur = p
        if path and cur in figs and figs[cur] != actor.id:
            raise RuleError(f"{list(cur)} 에서 이동을 끝낼 수 없습니다 (다른 말이 있음).")
        new_cells: list[Pos] | None = None
        if large:
            # 이동이 끝난(또는 잠시 멈춘) 칸을 포함하도록 다시 키워 놓는다. 방향은 바꿀 수 있다.
            # 지도 밖·장애물·다른 말과 겹치면 그 칸에서 끝낼 수 없다 (u1 L1750-1754, ko L986-990).
            # 물 칸에는 이동 점수 없이 놓을 수 있다 (u1 L2023-2026, ko L1103-1105) → 여기서 step_cost 를 세지 않는다.
            new_cells = self._rect(_pos(a["place"]), self._dims(actor.cells), bool(a.get("rotate")))
            if cur not in new_cells:
                raise RuleError(f"이동이 끝난 칸 {list(cur)} 을(를) 포함하도록 거대 몬스터를 놓아야 합니다.")
            for c in new_cells:
                if not self.grid.passable(c):
                    raise RuleError(f"거대 몬스터를 그 위치에 놓을 수 없습니다: {list(c)} 이(가) 지도 밖이거나 막힌 칸입니다.")
                if figs.get(c) not in (None, actor.id):
                    raise RuleError(f"거대 몬스터를 그 위치에 놓을 수 없습니다: {list(c)} 에 다른 말이 있습니다.")
        if exit_map:
            if is_hero or actor.group not in self.quest.escape_groups:
                raise RuleError("이 말은 출구로 지도 밖에 나갈 수 없습니다.")
            if cur not in self.grid.exit_cells:
                raise RuleError("출구 지도조각의 가장자리 칸에서만 지도 밖으로 나갈 수 있습니다.")
            if cost + 1 > mp:
                raise RuleError("지도 밖으로 나가려면 이동 점수 1이 더 필요합니다.")
        if new_action:
            self._spend_action(r, actor, "이동")
            r.emit("movement_gained", f"{self._name(s, actor.id)}: 이동 점수 +{actor.speed}", actor=actor.id, points=actor.speed)
        if path:
            extra = {}
            if new_cells is not None:
                extra = {"anchor": list(_pos(a["place"])), "cells": [list(c) for c in new_cells], "from_cell": list(start)}
            r.emit("moved", f"{self._name(s, actor.id)}: {list(path[-1])} 로 이동 (점수 {cost})", actor=actor.id,
                   path=[list(p) for p in path], to=list(path[-1]), cost=cost, **extra)
        if exit_map:
            r.emit("movement_gained", "지도 밖으로 나감: 이동 점수 1 사용", actor=actor.id, points=-1)
            r.emit("monster_removed", f"{self._name(s, actor.id)} 출구로 탈출", monster=actor.id, reason="escaped")
            if self.quest.escape_tokens_delta:
                r.emit("overlord_tokens_changed", f"오버로드 피로 토큰 +{self.quest.escape_tokens_delta} (합계 {s.overlord_fatigue_tokens + self.quest.escape_tokens_delta})",
                       delta=self.quest.escape_tokens_delta)

    # --- 공격 ---
    def _hero_abilities(self, h: Hero, item: dict | None) -> list[Ab]:
        out: list[Ab] = []
        if item:
            for i, ab in enumerate(item.get("abilities", [])):
                if ab.get("effects"):
                    out.append(Ab(f"{item['id']}#{i}", ab["text_ko"], ab["effects"]))
        for sid, sk in self.static.class_skills(h.class_id).items():
            b = sk.get("effects")
            if b and b["trigger"] in ("on_surge", "on_attack", "passive", "on_defeat_monster"):
                out.append(Ab(sid, sk["text_ko"], b))
        return out

    @staticmethod
    def _monster_abilities(m: Monster) -> list[Ab]:
        return [Ab(ab["id"], ab["text"], ab["effects"]) for ab in m.abilities if ab.get("effects")]

    def _resolve_pick(self, d: dict, allowed: list[str], pool: list[str], label: str) -> dict:
        """{"die": "blue", "face": 3} -> dice.json 의 눈 값."""
        die, face = d.get("die"), d.get("face")
        if die not in self.static.dice:
            raise RuleError(f"알 수 없는 주사위입니다: {die!r}")
        if not isinstance(face, int) or isinstance(face, bool) or not 1 <= face <= 6:
            raise RuleError(f"주사위 눈 번호는 1~6 이어야 합니다: {face!r}")
        if die not in allowed:
            raise RuleError(f"{label}에 쓸 수 없는 주사위입니다: {self.static.dice[die]['token']}")
        if die not in pool:
            raise RuleError(f"{label}에 없는 주사위입니다: {self.static.dice[die]['token']}")
        f = self.static.dice[die]["faces"][face - 1]
        out = {k: f.get(k, 0) for k in ("damage", "range", "surge", "shield")}
        if f.get("miss"):
            out["miss"] = True
        return out

    def _dice(self, raw: Any, pool: list[str], label: str, role: str) -> list[dict]:
        """주사위 결과 입력. 눈 선택 {"die": "blue", "face": 3} 또는 값 직접 입력 {damage, range, surge} / {miss: true} / 방어는 {shield: n}.
        목록은 전부 눈 선택이거나 전부 직접 입력이어야 한다."""
        expected = len(pool)
        if not isinstance(raw, list) or len(raw) != expected:
            got = len(raw) if isinstance(raw, list) else 0
            raise RuleError(f"{label} 주사위 {expected}개의 결과가 필요합니다 (받은 개수 {got}).")
        kinds = {"attack": ("attack", "power"), "defense": ("defense",), "recover": ("power",)}[role]
        allowed = [c for c, v in self.static.dice.items() if set(v["kinds"]) & set(kinds)]
        picks = [isinstance(d, dict) and "die" in d for d in raw]
        if any(picks) and not all(picks):
            raise RuleError(f"{label} 주사위는 눈 선택(die/face)과 값 직접 입력을 섞을 수 없습니다.")
        if all(picks) and picks:
            colors = [d["die"] for d in raw]
            for c in colors:
                if c not in self.static.dice:
                    raise RuleError(f"알 수 없는 주사위입니다: {c!r}")
            if sorted(colors) != sorted(pool):
                need = ", ".join(self.static.dice[c]["token"] for c in pool) or "없음"
                got = ", ".join(self.static.dice[c]["token"] for c in colors) or "없음"
                raise RuleError(f"{label} 주사위 구성이 다릅니다 (필요: {need} / 입력: {got}).")
            return [self._resolve_pick(d, allowed, pool, label) for d in raw]
        out = []
        for d in raw:
            if isinstance(d, int) and not isinstance(d, bool):
                d = {"shield": d}
            if not isinstance(d, dict):
                raise RuleError(f"{label} 주사위 결과 형식이 잘못되었습니다: {d!r}")
            for k in ("damage", "range", "surge", "shield"):
                v = d.get(k, 0)
                if not isinstance(v, int) or isinstance(v, bool) or v < 0:
                    raise RuleError(f"{label} 주사위의 {k} 값은 0 이상의 정수여야 합니다.")
            out.append(d)
        return out

    def _attack(self, r: _Run, a: dict) -> None:
        s = r.s
        att = self._actor(r, a["actor"])
        is_hero = isinstance(att, Hero)
        self._need_phase(s, "hero_turn" if is_hero else "overlord_turn")
        self._need_action(r, att, "attack")
        if not is_hero and s.attacked:
            raise RuleError("몬스터는 한 번 활성화에서 공격 행동을 한 번만 할 수 있습니다.")
        # 대상
        tid = a.get("target")
        if is_hero:
            tgt = r.monster(tid)
        else:
            if tid not in s.heroes:
                raise RuleError(f"알 수 없는 영웅입니다: {tid}")
            tgt = s.heroes[tid]
            if tgt.knocked_out:
                raise RuleError("쓰러진 영웅은 몬스터의 공격 대상이 될 수 없습니다.")
        # 무기·능력
        item = None
        skill = None
        if is_hero:
            if a.get("skill_id"):
                skill = self.static.class_skills(att.class_id).get(a["skill_id"])
                b = skill and skill.get("effects")
                if not b or b["trigger"] != "action" or not any(e["type"] == "attack" for e in b["apply"]):
                    raise RuleError("공격을 하는 [행동] 기술이 아닙니다.")
            wid = a.get("weapon")
            if wid:
                item = self.static.class_items(att.class_id).get(wid)
                if item is None or wid not in att.equipment:
                    raise RuleError("장착하지 않은 장비입니다.")
                if item.get("attack_type") not in ("melee", "ranged"):
                    raise RuleError("무기가 아닌 장비로는 공격할 수 없습니다.")
            attack_type = item["attack_type"] if item else "melee"
            atk_dice_colors = item["attack"] if item else ["blue"]
            abilities = self._hero_abilities(att, item)
            facts = {"target_adjacent": False, "weapon_type": item["type"] if item else None,
                     "weapon_traits": item.get("traits", []) if item else [], "weapon_attack_type": attack_type}
            hands_note = "맨손" if not item else item["name_ko"]
        else:
            attack_type, atk_dice_colors = att.attack_type, att.attack
            abilities = self._monster_abilities(att)
            facts = {"target_adjacent": False, "weapon_type": None, "weapon_traits": [], "weapon_attack_type": attack_type}
            hands_note = "몬스터 공격"
        # 거대 몬스터: 공격자·대상이 점유한 어느 칸에서든 잰다. 대상 칸은 선언해야 한다 (u1 L1263-1270, ko L672-678)
        tcs = occupied(tgt)
        if a.get("target_cell") is not None:
            tcell = _pos(a["target_cell"])
            if tcell not in tcs:
                raise RuleError(f"선언한 칸 {list(tcell)} 에 대상이 없습니다.")
            tcs = [tcell]
        pairs = sorted(((self.grid.distance(ac, tc), ac, tc) for ac in occupied(att) for tc in tcs))
        dist = pairs[0][0]
        facts["target_adjacent"] = dist <= 1
        # 자동 적용 효과(passive/on_attack)
        ctx = AttackCtx()
        for ab in abilities:
            if ab.block["trigger"] in ("passive", "on_attack") and check_condition(ab.block["condition"], facts):
                resolve_block(ab.block, ctx)
        skill_cost = 0
        if skill:
            sb = skill["effects"]
            resolve_block(sb, ctx)
            skill_cost = (sb.get("cost") or {}).get("fatigue", 0)
            if ctx.attack_type_required != attack_type:
                raise RuleError(f"이 기술은 {'근접' if ctx.attack_type_required == 'melee' else '원거리'} 무기가 필요합니다.")
            if att.fatigue + skill_cost > att.stamina:
                raise RuleError("기력이 부족해 이 기술을 쓸 수 없습니다.")
        # 대상 합법성
        reach = ctx.reach
        if attack_type == "melee" and not (dist <= 1 or (reach and dist <= 2)):
            raise RuleError("근접 공격은 인접한 대상에게만 할 수 있습니다." + (" (뻗기는 2칸까지)" if reach else ""))
        cand = [x for x in pairs if attack_type != "melee" or x[0] <= (2 if reach else 1)]
        figs_now = self._figures(s)
        own = set(occupied(att))
        chosen_pair = None
        for d_, ac, tc in cand:
            if d_ <= 1:
                chosen_pair = (d_, ac, tc)
                break
            los = a.get("line_of_sight")
            if los is None:
                # 막힌 칸 = 피겨가 있는 칸 (u1 L1292-1296). 공격자 자신의 칸은 제외 (거대 몬스터 자기 칸 — 애매)
                blockers = [p for p in figs_now if p not in own and p != tc]
                los = self.grid.line_of_sight(ac, tc, blockers)
            if los:
                chosen_pair = (d_, ac, tc)
                break
        if chosen_pair is None:
            raise RuleError("대상이 시야선에 들어오지 않습니다.")
        dist, _ac, tcell = chosen_pair
        dice = self._dice(a.get("dice"), list(atk_dice_colors), "공격", "attack")
        defense = self._dice(a.get("defense"), list(tgt.defense), "방어", "defense")
        # 서지 선택(플레이어 입력)
        miss = any(d.get("miss") for d in dice)
        d_dmg, d_rng, d_sur = (sum(d.get(k, 0) for d in dice) for k in ("damage", "range", "surge"))
        chosen = list(a.get("surges") or [])
        spent = 0
        extra_fatigue = skill_cost
        if not miss:
            avail = {ab.id: ab for ab in abilities if ab.block["trigger"] == "on_surge" and check_condition(ab.block["condition"], facts)}
            if is_hero:
                avail[RECOVER_FATIGUE_ID] = Ab(RECOVER_FATIGUE_ID, "[서지]: [피로] 1 회복", RECOVER_FATIGUE)
            if len(set(chosen)) != len(chosen):
                raise RuleError("같은 [서지] 능력은 한 공격에 한 번만 쓸 수 있습니다.")
            for sid in chosen:
                if sid not in avail:
                    raise RuleError(f"사용할 수 없는 [서지] 능력입니다: {sid}")
                c = avail[sid].block.get("cost") or {}
                spent += c.get("surge", 1)
                extra_fatigue += c.get("fatigue", 0)
            if spent > d_sur:
                raise RuleError(f"[서지]가 부족합니다 (나온 {d_sur}개, 선택한 능력에 {spent}개 필요).")
            if is_hero and att.fatigue + extra_fatigue > att.stamina:
                raise RuleError("기력이 부족해 선택한 [서지] 능력의 [피로]를 낼 수 없습니다.")
            for sid in chosen:
                resolve_block(avail[sid].block, ctx)
        total_dmg, total_rng = d_dmg + ctx.damage, d_rng + ctx.range
        reason = None
        if miss:
            reason = "공격 주사위에 X"
        elif attack_type == "ranged" and dist > total_rng:
            reason = f"사거리 부족 (필요 {dist}, 나온 {total_rng})"
        # 방어
        dctx = AttackCtx()
        use = list(a.get("defense_use") or [])
        if use:
            if not isinstance(tgt, Hero):
                raise RuleError("방어 장비는 영웅만 쓸 수 있습니다.")
            items = self.static.class_items(tgt.class_id)
            for iid in use:
                it = items.get(iid)
                b = it and it.get("effects")
                if not b or b["trigger"] != "on_defend" or iid not in tgt.equipment:
                    raise RuleError(f"방어에 쓸 수 없는 장비입니다: {iid}")
                if iid in tgt.exhausted:
                    raise RuleError(f"{it['name_ko']} 은(는) 이미 눕혀져 있습니다.")
                resolve_block(b, dctx)
        shields = sum(d.get("shield", 0) for d in defense) + dctx.defense_bonus
        eff_def = max(0, shields - (0 if reason else ctx.pierce))
        net = 0 if reason else max(0, total_dmg - eff_def)
        # 폭발: 대상 칸에 인접한 칸의 모든 말(아군 포함)이 같은 공격 결과를 받고 방어는 따로 굴린다. 한 말은 한 번만 (u1 L1431-1437)
        # 공격자 자신은 제외한다 (원문에 명시 없음 — 애매). 폭발 피해자의 방어 장비 사용은 아직 지원하지 않음.
        blast_hits: list[tuple[Any, int]] = []
        if ctx.blast and not reason:
            seen = {tgt.id, att.id}
            vids = []
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    fid = figs_now.get((tcell[0] + dx, tcell[1] + dy))
                    if fid and fid not in seen:
                        seen.add(fid)
                        vids.append(fid)
            bd = a.get("blast_defense") or {}
            for fid in sorted(vids):
                v = s.heroes.get(fid) or s.monsters.get(fid)
                if fid not in bd:
                    raise RuleError(f"폭발에 맞는 {self._name(s, fid)} 의 방어 주사위 결과(blast_defense.{fid})가 필요합니다.")
                vdef = self._dice(bd[fid], list(v.defense), f"폭발 방어({self._name(s, fid)})", "defense")
                vsh = sum(d.get("shield", 0) for d in vdef)
                blast_hits.append((v, max(0, total_dmg - max(0, vsh - ctx.pierce))))
        # ---- 여기부터 상태 반영 ----
        self._spend_action(r, att, "기술 공격" if skill else "공격")
        if not is_hero:
            r.emit("monster_attack_declared", "몬스터 공격 선언", actor=att.id)
        if is_hero:
            self._pay_fatigue(r, att, extra_fatigue)
        for iid in use:
            r.emit("item_exhausted", f"{tgt.name}: {iid} 눕힘", hero=tgt.id, item=iid)
        summary = (f"{self._name(s, att.id)}이(가) {self._name(s, tgt.id)}을(를) 공격({hands_note}): "
                   + (f"빗나감 — {reason}" if reason else f"공격 {total_dmg}, 방어 {shields}, 관통 {ctx.pierce} → 피해 {net}"))
        r.emit("attack_resolved", summary, attacker=att.id, target=tgt.id, miss=bool(reason), reason=reason, damage_rolled=d_dmg,
               damage_total=total_dmg, range_total=total_rng, distance=dist, target_cell=list(tcell), shields=shields, pierce=ctx.pierce, net=net,
               surges_spent=chosen, manual=ctx.manual)
        if reason:
            return
        if is_hero and ctx.recover_fatigue_self:
            n = min(ctx.recover_fatigue_self, att.fatigue)
            if n:
                r.emit("fatigue_changed", f"{att.name}: [서지]로 [피로] {n} 회복", target=att.id, delta=-n)
        self._suffer_fatigue(r, att, ctx.suffer_fatigue_self)
        was_monster = isinstance(tgt, Monster)
        self._hurt(r, tgt, net)
        alive = (tgt.id in s.monsters) if was_monster else not tgt.knocked_out
        if net >= 1 and alive:
            for c in ctx.conditions:
                self._add_condition(r, tgt, c)
        for v, vnet in blast_hits:
            r.emit("blast_hit", f"폭발: {self._name(s, v.id)} 에게 피해 {vnet}", attacker=att.id, victim=v.id, net=vnet, cell=list(tcell))
            was_m = isinstance(v, Monster)
            self._hurt(r, v, vnet, " (폭발)")
            v_alive = (v.id in s.monsters) if was_m else not v.knocked_out
            if vnet >= 1 and v_alive:
                for c in ctx.conditions:
                    self._add_condition(r, v, c)
        if is_hero and was_monster and tgt.id not in s.monsters and not att.knocked_out:
            dc = AttackCtx()
            for ab in abilities:
                if ab.block["trigger"] == "on_defeat_monster" and check_condition(ab.block["condition"], facts):
                    resolve_block(ab.block, dc)
            heal = min(dc.heal_self, att.damage)
            if heal:
                r.emit("damage_changed", f"{att.name}: 몬스터를 쓰러뜨려 [체력] {heal} 회복", target=att.id, delta=-heal)

    # --- 그 밖의 영웅 행동 ---
    def _rest(self, r: _Run, a: dict) -> None:
        self._need_phase(r.s, "hero_turn")
        h = r.hero(a["hero"])
        self._need_action(r, h, "rest")
        self._spend_action(r, h, "휴식")
        r.emit("rest_declared", f"{h.name}: 턴이 끝날 때 [피로]를 모두 회복", hero=h.id)

    def _search(self, r: _Run, a: dict) -> None:
        s = r.s
        self._need_phase(s, "hero_turn")
        h = r.hero(a["hero"])
        self._need_action(r, h, "search")
        p = _pos(a["pos"])
        tok = next((t for t in s.search_tokens if tuple(t["pos"]) == p), None)
        if tok is None:
            raise RuleError("그 칸에 수색 토큰이 없습니다.")
        if chebyshev(h.position, p) > 1:
            raise RuleError("수색 토큰이 있는 칸이거나 그 칸에 인접해야 수색할 수 있습니다.")
        self._spend_action(r, h, "수색")
        r.emit("search_token_removed", f"{h.name}: 수색 토큰 공개" + (" (고유 토큰: 퀘스트북 확인)" if tok["unique"] else " (수색 카드 1장: 카드 데이터 없음, TODO)"),
               pos=list(p), hero=h.id, unique=tok["unique"])

    def _recovery(self, r: _Run, h: Hero, dice: Any) -> None:
        d = self._dice(dice, ["red", "red"], "빨간 파워", "recover")
        heal = min(sum(x.get("damage", 0) for x in d), h.damage)
        fat = min(sum(x.get("surge", 0) for x in d), h.fatigue)
        if heal:
            r.emit("damage_changed", f"{h.name}: [체력] {heal} 회복", target=h.id, delta=-heal)
        if fat:
            r.emit("fatigue_changed", f"{h.name}: [피로] {fat} 회복", target=h.id, delta=-fat)

    def _place_standing(self, r: _Run, h: Hero, a: dict) -> Pos:
        figs = self._figures(r.s)
        tp = h.token_pos
        if tp not in figs:
            return tp
        if "position" not in a:
            raise RuleError("영웅 토큰 칸에 다른 말이 있습니다. 가장 가까운 빈 칸 중 하나를 position 으로 골라 주세요.")
        p = _pos(a["position"])
        if not self.grid.passable(p) or p in figs:
            raise RuleError("그 칸에는 일어설 수 없습니다 (막혔거나 다른 말이 있음).")
        if chebyshev(tp, p) > 3:   # TODO: '가장 가까운 빈 칸' 엄밀 검증
            raise RuleError("영웅 토큰에서 너무 먼 칸입니다.")
        return p

    def _stand_up(self, r: _Run, a: dict) -> None:
        s = r.s
        self._need_phase(s, "hero_turn")
        h = r.hero(a["hero"])
        self._need_active(s, h.id)
        if not h.knocked_out:
            raise RuleError("쓰러진 영웅만 일어서기를 할 수 있습니다.")
        pos = self._place_standing(r, h, a)
        self._recovery(r, h, a.get("dice"))
        r.emit("hero_stood_up", f"{h.name} 일어섬 (턴 종료)", hero=h.id, position=list(pos))
        self._end_turn(r, h)

    def _revive(self, r: _Run, a: dict) -> None:
        s = r.s
        self._need_phase(s, "hero_turn")
        h = r.hero(a["hero"])
        self._need_action(r, h, "revive")
        t = r.hero(a["target"])
        if not t.knocked_out:
            raise RuleError("쓰러진 영웅만 일으킬 수 있습니다.")
        if chebyshev(h.position, t.token_pos) > 1:
            raise RuleError("쓰러진 영웅의 토큰이 인접한 칸에 있어야 합니다.")
        pos = self._place_standing(r, t, a)
        self._spend_action(r, h, "영웅 일으키기")
        self._recovery(r, t, a.get("dice"))
        r.emit("hero_stood_up", f"{h.name}이(가) {t.name}을(를) 일으켜 세움", hero=t.id, position=list(pos))

    def _discard_condition(self, r: _Run, a: dict) -> None:
        """기절을 [행동]으로 버림 (영웅·몬스터)."""
        s = r.s
        actor = self._actor(r, a["actor"])
        self._need_phase(s, "hero_turn" if isinstance(actor, Hero) else "overlord_turn")
        self._need_action(r, actor, "discard_condition")
        if a.get("condition", "stunned") != "stunned" or "stunned" not in actor.conditions:
            raise RuleError("[행동]으로 버릴 수 있는 상태는 기절뿐입니다.")
        self._spend_action(r, actor, "기절 버리기")
        r.emit("condition_removed", f"{self._name(s, actor.id)}: 기절 해제", target=actor.id, condition="stunned")

    def _use_skill(self, r: _Run, a: dict) -> None:
        """[행동] 기술 사용. 공격 기술은 attack 행동의 skill_id 로. 나머지는 [피로]만 내고 효과는 수동(TODO)."""
        self._need_phase(r.s, "hero_turn")
        h = r.hero(a["hero"])
        self._need_action(r, h, "use_skill")
        sk = self.static.class_skills(h.class_id).get(a.get("skill_id"))
        b = sk and sk.get("effects")
        if not b or b["trigger"] != "action":
            raise RuleError("[행동]으로 쓰는 기술이 아닙니다.")
        if any(e["type"] == "attack" for e in b["apply"]):
            raise RuleError("공격 기술은 attack 행동의 skill_id 로 사용하세요.")
        cost = (b.get("cost") or {}).get("fatigue", 0)
        if h.fatigue + cost > h.stamina:
            raise RuleError("기력이 부족해 이 기술을 쓸 수 없습니다.")
        self._spend_action(r, h, f"기술 {sk['name_ko']}")
        self._pay_fatigue(r, h, cost)
        manual = [e["params"].get("text_ko") or e["params"]["todo"] for e in b["apply"] if e["type"] == "custom"]
        r.emit("skill_used", f"{h.name}: {sk['name_ko']} 사용 — 효과는 아직 자동 처리하지 않습니다(TODO), 수동으로 반영하세요.",
               hero=h.id, skill=sk["id"], manual=manual)

    # ------------------------------------------------------------ 오버로드 턴
    def _activate_monster(self, r: _Run, a: dict) -> None:
        s = r.s
        self._need_phase(s, "overlord_turn")
        if s.active:
            raise RuleError("활성화 중인 몬스터가 있습니다. 먼저 end_activation 을 하세요.")
        m = r.monster(a["monster"])
        if m.id in s.activated:
            raise RuleError("이 몬스터는 이번 턴에 이미 활성화했습니다.")
        if s.current_group and m.group != s.current_group and any(
                x.group == s.current_group and x.id not in s.activated for x in s.monsters.values()):
            raise RuleError("같은 무리의 몬스터를 모두 활성화한 뒤 다음 무리로 넘어가야 합니다.")
        tests = a.get("tests") or {}
        self._need_tests(m, tests)
        r.emit("monster_activation_started", f"{self._name(s, m.id)} 활성화 (행동 2회, 공격은 1회)", monster=m.id, group=m.group)
        self._run_tests(r, m, tests)

    def _end_activation(self, r: _Run, a: dict) -> None:
        s = r.s
        self._need_phase(s, "overlord_turn")
        self._need_active(s, a["monster"])
        m = r.monster(a["monster"])
        if "immobilized" in m.conditions:
            r.emit("condition_removed", "이동불가: 활성화가 끝나 해제", target=m.id, condition="immobilized")
        r.emit("monster_activation_ended", f"{self._name(s, m.id)} 활성화 종료", monster=m.id)

    def _end_overlord_turn(self, r: _Run, a: dict) -> None:
        s = r.s
        self._need_phase(s, "overlord_turn")
        if s.active:
            raise RuleError("활성화 중인 몬스터가 있습니다. 먼저 end_activation 을 하세요.")
        left = [m for m in s.monsters.values() if m.id not in s.activated]
        if left:
            raise RuleError(f"아직 활성화하지 않은 몬스터가 {len(left)}마리 있습니다 (모든 몬스터 무리를 활성화해야 합니다).")
        rein = a.get("reinforcement")
        if rein:
            self._reinforce(r, rein)
        n = s.round + 1
        r.emit("round_started", f"{n}라운드 시작: 영웅 턴", round=n)

    def _reinforce(self, r: _Run, rein: dict) -> None:
        q, s = self.quest, r.s
        if not q.reinforce_group:
            raise RuleError("이 퀘스트에는 지원군 규칙이 없습니다.")
        if rein.get("group") != q.reinforce_group:
            raise RuleError(f"지원군은 {q.reinforce_group} 만 놓을 수 있습니다.")
        rank = rein.get("rank")
        if rank not in ("minion", "master"):
            raise RuleError("지원군 등급(rank)은 minion 또는 master 로 골라 주세요.")
        p = _pos(rein["position"])
        prof = self.static.monster_profile(q.reinforce_group, rank, s.hero_count)
        cells = self._rect(p, prof["footprint"], bool(rein.get("rotate")))
        region = self.grid.region(q.reinforce_region) if q.reinforce_region else frozenset()
        if region and any(c not in region for c in cells):
            raise RuleError(f"지원군은 {q.reinforce_region} 구역에 놓아야 합니다. (구역이 가득 차면 가까운 빈 칸 규칙은 TODO)")
        figs_r = self._figures(s)
        if any(not self.grid.passable(c) or c in figs_r for c in cells):
            raise RuleError("그 칸에는 지원군을 놓을 수 없습니다.")
        mn, ms = self.static.group_limit(q.reinforce_group, s.hero_count)
        have = sum(1 for m in s.monsters.values() if m.group == q.reinforce_group and m.rank == rank)
        if have >= (mn if rank == "minion" else ms):
            raise RuleError("몬스터 무리 제한을 넘어 지원군을 놓을 수 없습니다.")
        idx = 1 + sum(1 for e in s.log if e["type"] == "monster_added" and e["data"]["monster"]["group"] == q.reinforce_group)
        mid = f"{q.reinforce_group}_{idx}"
        r.emit("monster_added", f"지원군: {prof['name']} ({mid})",
               monster={"id": mid, "position": list(p), "cells": [list(c) for c in cells], "is_mauler": False, **prof}, mauler=False)

    # ------------------------------------------------------------ 승패
    def _check_victory(self, r: _Run) -> None:
        s, q = r.s, self.quest
        if s.phase == "ended":
            return
        if s.mauler_id and s.mauler_id not in s.monsters:
            r.emit("game_over", "마울러 패배: 영웅 승리!", winner="heroes", reason="mauler_defeated")
        elif q.overlord_tokens_to_win is not None and s.overlord_fatigue_tokens >= q.overlord_tokens_to_win:
            r.emit("game_over", f"오버로드 피로 토큰 {s.overlord_fatigue_tokens}개: 오버로드 승리!", winner="overlord", reason="overlord_tokens")
        # TODO: 영웅 전원 쓰러짐 — 원문 없음(확인 필요), 현재는 판정하지 않음
