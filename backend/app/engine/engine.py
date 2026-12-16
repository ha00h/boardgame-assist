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
        self.action: dict = {}              # 지금 처리 중인 행동 (덱 섞기 입력 reshuffle 등을 읽음)
        self.in_pain = False                # 고통의 말: 추가 [피로]가 다시 고통의 말을 부르지 않게 하는 보호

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
    def __init__(self, static: StaticData, grid: GridMap, quest: QuestRules | None = None, quest_id: str = "first_blood",
                 ko_draw_policy: Any = None):
        """ko_draw_policy: 영웅이 쓰러질 때 오버로드가 카드를 뽑을지 정하는 훅 (view dict -> bool). 행동 입력 ko_draw 가 없을 때만 부름.
        결정은 이벤트(overlord_ko_draw_decided)로 남아서 재생은 훅 없이도 같다. app/policy.py 참고."""
        self.static, self.grid = static, grid
        self.ko_draw_policy = ko_draw_policy
        self.quest = quest or QuestRules.from_json(static.quests[quest_id])
        self._handlers = {
            "start_turn": self._start_turn, "move": self._move, "gain_movement": self._gain_movement,
            "attack": self._attack, "rest": self._rest, "search": self._search, "stand_up": self._stand_up,
            "revive": self._revive, "discard_condition": self._discard_condition, "use_skill": self._use_skill,
            "end_turn": self._end_turn_action, "activate_monster": self._activate_monster,
            "end_activation": self._end_activation, "end_overlord_turn": self._end_overlord_turn,
            "play_overlord_card": self._play_overlord_card, "use_search_card": self._use_search_card,
            "attribute_test": self._attribute_test_action,
            "equip": self._equip, "unequip": self._unequip, "use_heroic_feat": self._use_heroic_feat,
            "control_hero": self._control_hero, "end_control": self._end_control,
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
        r.action = action
        if state.control_active and action.get("type") not in ("move", "attack", "end_control"):
            who = action.get("actor") or action.get("hero")
            if who == state.active or (who is None and action.get("type") in ("activate_monster",) and False):
                raise RuleError(f"조종당하는 영웅은 이동과 장착한 무기로 하는 기본 공격만 할 수 있습니다 ({action.get('type')} 불가) — 기술·영웅 위업·장비 능력·포션·[피로]·수색·기타 특수 행동 불가.")
        h(r, action)
        self._check_victory(r)
        return r.s, r.events

    @staticmethod
    def replay(events: list[dict]) -> GameState:
        return _replay(events)

    def new_game(self, heroes: list[dict], monsters: list[dict], mauler: str | None = None,
                 search_tokens: list[dict] | None = None, overlord_deck: list[str] | None = None,
                 search_deck: list[str] | None = None, shop_deck: list[str] | None = None) -> tuple[GameState, list[dict]]:
        """heroes: [{hero_id, class_id, position}], monsters: [{group, rank, position}].
        overlord_deck / search_deck: 이미 섞인 카드 인스턴스 id 목록(맨 앞이 맨 위). 엔진은 난수를 쓰지 않으므로 순서는 입력이다
        (섞기는 app/decks.py 의 seed 도우미 등). None 이면 그 덱 기능은 꺼짐(카드 없이 진행)."""
        q, st = self.quest, self.static
        n = len(heroes)
        if not q.hero_min <= n <= q.hero_max:
            raise RuleError(f"이 퀘스트는 영웅 {q.hero_min}~{q.hero_max}명으로 플레이합니다 (현재 {n}명).")
        r = _Run(GameState())
        quest_title = getattr(q, "name_ko", None) or {"first_blood": "첫 피"}.get(q.quest_id, "모험")
        r.emit("game_created", f"게임 시작: {quest_title}, 영웅 {n}명", quest_id=q.quest_id, hero_count=n)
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
                "base_speed": hd["speed"], "base_max_health": hd["health"], "base_stamina": hd["stamina"], "base_defense": list(hd["defense"]),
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
            r.emit("monster_added", f"몬스터 배치: {prof['name']}", monster=snap, mauler=is_m)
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
        if search_deck is not None:
            if sorted(search_deck) != sorted(st.search_deck_ids()):
                raise RuleError("수색 덱은 수색 카드 12장 전부를 섞은 순서여야 합니다 (u1.txt L627-628).")
            r.emit("search_deck_created", "수색 덱 준비 (12장)", deck=list(search_deck))
        if shop_deck is not None:      # 상점(1막) 덱: 전부일 필요는 없음(이미 산 카드는 빠짐). 중복 없는 부분 집합, 맨 앞이 맨 위
            allowed = st.shop_deck_ids()
            if len(set(shop_deck)) != len(shop_deck) or any(c not in allowed for c in shop_deck):
                raise RuleError("상점 덱은 1막 상점 카드 20장 중 중복 없이 고른 카드 인스턴스 id 여야 합니다.")
            r.emit("shop_deck_created", f"상점(1막) 덱 준비 ({len(shop_deck)}장)", deck=list(shop_deck))
        if overlord_deck is not None:
            if sorted(overlord_deck) != sorted(st.overlord_deck_ids()):
                raise RuleError("오버로드 덱은 기본 오버로드 카드 15장 전부를 섞은 순서여야 합니다 (u1.txt L526-527, ko_rules L233-234).")
            r.emit("overlord_deck_created", "오버로드 덱 준비 (기본 카드 15장)", deck=list(overlord_deck))
            for _ in range(n):     # 오버로드 준비 4단계: 영웅 수만큼 뽑음 (u1.txt L528-529, ko_rules L240-241)
                self._draw_overlord(r, "게임 준비")
        r.emit("round_started", "1라운드 시작: 영웅 턴", round=1)
        return r.s, r.events

    def surge_options(self, state: GameState, attacker_id: str, weapon: str | None = None) -> list[dict]:
        """공격자가 쓸 수 있는 [서지] 능력 목록 (UI 선택지용). 조건은 대상이 정해져야 알 수 있어 weapon 기준 전체를 돌려준다."""
        if attacker_id in state.heroes:
            h = state.heroes[attacker_id]
            item = self._item(h, weapon) if weapon else None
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

    def _need_action(self, r: _Run, actor, action_name: str, bonus: bool = False) -> None:
        """행동 1회를 쓸 수 있는지 확인 (기절·쓰러짐·남은 행동)."""
        s = r.s
        self._need_active(s, actor.id)
        if isinstance(actor, Hero) and actor.knocked_out:
            raise RuleError(f"{actor.name} 은(는) 쓰러져 있어 '일어서기'만 할 수 있습니다.")
        if "stunned" in actor.conditions and action_name != "discard_condition":
            raise RuleError("기절 상태입니다. 먼저 [행동]으로 기절을 버려야 다른 행동을 할 수 있습니다.")
        if s.actions_left < 1 and not bonus:
            raise RuleError("남은 행동이 없습니다.")

    def _spend_action(self, r: _Run, actor, what: str, bonus_kind: str | None = None) -> None:
        if bonus_kind:    # 오버로드 카드로 얻은 추가 행동 (질주: 이동, 광분: 공격)
            r.emit("bonus_action_spent", f"{self._name(r.s, actor.id)}: {what} (추가 행동 사용)", actor=actor.id, kind=bonus_kind, action=what)
            return
        r.emit("action_spent", f"{actor.name}: {what} (행동 1회 사용)", actor=actor.id, action=what)

    def _name(self, s: GameState, i: str) -> str:
        a = s.heroes.get(i) or s.monsters.get(i)
        return a.name if a else i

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
            elif r.s.pain_word and not r.in_pain:
                # 고통의 말: [체력]을 받을 때마다 추가로 [피로] 1. 그 [피로]가 넘쳐 바뀐 피해는 다시 부르지 않음(애매)
                r.in_pain = True
                try:
                    self._suffer_fatigue(r, target, 1)
                finally:
                    r.in_pain = False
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
        r.emit("hero_knocked_out", f"{h.name} 쓰러짐 (기력·[체력] 한계까지 받고 상태 카드 버림)", hero=h.id)
        self._ko_draw(r, h)
        if r.s.active == h.id:
            if r.s.control_active:         # 조종 중이던 영웅이 쓰러지면 조종이 끝남
                r.emit("hero_control_ended", f"{h.name} 쓰러져 조종 종료", hero=h.id, forced=True)
            else:
                self._end_turn(r, h, forced=True)

    def _ko_view(self, s: GameState, h: Hero) -> dict:
        return {"hero": h.id, "hand_size": len(s.overlord_hand), "deck_size": len(s.overlord_deck), "discard_size": len(s.overlord_discard),
                "heroes_total": len(s.heroes), "heroes_knocked_out": sum(1 for x in s.heroes.values() if x.knocked_out), "round": s.round}

    def _ko_draw(self, r: _Run, h: Hero) -> None:
        """영웅이 쓰러질 때 오버로드 카드 뽑기는 선택 (영어 룰북 'may', u1.txt L1565-1566; 한글 룰북 ko_rules L872 는 '받는다'로 필수처럼 읽힘 — 영어를 따름).
        결정: 행동 입력 ko_draw(true/false) > 엔진 훅(ko_draw_policy) > 입력도 훅도 없으면 안 뽑음. 한 행동에서 여러 영웅이 쓰러져도 같은 결정을 쓴다."""
        s = r.s
        if not s.overlord_on:
            return
        flag, src = r.action.get("ko_draw"), "input"
        if flag is None:
            if self.ko_draw_policy is not None:
                flag, src = bool(self.ko_draw_policy(self._ko_view(s, h))), "policy"
            else:
                flag, src = False, "no_decision"
        elif not isinstance(flag, bool):
            raise RuleError("ko_draw 는 true/false 여야 합니다.")
        r.emit("overlord_ko_draw_decided", f"{h.name} 쓰러짐: 오버로드 카드 뽑기 {'함' if flag else '안 함'} ({ {'input': '입력', 'policy': '훅 판단', 'no_decision': '결정 없음'}[src] })",
               hero=h.id, draw=flag, source=src)
        if flag:
            self._draw_overlord(r, "영웅 쓰러짐")

    def _add_condition(self, r: _Run, target, cond: str) -> None:
        if cond not in self.static.conditions:
            raise RuleError(f"알 수 없는 상태입니다: {cond}")
        if isinstance(target, Hero) and target.knocked_out:
            return
        if cond not in target.conditions:
            r.emit("condition_added", f"{self._name(r.s, target.id)}: {COND_KO[cond]} 상태", target=target.id, condition=cond)

    def _run_tests(self, r: _Run, actor, tests: dict, lucky: Any = None) -> None:
        """턴/활성화 시작의 상태 시험(질병·중독). 영웅·부관은 시험 결과를 입력받고, 부하/두목 몬스터는 자동 실패.
        lucky = {"condition": 상태 id, "item": 행운의 부적 id, "dice": 새 결과} — 그 상태 시험 하나를 다시 굴림."""
        if lucky is not None:
            if not isinstance(lucky, dict) or lucky.get("condition") not in list(actor.conditions) or not isinstance(actor, Hero):
                raise RuleError("lucky_charm.condition 에 다시 굴릴 상태 시험(지금 걸려 있는 상태 id)을 넣어 주세요.")
        for cid in list(actor.conditions):
            if isinstance(actor, Hero) and actor.knocked_out:
                return
            cd = self.static.conditions[cid]
            if not cd["test_attribute"]:
                continue
            auto_fail = isinstance(actor, Monster) and actor.rank != "lieutenant"
            tv = tests.get(cid)
            if auto_fail:
                passed = False
            elif isinstance(tv, list):       # 실제 주사위 결과 입력 (회색+검정, u1.txt L1652-1659)
                use = lucky if (lucky is not None and lucky.get("condition") == cid) else None
                passed = self._roll_attribute(actor, cd["test_attribute"], tv, f"{COND_KO[cid]} 시험", use)[0]
                if use is not None:
                    r.emit("item_exhausted", f"{actor.name}: {use['item']} 눕힘 (자질시험 다시 굴림, 새 결과를 따름)", hero=actor.id, item=use["item"])
            else:
                if lucky is not None and lucky.get("condition") == cid:
                    raise RuleError("행운의 부적으로 다시 굴리려면 처음 시험 결과도 주사위(회색+검정)로 넣어야 합니다.")
                passed = bool(tv)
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
        self._run_tests(r, h, tests, a.get("lucky_charm"))

    def _end_turn(self, r: _Run, h: Hero, forced: bool = False) -> None:
        s = r.s
        if s.rested and h.fatigue:
            r.emit("fatigue_changed", f"{h.name}: 휴식으로 [피로] 모두 회복", target=h.id, delta=-h.fatigue)
        if "immobilized" in h.conditions:
            r.emit("condition_removed", "이동불가: 턴이 끝나 해제", target=h.id, condition="immobilized")
        r.emit("turn_ended", f"{h.name} 턴 종료" + (" (쓰러져 남은 행동 잃음)" if forced else ""), hero=h.id)
        if len(s.done_heroes) == len(s.heroes):
            r.emit("phase_changed", "모든 영웅 턴 끝: 오버로드 턴 시작", phase="overlord_turn")
            self._draw_overlord(r, "오버로드 턴 시작")      # u1.txt L815-822, L1099-1100, L1689-1690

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
        ctrl = is_hero and s.control_active and s.charmed_hero == actor.id      # 어두운 매력으로 오버로드가 조종하는 영웅
        side_monster = (not is_hero) or ctrl                                   # 몬스터처럼 움직이는 쪽(적 = 영웅)
        self._need_phase(s, "overlord_turn" if side_monster else "hero_turn")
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
        bonus_move = side_monster and s.bonus_actions.get("move", 0) >= 1
        if new_action and s.actions_left < 1 and not bonus_move:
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
        # 오버로드 함정 카드 (영웅이 이동 행동 중 빈 칸에 들어올 때): traps=[{card, cell, attribute?, test}]
        traps: dict[tuple, list] = {}
        for tr in (a.get("traps") or []):
            if side_monster:
                raise RuleError("함정 카드는 영웅 쪽의 이동에만 쓸 수 있습니다 (조종당하는 영웅은 해당 없음).")
            tc = _pos(tr["cell"])
            if tc not in path:
                raise RuleError(f"함정 칸 {list(tc)} 이(가) 이동 경로에 없습니다.")
            if figs.get(tc):
                raise RuleError(f"{list(tc)} 은(는) 빈 칸이 아닙니다 (함정은 빈 칸에 들어올 때).")
            c = self._overlord_card(r, tr.get("card"), ("hero_enters_empty_space",))
            traps.setdefault(tc, []).append((tr, c))
        trap_runs: list[dict] = []
        local_plays: list = []
        for p in path:
            if chebyshev(cur, p) != 1:
                raise RuleError(f"{list(cur)} 에서 {list(p)} 로는 한 칸씩(대각선 포함) 이동해야 합니다.")
            if not self.grid.passable(p):
                raise RuleError(f"{list(p)} 은(는) 지나갈 수 없는 칸입니다.")
            occ = figs.get(p)
            if occ and occ != actor.id and ((not side_monster and occ in s.monsters) or (side_monster and occ in s.heroes)):
                raise RuleError(f"{list(p)} 에 적 {self._name(s, occ)} 이(가) 있어 지나갈 수 없습니다.")
            c = self.grid.step_cost(p)
            if cost + c > mp:
                raise RuleError(f"이동 점수가 부족합니다 ({list(p)} 진입에 {c} 필요, 남은 {mp - cost}).")
            cost += c
            cur = p
            for tr, tc_ in traps.get(p, []):
                env = {"a": {**tr, "attribute": tr.get("attribute")}, "card": tc_, "flags": {}, "hero": actor, "lm_stun": False}
                blk = tc_["effects"]["apply"][0]
                attr = blk["params"]["attributes"][0] if len(blk["params"]["attributes"]) == 1 else tr.get("attribute")
                if attr not in blk["params"]["attributes"]:
                    raise RuleError(f"시험할 능력치를 골라 주세요 ({' 또는 '.join(blk['params']['attributes'])}).")
                rolled = self._roll_attribute(actor, attr, tr.get("test"), f"{actor.name} {attr} 시험", tr.get("lucky_charm"))
                if tr.get("lucky_charm") is not None:
                    if getattr(r, "trap_lucky_done", False):
                        raise RuleError("행운의 부적은 한 번 눕히면 다시 쓸 수 없습니다 (한 이동에 한 번).")
                    r.trap_lucky_done = True
                    r.emit("item_exhausted", f"{actor.name}: {tr['lucky_charm']['item']} 눕힘 (자질시험 다시 굴림, 새 결과를 따름)", hero=actor.id, item=tr["lucky_charm"]["item"])
                env["rolled"] = rolled
                if not rolled[0]:
                    kinds = [x["type"] for x in blk["params"].get("on_fail", [])]
                    if "end_move_action" in kinds and p != path[-1]:
                        raise RuleError("올가미 함정에 걸리면 그 칸에서 이동 행동을 끝내야 합니다. 경로를 그 칸까지로 줄여 주세요.")
                    if "lose_movement" in kinds:
                        if cost + 1 <= mp:
                            cost += 1                      # 이동 점수 1을 잃음
                        else:
                            env["lm_stun"] = True          # 더 잃을 점수가 없으면 스턴(기절) 상태
                    for x in blk["params"].get("on_fail", []):
                        if x["type"] == "suffer_damage" and actor.damage + int(x["params"]["amount"]) >= actor.max_health and p != path[-1]:
                            raise RuleError("함정 피해로 쓰러지면 그 칸에서 이동이 끝나야 합니다. 경로를 그 칸까지로 줄여 주세요.")
                trap_runs.append({"tr": tr, "card": tc_, "env": env, "cell": p})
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
            if bonus_move:
                self._spend_action(r, actor, "이동", bonus_kind="move")
            else:
                self._spend_action(r, actor, "이동")
            r.emit("movement_gained", f"{self._name(s, actor.id)}: 이동 점수 +{actor.speed}", actor=actor.id, points=actor.speed)
        if path:
            extra = {}
            if new_cells is not None:
                extra = {"anchor": list(_pos(a["place"])), "cells": [list(c) for c in new_cells], "from_cell": list(start)}
            r.emit("moved", f"{self._name(s, actor.id)}: {list(path[-1])} 로 이동 (점수 {cost})", actor=actor.id,
                   path=[list(p) for p in path], to=list(path[-1]), cost=cost, **extra)
        for run in trap_runs:         # 함정 카드 플레이·시험·효과 (이동 뒤에 이벤트로 기록)
            if actor.knocked_out:
                break
            self._play_overlord(r, run["tr"]["card"], run["card"], actor.id, False, local_plays)
            self._run_effects(r, run["card"]["effects"]["apply"], run["env"])
            if run["env"]["flags"].get("end_move") and not actor.knocked_out and s.movement_points > 0:
                r.emit("movement_gained", f"{actor.name}: 올가미 함정으로 이동 행동 종료 (남은 이동 점수 {s.movement_points} 잃음)", actor=actor.id, points=-s.movement_points)
        if exit_map:
            r.emit("movement_gained", "지도 밖으로 나감: 이동 점수 1 사용", actor=actor.id, points=-1)
            r.emit("monster_removed", f"{self._name(s, actor.id)} 출구로 탈출", monster=actor.id, reason="escaped")
            if self.quest.escape_tokens_delta:
                r.emit("overlord_tokens_changed", f"오버로드 피로 토큰 +{self.quest.escape_tokens_delta} (합계 {s.overlord_fatigue_tokens + self.quest.escape_tokens_delta})",
                       delta=self.quest.escape_tokens_delta)

    # --- 공격 ---
    # ------------------------------------------------------------ 장비 (장착·해제)
    def _item(self, h: Hero, iid: Any) -> dict | None:
        """영웅이 가진 장비 카드: 직업 시작 장비(id) 또는 가진 상점 카드(인스턴스 id). 없으면 None."""
        if not isinstance(iid, str):
            return None
        it = self.static.class_items(h.class_id).get(iid)
        if it is not None:
            return it
        if any(x["id"] == iid for x in h.shop_cards):
            return self.static.shop_cards[self.static.card_id(iid)]
        return None

    @staticmethod
    def _slot(item: dict) -> str | None:
        """장비 칸: one_hand / two_hands / armor / other(기타). 칸 표시가 없는 카드는 None(장착 제한 없음, u1.txt L1250-1251)."""
        return item.get("slot") or {"one_handed": "one_hand", "two_handed": "two_hands"}.get(item.get("hands"))

    @staticmethod
    def _item_blocks(item: dict) -> list[dict]:
        out = [item["effects"]] if isinstance(item.get("effects"), dict) else []
        out += [ab["effects"] for ab in item.get("abilities", []) if ab.get("effects")]
        return out

    def _defend_block(self, item: dict) -> dict | None:
        return next((b for b in self._item_blocks(item) if b["trigger"] == "on_defend"), None)

    def _equip_stats(self, h: Hero, equipment: list[str]) -> dict:
        """기본 수치 + 장착 장비의 passive 효과(stat_bonus, speed_cap)와 갑옷 방어 주사위 (u1.txt L1224-1227: 갑옷 주사위는 방어 풀에 더함)."""
        speed, mh, st, df = h.base_speed, h.base_max_health, h.base_stamina, list(h.base_defense or [])
        caps = []
        for iid in equipment:
            it = self._item(h, iid)
            df += list(it.get("defense") or [])
            for b in self._item_blocks(it):
                if b["trigger"] != "passive":
                    continue
                for e in b["apply"]:
                    if e["type"] == "stat_bonus":
                        if e["params"]["stat"] == "max_health":
                            mh += int(e["params"]["amount"])
                        elif e["params"]["stat"] == "stamina":
                            st += int(e["params"]["amount"])
                    elif e["type"] == "speed_cap":
                        caps.append(int(e["params"]["value"]))
        if caps:
            speed = min([speed] + caps)
        return {"speed": speed, "max_health": mh, "stamina": st, "defense": df}

    def _check_equipment(self, h: Hero, equipment: list[str]) -> None:
        """장착 제한: 손 합계 2(한 손 1·양손 2), 갑옷 1, 기타 2 (u1.txt L1229-1237, L1249 / ko_rules L654-658). 카드 자체 제한(투구 1개, 사슬갑옷의 룬 금지)도 검사."""
        items = [(iid, self._item(h, iid)) for iid in equipment]
        hands = sum({"one_hand": 1, "two_hands": 2}.get(self._slot(it), 0) for _i, it in items)
        if hands > 2:
            raise RuleError(f"손은 두 개뿐이라 장착한 아이템의 손 수 합계가 2를 넘을 수 없습니다 (한 손 = 1, 양손 = 2; 지금 {hands}). 먼저 다른 장비를 해제해 주세요.")
        if sum(1 for _i, it in items if self._slot(it) == "armor") > 1:
            raise RuleError("갑옷은 하나만 장착할 수 있습니다. 먼저 장착한 갑옷을 해제해 주세요.")
        if sum(1 for _i, it in items if self._slot(it) == "other") > 2:
            raise RuleError("기타 장비는 최대 2개까지만 장착할 수 있습니다. 먼저 장착한 기타 장비를 해제해 주세요.")
        for _i, it in items:
            for b in self._item_blocks(it):
                for e in b["apply"]:
                    p = e["params"]
                    if e["type"] == "equip_limit":
                        n = sum(1 for _j, x in items if x.get("type") == p["trait"] or p["trait"] in (x.get("traits") or []))
                        if n > int(p["max"]):
                            raise RuleError(f"'{it['name_ko']}': 한 번에 장착할 수 있는 {p['trait']} 종류는 {p['max']}개로 제한됩니다.")
                    elif e["type"] == "forbid_equip":
                        bad = next((x for _j, x in items if x.get("type") == p["type"]), None)
                        if bad is not None:
                            raise RuleError(f"'{it['name_ko']}' 을(를) 장착하면 {bad['name_ko']}({p['type']}) 을(를) 장착할 수 없습니다 (카드 글: 룬을 장착할 수 없다).")

    def _equip_phase(self, r: _Run, a: dict) -> Hero:
        s = r.s
        self._need_phase(s, "hero_turn")
        h = r.hero(a.get("hero"))
        self._need_active(s, h.id)
        if h.knocked_out:
            raise RuleError(f"{h.name} 은(는) 쓰러져 있어 장비를 바꿀 수 없습니다.")
        if s.actions_left != 2 or s.movement_points != 0 or s.rested:
            raise RuleError("장비는 턴을 시작한 직후, 행동을 하기 전(아이템 장착 단계)에만 바꿀 수 있습니다 (u1.txt L669-673, ko_rules L330-333).")
        return h

    def _change_equipment(self, r: _Run, h: Hero, remove: list[str], add: list[str]) -> None:
        eq = list(h.equipment)
        for iid in remove:
            if iid not in eq:
                raise RuleError(f"장착하고 있지 않은 장비입니다: {iid}")
            eq.remove(iid)
        for iid in add:
            if self._item(h, iid) is None:
                raise RuleError(f"{h.name} 이(가) 가지고 있지 않은 장비입니다: {iid}")
            if iid in eq:
                raise RuleError(f"이미 장착한 장비입니다: {iid}")
            eq.append(iid)
        self._check_equipment(h, eq)
        stats = self._equip_stats(h, eq)
        if h.damage >= stats["max_health"] or h.fatigue > stats["stamina"]:
            raise RuleError(f"이 장비를 해제하면 최대 [체력]({stats['max_health']}) 또는 기력({stats['stamina']})이 현재 [체력] 피해({h.damage})·[피로]({h.fatigue})보다 작아져 해제할 수 없습니다 (원문에 규칙 없음 — 애매).")
        cur = list(h.equipment)
        for iid in remove:
            cur.remove(iid)
            r.emit("item_unequipped", f"{h.name}: {self._item(h, iid)['name_ko']} 장비 해제", hero=h.id, item=iid, stats=self._equip_stats(h, cur))
        for iid in add:
            cur.append(iid)
            r.emit("item_equipped", f"{h.name}: {self._item(h, iid)['name_ko']} 장착", hero=h.id, item=iid, stats=self._equip_stats(h, cur))

    def _equip(self, r: _Run, a: dict) -> None:
        """equip {hero, item, unequip?: [장비 id...]} — 바꿔 끼울 장비를 unequip 에 같이 적으면 해제 뒤 장착."""
        h = self._equip_phase(r, a)
        self._change_equipment(r, h, list(a.get("unequip") or []), [a.get("item")])

    def _unequip(self, r: _Run, a: dict) -> None:
        h = self._equip_phase(r, a)
        self._change_equipment(r, h, [a.get("item")], [])

    # ------------------------------------------------------------ 어두운 매력: 조종당하는 영웅
    def _control_hero(self, r: _Run, a: dict) -> None:
        """control_hero {hero}: 어두운 매력 실패한 영웅을 이번 오버로드 턴에 몬스터처럼 활성화(행동 2회, 공격 1회). 이동·공격은 move/attack 의 actor 로 넣는다."""
        s = r.s
        self._need_phase(s, "overlord_turn")
        if s.active:
            raise RuleError("활성화 중인 몬스터나 조종 중인 영웅이 있습니다. 먼저 end_activation / end_control 을 하세요.")
        h = r.hero(a.get("hero"))
        if s.charmed_hero != h.id:
            raise RuleError("이번 턴에 어두운 매력으로 조종할 수 있게 된 영웅이 아닙니다.")
        if s.control_done:
            raise RuleError("이 영웅은 이번 턴에 이미 조종했습니다.")
        if h.knocked_out:
            raise RuleError(f"{h.name} 은(는) 쓰러져 있어 조종할 수 없습니다.")
        r.emit("hero_control_started", f"{h.name} 을(를) 이번 턴 오버로드의 몬스터처럼 조종 시작 (행동 2회, 공격은 1회, [피로]·포션 사용 불가)", hero=h.id)

    def _end_control(self, r: _Run, a: dict) -> None:
        s = r.s
        self._need_phase(s, "overlord_turn")
        h = r.hero(a.get("hero"))
        if not s.control_active or s.active != h.id:
            raise RuleError("지금 조종 중인 영웅이 아닙니다.")
        if "immobilized" in h.conditions:
            r.emit("condition_removed", "이동불가: 조종이 끝나 해제", target=h.id, condition="immobilized")
        r.emit("hero_control_ended", f"{h.name} 조종 종료", hero=h.id)

    def _weapon_surge_ids(self, h: Hero, item: dict | None) -> set[str]:
        """고른 무기의 능력 id 집합 (조종당하는 영웅이 쓸 수 있는 [서지] = 무기 자신의 것)."""
        if item is None:
            return set()
        iid = next((i for i in h.equipment if self._item(h, i) is item), None)
        return set() if iid is None else {f"{iid}#{i}" for i, _ab in enumerate(item.get("abilities", []))}

    def _check_push(self, s: GameState, tgt, to: Pos) -> Pos:
        """석궁 [서지] '대상을 1 칸 움직인다': 대상에 인접한 빈 칸(지도 안, 장애물 아님, 다른 말 없음)으로 옮김. 이동 점수는 쓰지 않음.
        거대 몬스터(여러 칸)는 옮기는 규칙이 원문에 없어 지원하지 않음(애매)."""
        if len(occupied(tgt)) > 1:
            raise RuleError("거대 몬스터를 1칸 옮기는 규칙은 원문에 없어 지원하지 않습니다 (애매).")
        frm = tgt.position
        if chebyshev(frm, to) != 1:
            raise RuleError(f"{list(to)} 은(는) 대상이 있는 칸 {list(frm)} 에 인접한 칸이 아닙니다.")
        if not self.grid.passable(to):
            raise RuleError(f"{list(to)} 은(는) 지도 밖이거나 막힌 칸입니다.")
        if self._figures(s).get(to) not in (None, tgt.id):
            raise RuleError(f"{list(to)} 에 다른 말이 있어 옮길 수 없습니다.")
        return to

    def _hero_abilities(self, h: Hero, item: dict | None) -> list[Ab]:
        out: list[Ab] = []
        if item:
            for i, ab in enumerate(item.get("abilities", [])):
                if ab.get("effects"):
                    out.append(Ab(f"{item['id']}#{i}", ab["text_ko"], ab["effects"]))
        for iid in h.equipment:       # 무기가 아닌 장착 장비의 '공격할 때' 효과 (전갈 투구: 원거리 공격 +1 사거리)
            it2 = self._item(h, iid)
            if it2 is None or it2 is item or it2.get("attack_type"):
                continue
            for i, ab in enumerate(it2.get("abilities", [])):
                if ab.get("effects") and ab["effects"]["trigger"] == "on_attack":
                    out.append(Ab(f"{it2['id']}#{i}", ab["text_ko"], ab["effects"]))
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
        ctrl = is_hero and s.control_active and s.charmed_hero == att.id        # 어두운 매력: 오버로드가 조종하는 영웅
        side_monster = (not is_hero) or ctrl                                    # 몬스터처럼 공격하는 쪽(대상 = 영웅, 자기 자신 포함)
        self._need_phase(s, "overlord_turn" if side_monster else "hero_turn")
        if ctrl:
            for k in ("skill_id", "item_card", "search_cards", "overlord_cards", "defense_use", "item_uses"):
                if a.get(k):
                    raise RuleError(f"조종당하는 영웅은 기술·수색 카드(포션 포함)·방어/보조 장비 능력을 쓰지 않고 장착한 무기로만 공격합니다 ({k}) — 카드 글: 강제로 [피로]를 받거나 포션을 쓰게 할 수 없음.")
            wid_ = a.get("weapon")
            armed = [i for i in att.equipment if (self._item(att, i) or {}).get("attack_type") in ("melee", "ranged")]
            if armed and not wid_:
                raise RuleError("조종당하는 영웅은 장착한 무기로 공격합니다. weapon 에 장착한 무기를 넣어 주세요 (맨손 공격은 무기가 없을 때만).")
            if wid_ and wid_ not in armed:
                raise RuleError("조종당하는 영웅은 장착한 무기로만 공격합니다.")
        bonus_atk = False
        if side_monster:
            has_bonus = s.bonus_actions.get("attack", 0) >= 1
            if s.attacked and not has_bonus:
                raise RuleError("몬스터는 한 번 활성화에서 공격 행동을 한 번만 할 수 있습니다.")
            bonus_atk = has_bonus and (s.attacked or s.actions_left < 1)     # 광분의 추가 공격 행동은 일반 행동이 없거나 이미 공격했을 때 씀
        self._need_action(r, att, "attack", bonus=bonus_atk)
        # 대상
        tid = a.get("target")
        if not side_monster:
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
        icard = icdef = ifx = None
        if is_hero:
            if a.get("skill_id"):
                skill = self.static.class_skills(att.class_id).get(a["skill_id"])
                b = skill and skill.get("effects")
                if not b or b["trigger"] != "action" or not any(e["type"] == "attack" for e in b["apply"]):
                    raise RuleError("공격을 하는 [행동] 기술이 아닙니다.")
            wid = a.get("weapon")
            if wid:
                item = self._item(att, wid) if wid in att.equipment else None
                if item is None:
                    raise RuleError("장착하지 않은 장비입니다.")
                if item.get("attack_type") not in ("melee", "ranged"):
                    raise RuleError("무기가 아닌 장비로는 공격할 수 없습니다.")
            icard = a.get("item_card")
            ifx = None
            if icard:
                if wid or skill:
                    raise RuleError("아이템 카드로 공격할 때는 무기나 기술을 함께 고를 수 없습니다.")
                ientry, icdef = self._hero_card(att, icard, ("action",))
                ifx = next((e["params"] for e in icdef["effects"]["apply"] if e["type"] == "item_attack"), None)
                if ifx is None:
                    raise RuleError(f"'{icdef['name_ko']}' 은(는) 공격에 쓰는 카드가 아닙니다.")
            attack_type = ifx["attack_type"] if ifx else (item["attack_type"] if item else "melee")
            atk_dice_colors = ifx["dice"] if ifx else (item["attack"] if item else ["blue"])
            abilities = self._hero_abilities(att, item)
            if ctrl:      # 조종당하는 영웅: 직업 기술은 쓰지 않음 (무기와 무기 아닌 장착 장비의 공격 시 효과만)
                skills = self.static.class_skills(att.class_id)
                abilities = [ab for ab in abilities if ab.id not in skills]
            if ifx and ifx.get("surge_effects"):
                abilities.append(Ab(f"{icard}#surge", icdef["text_ko"], ifx["surge_effects"]))
            facts = {"target_adjacent": False, "weapon_type": item["type"] if item else None,
                     "weapon_traits": item.get("traits", []) if item else [], "weapon_attack_type": attack_type}
            hands_note = icdef["name_ko"] if ifx else ("맨손" if not item else item["name_ko"])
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
                if item is not None and any(e["type"] == "ignore_adjacent_los_block" for ab in item.get("abilities", []) if ab.get("effects")
                                            for e in ab["effects"]["apply"]):
                    # 느릅나무 대궁: 인접한 말은 시야를 막지 않음. '인접'의 기준은 공격자로 봄(공격자 칸에 인접한 말의 칸은 막지 않음) — 기준이 원문에 없어 애매
                    blockers = [p for p in blockers if not any(chebyshev(p, o) <= 1 for o in own)]
                los = self.grid.line_of_sight(ac, tc, blockers)
            if los:
                chosen_pair = (d_, ac, tc)
                break
        if chosen_pair is None:
            raise RuleError("대상이 시야선에 들어오지 않습니다.")
        dist, _ac, tcell = chosen_pair
        raw_dice, raw_def = a.get("dice"), a.get("defense")
        card_notes: list[str] = []
        surge_bonus = 0
        card_defense_bonus = 0
        local_plays: list = []
        flips: list = []
        if icard:
            flips.append((icard, icdef))
        # 오버로드 카드: 오버로드가 주사위를 굴린 뒤(다시 굴리기), 몬스터 공격 주사위를 굴린 뒤(서지 추가·서지 능력 부여)
        for pl in a.get("overlord_cards") or []:
            c = self._overlord_card(r, pl.get("card"), ("overlord_after_roll", "overlord_after_attack_roll"))
            self._play_overlord(r, pl["card"], c, tgt.id, False, local_plays)
            card_notes.append(c["name_ko"])
            for e in c["effects"]["apply"]:
                p = e["params"]
                if e["type"] == "reroll":
                    pool = pl.get("pool")
                    if pool == "attack" and not is_hero:
                        raw_dice = self._reroll(raw_dice, pl, p, c["name_ko"])
                    elif pool == "defense" and not isinstance(tgt, Hero):
                        raw_def = self._reroll(raw_def, pl, p, c["name_ko"])
                    else:
                        raise RuleError("다시 굴릴 수 있는 것은 오버로드가 굴린 주사위(몬스터의 공격 주사위, 몬스터 대상의 방어 주사위)입니다 (pool: attack/defense).")
                elif e["type"] in ("add_surge", "grant_surge"):
                    if is_hero:
                        raise RuleError(f"'{c['name_ko']}' 은(는) 몬스터의 공격에만 쓸 수 있습니다.")
                    if e["type"] == "add_surge":
                        surge_bonus += int(p["amount"])
                    else:
                        abilities.append(Ab(f"card:{pl['card']}", c["text_ko"], p["effects"]))
        # 수색 카드: 공격을 실행한 뒤 다시 굴리기(파워 포션), 방어 주사위를 굴린 뒤 방어 추가(액막이 부적)
        for pl in a.get("search_cards") or []:
            holder = att if is_hero else (tgt if isinstance(tgt, Hero) else None)
            if holder is None:
                raise RuleError("수색 카드는 영웅만 쓸 수 있습니다.")
            entry, c = self._hero_card(holder, pl.get("card"), ("after_attack", "after_defense_roll"))
            if c["timing"] == "after_attack" and holder is not att:
                raise RuleError(f"'{c['name_ko']}' 은(는) 공격한 영웅이 공격을 실행한 뒤에 씁니다.")
            if c["timing"] == "after_defense_roll" and holder is not tgt:
                raise RuleError(f"'{c['name_ko']}' 은(는) 방어하는 영웅이 방어 주사위를 굴린 뒤에 씁니다.")
            flips.append((pl["card"], c))
            card_notes.append(c["name_ko"])
            for e in c["effects"]["apply"]:
                if e["type"] == "reroll":
                    raw_dice = self._reroll(raw_dice, pl, e["params"], c["name_ko"])      # 공격 주사위만 (방어 주사위 여부는 원문 없음 — 애매)
                elif e["type"] == "defense_bonus":
                    card_defense_bonus += int(e["params"]["amount"])
        # 장비 카드: 공격 주사위를 굴린 뒤 쓰는 능력(마나 운용: [서지] 1 추가, 강철 브로드소드: 빨강 파워 주사위 다시 굴림) — attack 입력의 item_uses
        exhaust_items: list[tuple[Hero, str]] = []
        seen_items: set[str] = set()
        for pl in a.get("item_uses") or []:
            iid = pl.get("item")
            it = self._item(att, iid) if (is_hero and iid in att.equipment) else None
            blk = it and next((ab["effects"] for ab in it.get("abilities", []) if ab.get("effects") and ab["effects"]["trigger"] == "after_attack_roll"), None)
            if blk is None:
                raise RuleError(f"공격 주사위를 굴린 뒤에 쓸 수 있는 장착 장비가 아닙니다: {iid}")
            if iid in seen_items:
                raise RuleError(f"{it['name_ko']} 은(는) 한 공격에 한 번만 쓸 수 있습니다.")
            if iid in att.exhausted:
                raise RuleError(f"{it['name_ko']} 은(는) 이미 눕혀져 있습니다.")
            seen_items.add(iid)
            for e in blk["apply"]:
                p = e["params"]
                if e["type"] == "add_surge":
                    surge_bonus += int(p["amount"])
                elif e["type"] == "reroll":
                    if isinstance(raw_dice, list) and p.get("die"):
                        cols = [d["die"] if isinstance(d, dict) and "die" in d else (atk_dice_colors[i] if i < len(atk_dice_colors) else None) for i, d in enumerate(raw_dice)]
                        for i in pl.get("indices") or []:
                            if isinstance(i, int) and 0 <= i < len(cols) and cols[i] != p["die"]:
                                raise RuleError(f"{it['name_ko']}: {self.static.dice[p['die']]['token']} 주사위만 다시 굴릴 수 있습니다.")
                    raw_dice = self._reroll(raw_dice, pl, p, it["name_ko"])
            if (blk.get("cost") or {}).get("exhaust"):
                exhaust_items.append((att, iid))
            card_notes.append(it["name_ko"])
        # 방어 장비: 방어 주사위를 굴린 뒤(철제 방패: 다시 굴림 또는 +1[방어], 나무 방패: +1[방어]) / 공격 주사위를 굴린 뒤(무거운 망토: [서지] 1 취소)
        dctx = AttackCtx()
        cancel_surges = 0
        use_entries = [u if isinstance(u, dict) else {"item": u} for u in (a.get("defense_use") or [])]
        if use_entries:
            if not isinstance(tgt, Hero):
                raise RuleError("방어 장비는 영웅만 쓸 수 있습니다.")
            seen_def: set[str] = set()
            for u in use_entries:
                iid = u.get("item")
                it = self._item(tgt, iid) if iid in tgt.equipment else None
                blk = it and self._defend_block(it)
                if blk is None:
                    raise RuleError(f"방어에 쓸 수 없는 장비입니다: {iid}")
                if iid in tgt.exhausted or iid in seen_def:
                    raise RuleError(f"{it['name_ko']} 은(는) 이미 눕혀져 있습니다.")
                seen_def.add(iid)
                effs = list(blk["apply"])
                if len(effs) == 1 and effs[0]["type"] == "one_of":
                    ch = u.get("choice")
                    opts = effs[0]["params"]["options"]
                    if ch not in range(len(opts)) or isinstance(ch, bool):
                        raise RuleError(f"{it['name_ko']}: 선택지(choice 0~{len(opts) - 1})를 골라 주세요 (0 = 방어 주사위 1개 다시 굴림, 1 = 결과에 1[방어]).")
                    effs = list(opts[ch])
                plain = []
                for e in effs:
                    if e["type"] == "reroll":
                        raw_def = self._reroll(raw_def, u, e["params"], it["name_ko"])     # 방어 주사위만 (u1.txt L1324-1329, ko L712-717)
                    elif e["type"] == "cancel_surge":
                        cancel_surges += int(e["params"]["amount"])
                    elif e["type"] == "defense_bonus":
                        card_defense_bonus += int(e["params"]["amount"])
                    else:
                        plain.append(e)
                if plain:
                    resolve_block({"trigger": "on_defend", "cost": None, "condition": None, "apply": plain}, dctx)
                if (blk.get("cost") or {}).get("exhaust"):
                    exhaust_items.append((tgt, iid))
        dice = self._dice(raw_dice, list(atk_dice_colors), "공격", "attack")
        defense = self._dice(raw_def, list(tgt.defense), "방어", "defense")
        # 서지 선택(플레이어 입력)
        miss = any(d.get("miss") for d in dice)
        d_dmg, d_rng, d_sur = (sum(d.get(k, 0) for d in dice) for k in ("damage", "range", "surge"))
        d_sur += surge_bonus
        d_sur = max(0, d_sur - cancel_surges)
        chosen = list(a.get("surges") or [])
        spent = 0
        extra_fatigue = skill_cost
        if not miss:
            avail = {ab.id: ab for ab in abilities if ab.block["trigger"] == "on_surge" and check_condition(ab.block["condition"], facts)}
            if is_hero and not ctrl:
                avail[RECOVER_FATIGUE_ID] = Ab(RECOVER_FATIGUE_ID, "[서지]: [피로] 1 회복", RECOVER_FATIGUE)
            if ctrl:      # 조종당하는 영웅: 기술(직업 기술)의 [서지] 능력은 못 씀. 무기 자신의 [서지] 능력은 공격의 일부로 보고 허용
                avail = {k: v for k, v in avail.items() if k in self._weapon_surge_ids(att, item)}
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
        surge_after: list[tuple[str, dict]] = []      # (종류, params) — 석궁 대상 이동, 마법 지팡이 범위 피해
        if not miss:
            for sid in chosen:
                for e in avail[sid].block["apply"]:
                    if e["type"] in ("move_target", "damage_near_target"):
                        surge_after.append((e["type"], e["params"]))
        push_to = None
        splash = None
        if any(k == "move_target" for k, _ in surge_after):
            if a.get("push_to") is None:
                raise RuleError("대상을 1칸 옮길 칸(push_to: [x, y])을 넣어 주세요 (공격자가 고름 — 누가 고르는지는 카드 글에 없음, 애매).")
            push_to = self._check_push(s, tgt, _pos(a["push_to"]))
        elif a.get("push_to") is not None:
            raise RuleError("push_to 는 대상을 옮기는 [서지] 능력(석궁)을 골랐을 때만 씁니다.")
        if any(k == "damage_near_target" for k, _ in surge_after):
            pr = next(p for k, p in surge_after if k == "damage_near_target")
            sid_ = a.get("splash_target")
            if sid_ is None:
                raise RuleError("대상의 3칸 이내에 있는 다른 몬스터(splash_target)를 골라 주세요.")
            if sid_ == tgt.id or sid_ not in s.monsters:
                raise RuleError("splash_target 은 공격 대상이 아닌 다른 몬스터여야 합니다.")
            splash = s.monsters[sid_]
            dd = min(self.grid.distance(x, y) for x in occupied(tgt) for y in occupied(splash))
            if dd > int(pr["within"]):
                raise RuleError(f"{self._name(s, splash.id)} 은(는) 대상의 {pr['within']}칸 이내에 있지 않습니다 (거리 {dd}).")
        elif a.get("splash_target") is not None:
            raise RuleError("splash_target 은 다른 몬스터에게 피해를 주는 [서지] 능력(마법 지팡이)을 골랐을 때만 씁니다.")
        if ctrl and (extra_fatigue or ctx.suffer_fatigue_self):
            raise RuleError("조종당하는 영웅에게는 강제로 [피로]를 받게 할 수 없습니다 ([피로]가 드는 [서지]·기술은 못 씁니다).")
        total_dmg, total_rng = d_dmg + ctx.damage, d_rng + ctx.range
        reason = None
        if miss:
            reason = "공격 주사위에 X"
        elif attack_type == "ranged" and dist > total_rng:
            reason = f"사거리 부족 (필요 {dist}, 나온 {total_rng})"
        # 방어
        dctx.defense_bonus += card_defense_bonus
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
        self._spend_action(r, att, "기술 공격" if skill else "공격", bonus_kind="attack" if bonus_atk else None)
        for inst, cd in flips:            # 쓴 수색 카드는 뒤집어 둠 (u1.txt L1010-1012)
            self._flip(r, next(h for h in s.heroes.values() if any(x["id"] == inst for x in h.search_cards)), inst, cd)
        if side_monster:
            r.emit("monster_attack_declared", "몬스터 공격 선언" if not ctrl else f"{att.name}(조종) 공격 선언", actor=att.id)
        if is_hero:
            self._pay_fatigue(r, att, extra_fatigue)
        for owner, iid in exhaust_items:
            r.emit("item_exhausted", f"{owner.name}: {iid} 눕힘", hero=owner.id, item=iid)
        summary = (f"{self._name(s, att.id)}이(가) {self._name(s, tgt.id)}을(를) 공격({hands_note}): "
                   + (f"빗나감 — {reason}" if reason else f"공격 {total_dmg}, 방어 {shields}, 관통 {ctx.pierce} → 피해 {net}"))
        r.emit("attack_resolved", summary, attacker=att.id, target=tgt.id, miss=bool(reason), reason=reason, damage_rolled=d_dmg,
               damage_total=total_dmg, range_total=total_rng, distance=dist, target_cell=list(tcell), shields=shields, pierce=ctx.pierce, net=net,
               surges_spent=chosen, manual=ctx.manual, cards=card_notes, attack_dice=a.get('dice') or [], defense_dice=a.get('defense') or [])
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
        if push_to is not None and ((tgt.id in s.monsters) if was_monster else not tgt.knocked_out):
            frm = tgt.position
            r.emit("figure_pushed", f"{self._name(s, tgt.id)}: {list(frm)} 에서 {list(push_to)} 로 1칸 옮겨짐 (석궁 [서지])",
                   target=tgt.id, **({"monster": tgt.id} if was_monster else {"hero": tgt.id}), **{"from": list(frm), "to": list(push_to)})
        if splash is not None:
            amt = int(next(p for k, p in surge_after if k == "damage_near_target")["amount"])
            # 능력으로 주는 피해라 방어 주사위를 굴리지 않음 (u1.txt L1427-1429, ko L798-800). 시야는 필요 없음 (u1.txt L1379-1380, ko L749-750)
            r.emit("splash_damage", f"마법 지팡이 [서지]: {self._name(s, splash.id)} 에게 [체력] {amt} 피해 (방어 주사위 없음)", attacker=att.id, target=splash.id, amount=amt)
            self._hurt(r, splash, amt, " (마법 지팡이 [서지])")
        if is_hero and was_monster and tgt.id not in s.monsters and not att.knocked_out:
            dc = AttackCtx()
            for ab in abilities:
                if ab.block["trigger"] == "on_defeat_monster" and check_condition(ab.block["condition"], facts):
                    resolve_block(ab.block, dc)
            heal = min(dc.heal_self, att.damage)
            if heal:
                r.emit("damage_changed", f"{att.name}: 몬스터를 쓰러뜨려 [체력] {heal} 회복", target=att.id, delta=-heal)

    # --- 그 밖의 영웅 행동 ---
    def _use_heroic_feat(self, r: _Run, a: dict) -> None:
        """영웅 위업: 퀘스트당 한 번, 자기 턴에 사용한다.

        지원 범위: 추가 행동형(그리스반), 이동+공격형(제인: 이동 점수+추가 행동),
        회복형(아브릭: 빨간 주사위 2개만큼 3칸 내 영웅 회복).
        그 외 영웅은 추가 행동 1개로 처리한다.
        """
        s = r.s
        h = r.hero(a["hero"])
        self._need_phase(s, "hero_turn")
        self._need_active(s, h.id)
        if h.knocked_out:
            raise RuleError("쓰러진 영웅은 위업을 쓸 수 없습니다.")
        if h.heroic_feat_used:
            raise RuleError("영웅 위업은 이미 사용했습니다.")
        if h.id == "avric_albright":
            dice = a.get("dice") or []
            if len(dice) != 2:
                raise RuleError("아브릭의 위업에는 빨간 파워 주사위 2개의 결과가 필요합니다.")
            heal = 0
            for d in dice:
                face = next((f for f in self.static.dice["red"]["faces"]
                             if f["face"] == d.get("face")), None)
                if face is None:
                    raise RuleError("주사위 눈이 잘못되었습니다.")
                heal += face.get("damage", 0)
            r.emit("heroic_feat_used", f"{h.name} 영웅 위업: 주변 영웅 회복 {heal}",
                   hero=h.id, bonus_actions=0, bonus_movement=0)
            for ally in list(s.heroes.values()):
                if ally.knocked_out or not ally.position or not h.position:
                    continue
                if chebyshev(h.position, ally.position) <= 3 and ally.damage > 0:
                    r.emit("damage_changed", f"{ally.name} 체력 {heal} 회복",
                           target=ally.id, delta=-min(heal, ally.damage))
            return
        bonus_movement = h.speed if h.id == "jain_fairwood" else 0
        r.emit("heroic_feat_used", f"{h.name} 영웅 위업: 추가 행동",
               hero=h.id, bonus_actions=1, bonus_movement=bonus_movement)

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
        if s.search_on and not tok["unique"] and not s.search_deck:
            raise RuleError("수색 덱이 비었습니다 — 덱이 끝났을 때의 규칙은 원문에 없습니다 (애매).")
        self._spend_action(r, h, "수색")
        trap = a.get("trap")
        if trap:     # 독 화살 등: 영웅이 수색을 할 때 오버로드가 플레이 (u1.txt L1706 카드가 정한 시점)
            c = self._overlord_card(r, trap.get("card"), ("hero_opens_door_or_searches",))
            self._play_overlord(r, trap["card"], c, h.id, False, [])
            self._run_effects(r, c["effects"]["apply"], {"a": trap, "card": c, "flags": {}, "hero": h})
            if h.knocked_out:
                return        # 함정으로 쓰러지면 수색은 이뤄지지 않고 토큰은 남음 (원문 없음 — 애매)
        r.emit("search_token_removed", f"{h.name}: 수색 토큰 공개" + (" (고유 토큰: 퀘스트북 확인)" if tok["unique"] else (" (수색 카드 1장)" if s.search_on else " (수색 덱 미설정: 카드 안 뽑음)")),
               pos=list(p), hero=h.id, unique=tok["unique"])
        if s.search_on and not tok["unique"]:
            inst = s.search_deck[0]
            r.emit("search_card_drawn", f"{h.name}: 수색 카드 획득 ({self.static.search_cards[self.static.card_id(inst)]['name_ko']})", hero=h.id, card=inst)
            c = self.static.search_cards[self.static.card_id(inst)]
            if c["timing"] == "on_draw":        # 아무것도 없다 / 보물 상자: 뽑으면 버림
                env = {"a": a, "card": c, "flags": {}, "hero": h, "target_hero": h}
                self._run_effects(r, c["effects"]["apply"], env)
                if env["flags"].get("discard"):
                    r.emit("search_card_discarded", f"{h.name}: {c['name_ko']} 버림", hero=h.id, card=inst)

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
        if s.control_active:
            raise RuleError("조종 중인 영웅이 있습니다. 먼저 end_control 을 하세요.")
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
            raise RuleError("활성화 중인 몬스터가 있습니다(조종 중인 영웅이면 end_control). 먼저 end_activation 을 하세요.")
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
        r.emit("monster_added", f"지원군: {prof['name']}",
               monster={"id": mid, "position": list(p), "cells": [list(c) for c in cells], "is_mauler": False, **prof}, mauler=False)


    # ------------------------------------------------------------ 카드: 오버로드 덱 · 수색 덱 · 능력치 시험
    # 덱 순서는 입력이다(엔진은 난수를 쓰지 않음). 규칙 근거:
    #  오버로드: u1.txt L526-529 (준비: 15장 섞고 영웅 수만큼 뽑기), L815-822·L1099-1103·L1689-1692 (턴 시작에 1장 뽑고, "at the start of your turn" 카드를
    #  원하는 만큼 플레이), L1565-1566 (영웅이 쓰러지면 즉시 1장 뽑을 수 있음), L1706-1709 (카드마다 플레이 시점, 같은 이름 카드는 같은 대상·같은 상황에 중복 불가,
    #  쓴 카드는 앞면으로 버림), L1763-1765 (손 제한 없음, 덱이 끝나면 버림 더미를 섞어 새 덱)
    #  수색: u1.txt L735-736·L1003-1012 (수색 행동: 토큰 위나 인접 → 토큰 공개·버리고 수색 덱 맨 위 카드를 가짐, 고유 토큰은 카드 안 뽑음, 쓴 카드는 뒤집어 둠), L1208-1212
    #  능력치 시험: u1.txt L1652-1661 (회색+검정 방어 주사위 1개씩, 방패 수 <= 능력치면 통과), L1671-1675 (부하·두목 몬스터는 자동 실패, 부관은 시험)
    def _draw_overlord(self, r: _Run, why: str) -> None:
        s = r.s
        if not s.overlord_on:
            return
        reshuffle = None
        deck = s.overlord_deck
        if not deck:
            if not s.overlord_discard:
                r.emit("overlord_draw_failed", f"오버로드 카드를 뽑을 수 없음: 덱과 버림 더미가 모두 비었음 ({why}) — 원문에 규칙 없음(애매)", why=why)
                return
            order = r.action.get("reshuffle")
            if not isinstance(order, list) or sorted(order) != sorted(s.overlord_discard):
                raise RuleError("오버로드 덱이 비어 버림 더미를 섞어야 합니다: reshuffle 에 버림 더미 카드 전부를 섞은 순서로 넣어 주세요 (u1.txt L1763-1765).")
            reshuffle, deck = list(order), list(order)
        r.emit("overlord_card_drawn", f"오버로드 카드 1장 뽑음 ({why})", card=deck[0], why=why, reshuffle=reshuffle)

    def _overlord_card(self, r: _Run, inst: Any, windows: tuple[str, ...]) -> dict:
        s = r.s
        if not s.overlord_on:
            raise RuleError("오버로드 카드 덱이 설정되지 않았습니다 (new_game 의 overlord_deck).")
        if inst not in s.overlord_hand:
            raise RuleError(f"오버로드의 손에 없는 카드입니다: {inst}")
        c = self.static.overlord_cards[self.static.card_id(inst)]
        if c["timing"] not in windows:
            raise RuleError(f"'{c['name_ko']}' 은(는) 이 시점에 플레이할 수 없습니다. 카드 글: {c['text_ko'][:40]}…")
        return c

    def _play_overlord(self, r: _Run, inst: str, c: dict, target: str | None, track: bool, local: list) -> None:
        key = [c["name_ko"], target, c["timing"]]
        if key in r.s.card_plays or key in local:
            raise RuleError(f"같은 이름의 오버로드 카드 '{c['name_ko']}' 는 같은 대상에 같은 상황으로 두 번 플레이할 수 없습니다 (u1.txt L1706-1708).")
        local.append(key)
        r.emit("overlord_card_played", f"오버로드 카드 플레이: {c['name_ko']}", card=inst, name=c["name_ko"], target=target, window=c["timing"], track=track)

    def _reroll(self, raw: Any, pl: dict, params: dict, name: str) -> Any:
        """다시 굴리기: 입력 목록의 indices 번째 주사위를 results 로 바꾼다. 눈 선택 입력이면 같은 색이어야 한다."""
        idx = pl.get("indices", [pl["index"]] if "index" in pl else None)
        res = pl.get("results", [pl["result"]] if "result" in pl else None)
        if not isinstance(raw, list) or not idx or not res or len(idx) != len(res) or len(set(idx)) != len(idx):
            raise RuleError(f"{name}: 다시 굴릴 주사위 번호(indices)와 새 결과(results)를 같은 개수로 넣어 주세요.")
        cnt = params.get("count")
        if isinstance(cnt, int) and len(idx) > cnt:
            raise RuleError(f"{name}: 주사위 {cnt}개까지만 다시 굴릴 수 있습니다.")
        out = list(raw)
        for i, new in zip(idx, res):
            if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(out):
                raise RuleError(f"{name}: 주사위 번호가 잘못되었습니다: {i!r}")
            old = out[i]
            if isinstance(old, dict) and "die" in old and not (isinstance(new, dict) and new.get("die") == old["die"]):
                raise RuleError(f"{name}: 다시 굴린 주사위는 같은 색({old['die']})의 눈 선택이어야 합니다.")
            out[i] = new
        return out

    def _hero_card(self, h: Hero, inst: Any, windows: tuple[str, ...]) -> tuple[dict, dict]:
        entry = next((x for x in h.search_cards if x["id"] == inst), None)
        if entry is None:
            raise RuleError(f"{h.name} 이(가) 가진 수색 카드가 아닙니다: {inst}")
        if entry["flipped"]:
            raise RuleError("이미 뒤집힌(사용한) 수색 카드입니다.")
        c = self.static.search_cards[entry["card"]]
        if c["timing"] not in windows:
            raise RuleError(f"'{c['name_ko']}' 은(는) 이 시점에 쓸 수 없습니다. 카드 글: {c['text_ko'][:40]}…")
        return entry, c

    def _flip(self, r: _Run, h: Hero, inst: str, c: dict) -> None:
        r.emit("search_card_flipped", f"{h.name}: {c['name_ko']} 사용(뒤집음)", hero=h.id, card=inst)

    def _lucky_charm(self, subject, spec: Any, raw: Any, label: str) -> tuple[Any, str]:
        """행운의 부적: 카드를 눕히고 자질시험 한 번을 다시 굴림. 새 결과는 반드시 따름 (카드 글). spec = {"item": 장비 id, "dice": 새 결과 [회색, 검정]}."""
        if not isinstance(spec, dict):
            raise RuleError("lucky_charm 은 {item, dice} 형식이어야 합니다.")
        if not isinstance(subject, Hero):
            raise RuleError("행운의 부적은 영웅만 쓸 수 있습니다.")
        iid = spec.get("item")
        it = self._item(subject, iid) if iid in subject.equipment else None
        ok = it is not None and ((isinstance(it.get("effects"), dict) and any(e["type"] == "reroll_attribute_test" for e in it["effects"]["apply"]))
                                 or any(ab.get("effects") and any(e["type"] == "reroll_attribute_test" for e in ab["effects"]["apply"]) for ab in it.get("abilities", [])))
        if not ok:
            raise RuleError(f"장착한 행운의 부적이 아닙니다: {iid}")
        if iid in subject.exhausted:
            raise RuleError(f"{it['name_ko']} 은(는) 이미 눕혀져 있습니다.")
        if not isinstance(raw, list):
            raise RuleError("행운의 부적으로 다시 굴리려면 처음 시험 결과도 주사위(회색+검정)로 넣어야 합니다 (통과/실패만 넣은 입력은 다시 굴릴 수 없음).")
        new = spec.get("dice")
        if not isinstance(new, list) or len(new) != 2:
            raise RuleError("행운의 부적: 다시 굴린 결과 dice 에 회색+검정 방어 주사위 2개의 결과를 넣어 주세요.")
        return new, iid

    def _roll_attribute(self, subject, attribute: str, raw: Any, label: str, lucky: Any = None) -> tuple[bool, int | None, int | None]:
        """능력치 시험 결과(통과 여부, 방패 수, 능력치). 부하·두목 몬스터는 자동 실패 (u1.txt L1671-1675).
        lucky 가 있으면 행운의 부적으로 다시 굴린 결과를 쓴다 (부적은 호출자가 눕힘)."""
        if attribute not in ("might", "knowledge", "willpower", "awareness"):
            raise RuleError(f"알 수 없는 능력치입니다: {attribute!r}")
        if lucky is not None:
            if isinstance(subject, Monster) and subject.rank != "lieutenant":
                raise RuleError("부하·두목 몬스터는 능력치 시험을 자동으로 실패하므로 다시 굴릴 수 없습니다.")
            raw, _iid = self._lucky_charm(subject, lucky, raw, label)
        if isinstance(subject, Monster):
            if subject.rank != "lieutenant":
                return False, None, None
            val = subject.attributes[attribute]
        else:
            val = subject.attributes[attribute]
        dice = self._dice(raw, ["gray", "black"], label, "defense")      # 회색+검정 방어 주사위 1개씩 (u1.txt L1655-1657)
        shields = sum(d.get("shield", 0) for d in dice)
        return shields <= val, shields, val                                # 방패 수가 능력치 이하면 통과 (u1.txt L1657-1659)

    def _attribute_test_action(self, r: _Run, a: dict) -> None:
        s = r.s
        subj = self._actor(r, a["actor"])
        passed, sh, val = self._roll_attribute(subj, a["attribute"], a.get("dice"), "능력치 시험", a.get("lucky_charm"))
        if a.get("lucky_charm") is not None:
            r.emit("item_exhausted", f"{subj.name}: {a['lucky_charm']['item']} 눕힘 (자질시험 다시 굴림, 새 결과를 따름)", hero=subj.id, item=a["lucky_charm"]["item"])
        r.emit("attribute_test", f"{self._name(s, subj.id)}: {a['attribute']} 시험 " + ("자동 실패" if sh is None else f"방패 {sh} / 능력치 {val} → {'통과' if passed else '실패'}"),
               target=subj.id, attribute=a["attribute"], shields=sh, value=val, passed=passed)

    # --- 카드 효과 해석기 (공격 ctx 와 상관없는 카드 전용 효과)
    def _run_effects(self, r: _Run, items: list[dict], env: dict) -> None:
        for e in items:
            fn = getattr(self, "_fx_" + e["type"], None)
            if fn is None:
                raise RuleError(f"카드 효과 '{e['type']}' 은(는) 이 시점에 처리할 수 없습니다.")
            fn(r, e["params"], env)

    def _fx_attribute_test(self, r: _Run, p: dict, env: dict) -> None:
        hero, a = env["hero"], env["a"]
        attrs = p["attributes"]
        attr = attrs[0]
        if len(attrs) > 1:
            attr = a.get("attribute")
            if attr not in attrs:
                raise RuleError(f"시험할 능력치를 골라 주세요 (attribute: {' 또는 '.join(attrs)}).")
        lucky = None if env.get("rolled") else a.get("lucky_charm")
        passed, sh, val = env["rolled"] if env.get("rolled") else self._roll_attribute(hero, attr, a.get("test"), f"{hero.name} {attr} 시험", lucky)
        if lucky is not None:
            r.emit("item_exhausted", f"{hero.name}: {lucky['item']} 눕힘 (자질시험 다시 굴림, 새 결과를 따름)", hero=hero.id, item=lucky["item"])
        env["rolled"] = None
        r.emit("attribute_test", f"{hero.name}: {attr} 시험 방패 {sh} / 능력치 {val} → {'통과' if passed else '실패'} ({env['card']['name_ko']})",
               target=hero.id, attribute=attr, shields=sh, value=val, passed=passed, card=env["card"]["id"])
        self._run_effects(r, p.get("on_pass" if passed else "on_fail", []), env)

    def _fx_draw_overlord_card(self, r: _Run, p: dict, env: dict) -> None:
        for _ in range(int(p.get("count", 1))):
            self._draw_overlord(r, env["card"]["name_ko"])

    def _fx_suffer_damage(self, r: _Run, p: dict, env: dict) -> None:
        self._hurt(r, env["hero"], int(p["amount"]), f" ({env['card']['name_ko']})")

    def _fx_suffer_fatigue(self, r: _Run, p: dict, env: dict) -> None:
        self._suffer_fatigue(r, env["hero"], int(p["amount"]))

    def _fx_apply_condition(self, r: _Run, p: dict, env: dict) -> None:
        self._add_condition(r, env["hero"], p["condition"])

    def _fx_end_move_action(self, r: _Run, p: dict, env: dict) -> None:
        env["flags"]["end_move"] = True

    def _fx_lose_movement(self, r: _Run, p: dict, env: dict) -> None:
        # 이동 중 함정이면 _move 가 경로 계산 때 이미 점수를 깎았고, 잃을 점수가 없으면 lm_stun 을 켜 둠
        if env.get("lm_stun") and p.get("if_none_condition"):
            self._add_condition(r, env["hero"], p["if_none_condition"])

    def _fx_extra_action(self, r: _Run, p: dict, env: dict) -> None:
        m = env["monster"]
        r.emit("bonus_action_granted", f"{self._name(r.s, m.id)}: 추가 {'이동' if p['kind'] == 'move' else '공격'} 행동 1회", monster=m.id, kind=p["kind"], count=int(p.get("count", 1)))

    def _fx_fatigue_on_damage(self, r: _Run, p: dict, env: dict) -> None:
        r.emit("pain_word_set", "고통의 말: 이번 턴 영웅이 [체력]을 받을 때마다 추가로 [피로] 1", amount=int(p["amount"]))

    def _fx_control_hero(self, r: _Run, p: dict, env: dict) -> None:
        h = env["hero"]
        r.emit("hero_charmed", f"{h.name}: 이번 턴 오버로드가 조종 (control_hero → move/attack → end_control)", hero=h.id)

    def _fx_recover_all_health(self, r: _Run, p: dict, env: dict) -> None:
        t = env["target_hero"]
        if t.damage:
            r.emit("damage_changed", f"{t.name}: [체력] 모두 회복 ({t.damage})", target=t.id, delta=-t.damage)

    def _fx_recover_all_fatigue(self, r: _Run, p: dict, env: dict) -> None:
        t = env["target_hero"]
        if t.fatigue:
            r.emit("fatigue_changed", f"{t.name}: [피로] 모두 회복 ({t.fatigue})", target=t.id, delta=-t.fatigue)

    def _fx_remove_condition(self, r: _Run, p: dict, env: dict) -> None:
        t, cond = env["target_hero"], env["a"].get("condition")
        if cond not in t.conditions:
            raise RuleError(f"{t.name} 에게 제거할 상태 카드가 없습니다 (condition 으로 고른 상태: {cond!r}).")
        r.emit("condition_removed", f"{t.name}: {COND_KO[cond]} 상태 카드 제거", target=t.id, condition=cond)

    def _fx_discard(self, r: _Run, p: dict, env: dict) -> None:
        env["flags"]["discard"] = True

    def _fx_draw_shop_card(self, r: _Run, p: dict, env: dict) -> None:
        """보물 상자: 현재 막(1막만 데이터 있음)의 상점 카드 1장을 무작위로 — 무작위는 입력 덱 순서의 맨 위 카드."""
        s, h = r.s, env["hero"]
        cname = env["card"]["name_ko"]
        if not s.shop_on:
            r.emit("shop_card_unsupported", f"{h.name}: {cname} — 상점 덱이 입력되지 않아 상점 카드를 뽑지 않음", hero=h.id, card=env["card"]["id"], supported=False)
        elif not s.shop_deck:
            r.emit("shop_deck_empty", f"{h.name}: {cname} — 상점 덱이 비어 뽑을 카드가 없음 (규칙 원문 없음, 애매)", hero=h.id, card=env["card"]["id"])
        else:
            inst = s.shop_deck[0]
            c = self.static.shop_cards[self.static.card_id(inst)]
            r.emit("shop_card_drawn", f"{h.name}: 상점 카드 획득 ({c['name_ko']})", hero=h.id, card=inst)

    def _fx_noop(self, r: _Run, p: dict, env: dict) -> None:
        return None

    _fx_reroll = _fx_add_surge = _fx_grant_surge = _fx_item_attack = _fx_defense_bonus = _fx_noop

    # --- 오버로드 카드: 단독 플레이(턴 시작·몬스터 활성화 시점)
    def _play_overlord_card(self, r: _Run, a: dict) -> None:
        s = r.s
        self._need_phase(s, "overlord_turn")
        c = self._overlord_card(r, a.get("card"), ("overlord_start_of_turn", "overlord_activate_monster"))
        env: dict = {"a": a, "card": c, "flags": {}, "hero": None, "monster": None}
        target = a.get("target")
        if c["timing"] == "overlord_start_of_turn":
            if s.active or s.activated or s.control_done:
                raise RuleError("'당신의 턴이 시작할 때' 카드는 첫 몬스터를 활성화하기 전에만 플레이할 수 있습니다 (u1.txt L1103-1105).")
            if any(e["type"] == "attribute_test" for e in c["effects"]["apply"]):
                h = s.heroes.get(target)
                if h is None or h.knocked_out:
                    raise RuleError("지도 위의 영웅 하나를 target 으로 골라 주세요.")
                env["hero"] = h
            else:
                target = None
        else:
            if not s.active or s.active not in s.monsters or target != s.active:
                raise RuleError("지금 활성화 중인 몬스터를 target 으로 골라 주세요 (몬스터를 활성화할 때 플레이).")
            env["monster"] = s.monsters[target]
        self._play_overlord(r, a["card"], c, target, True, [])
        self._run_effects(r, c["effects"]["apply"], env)

    # --- 수색 카드: 행동/자기 턴 중 사용 (공격 중 시점의 카드는 attack 입력으로)
    def _use_search_card(self, r: _Run, a: dict) -> None:
        s = r.s
        self._need_phase(s, "hero_turn")
        h = r.hero(a["hero"])
        self._need_active(s, h.id)
        entry, c = self._hero_card(h, a.get("card"), ("action", "own_turn"))
        if any(e["type"] == "item_attack" for e in c["effects"]["apply"]):
            raise RuleError(f"'{c['name_ko']}' 은(는) attack 행동의 item_card 로 공격할 때 씁니다.")
        tid = a.get("target") or h.id
        t = r.hero(tid)
        if t.knocked_out or t.position is None or (t.id != h.id and chebyshev(h.position, t.position) > 1):
            raise RuleError("자기 자신이나 인접한 영웅을 골라 주세요.")
        if c["timing"] == "action":
            self._need_action(r, h, "use_card")
            self._spend_action(r, h, c["name_ko"])
        elif h.knocked_out:
            raise RuleError("쓰러진 영웅은 쓸 수 없습니다.")
        self._flip(r, h, entry["id"], c)
        env = {"a": a, "card": c, "flags": {}, "hero": h, "target_hero": t}
        self._run_effects(r, c["effects"]["apply"], env)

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
