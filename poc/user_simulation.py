"""가상 사용자 3명이 실제로 한 판을 돌리는 시나리오 시뮬레이션.

실제 사용자와 같은 경로만 쓴다: HTTP API + WebSocket + 정적 카탈로그.
엔진 내부 객체는 건드리지 않는다. 각 플레이어는 자기 영웅을 조작하고,
이동 경로 계산(BFS)은 프론트엔드 gameHelpers와 같은 방식으로 한다.

실행: backend 폴더에서
  python ../poc/user_simulation.py
"""
from __future__ import annotations

import json
import random
import sys
import time
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from app.api.service import GameService  # noqa: E402
from app.db.repository import InMemorySessionRepository  # noqa: E402
from app.main import create_app  # noqa: E402
from app.overlord import HeuristicSelector  # noqa: E402

HEROES_3 = [
    {"hero_id": "grisban_the_thirsty", "class_id": "berserker"},
    {"hero_id": "jain_fairwood", "class_id": "wildlander"},
    {"hero_id": "avric_albright", "class_id": "disciple"},
]
DIE_FACES = {"blue": 6, "red": 6, "yellow": 6, "green": 6, "brown": 6, "gray": 6, "black": 6}


class SimulatedPlayer:
    """폰으로 접속한 플레이어 한 명. 자기 영웅만 조작한다."""

    def __init__(self, client: TestClient, session_id: int, hero_id: str, catalog: dict, rng: random.Random, role: str = "striker"):
        self.role = role
        self.client = client
        self.sid = session_id
        self.hero_id = hero_id
        self.catalog = catalog
        self.rng = rng
        self.cells = {(c["x"], c["y"]): c for c in catalog["map"]["cells"]}
        self.errors: list[str] = []
        self.actions_done = 0

    def state(self) -> dict:
        return self.client.get(f"/api/sessions/{self.sid}").json()["state"]

    def act(self, action: dict) -> bool:
        res = self.client.post(f"/api/sessions/{self.sid}/actions", json={"action": action})
        if res.status_code == 200:
            self.actions_done += 1
            return True
        self.errors.append(f"{action['type']}: {res.json().get('detail', res.status_code)}")
        return False

    def weapon(self, hero: dict) -> tuple[str, dict] | None:
        items = {}
        for cls in self.catalog.get("classes", []):
            for i in cls.get("starting_equipment", []):
                if isinstance(i, dict) and i.get("id"):
                    items[i["id"]] = i
        for i in self.catalog.get("equipment", []):
            if isinstance(i, dict) and i.get("id"):
                items[i["id"]] = i
        for iid in hero.get("equipment", []):
            item = items.get(iid)
            if item and item.get("attack_type") in ("melee", "ranged"):
                return iid, item
        return None

    def bfs_path(self, state: dict, start: tuple, goal_cells: list[tuple], mp: int) -> list[list[int]] | None:
        occupied = set()
        for h in state["heroes"].values():
            if h["id"] != self.hero_id and h.get("position"):
                occupied.add(tuple(h["position"]))
        monster_cells = set()
        for m in state["monsters"].values():
            for c in m.get("cells") or [m["position"]]:
                monster_cells.add(tuple(c))
        best = {start: 0}
        parent: dict = {}
        queue = deque([start])
        while queue:
            cur = queue.popleft()
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if dx == dy == 0:
                        continue
                    p = (cur[0] + dx, cur[1] + dy)
                    cell = self.cells.get(p)
                    if not cell or cell.get("terrain") == "blocked" or p in monster_cells:
                        continue
                    cost = best[cur] + (2 if cell.get("terrain") == "water" else 1)
                    if cost > mp or cost >= best.get(p, 999):
                        continue
                    best[p], parent[p] = cost, cur
                    queue.append(p)

        def dist(p):
            return min(max(abs(p[0] - t[0]), abs(p[1] - t[1])) for t in goal_cells)

        candidates = [p for p in best if p != start and p not in occupied]
        if not candidates:
            return None
        candidates.sort(key=lambda p: (dist(p), best[p]))
        if dist(candidates[0]) >= dist(start):
            return None
        path = [candidates[0]]
        while parent[path[-1]] != start:
            path.append(parent[path[-1]])
        return [list(p) for p in reversed(path)]

    def try_attack(self, state: dict) -> bool:
        hero = state["heroes"][self.hero_id]
        found = self.weapon(hero)
        if not found:
            return False
        iid, item = found
        # 가장 가까운 몬스터부터 공격 시도 (사거리·시야는 서버가 판정)
        exits = [tuple(c) for c in self.catalog["map"].get("exit_cells", [])]
        def threat(m):
            cells = m.get("cells") or [m["position"]]
            dist_hero = min(max(abs(hero["position"][0] - c[0]), abs(hero["position"][1] - c[1])) for c in cells)
            dist_exit = min((max(abs(e[0] - c[0]), abs(e[1] - c[1])) for c in cells for e in exits), default=99)
            # 출구에 가까운 탈출 몬스터를 먼저, 그다음 마울러, 그다음 가까운 몬스터
            # 차단 담당은 고블린을, 나머지는 마울러를 노린다
            if self.role == "blocker" and m.get("group") == "goblin_archer":
                priority = 0
            elif m.get("group") == "goblin_archer" and dist_exit <= 2:
                priority = 0
            elif m.get("is_mauler"):
                priority = 1
            elif m.get("group") == "goblin_archer":
                priority = 2
            else:
                priority = 3
            return (priority, dist_exit if priority == 0 else dist_hero)
        monsters = sorted(state["monsters"].values(), key=threat)
        for m in monsters:
            dice = [{"die": c, "face": self.rng.randint(1, DIE_FACES.get(c, 6))}
                    for c in item.get("attack", ["blue"])]
            defense = [{"die": c, "face": self.rng.randint(1, DIE_FACES.get(c, 6))}
                       for c in m.get("defense", [])]
            # 굴린 서지를 무기 서지 능력에 쓴다 (피해 우선, 남으면 피로 회복)
            surge_total = 0
            miss = False
            for d in dice:
                face = next((f for f in self.catalog["dice"][d["die"]]["faces"]
                             if f["face"] == d["face"]), {})
                surge_total += face.get("surge", 0)
                miss = miss or bool(face.get("miss"))
            surges = []
            if not miss and surge_total:
                abilities = [a for a in item.get("abilities", [])
                             if (a.get("effects") or {}).get("trigger") == "on_surge"]
                for idx, a in enumerate(abilities):
                    if len(surges) >= surge_total:
                        break
                    surges.append(a.get("id") or f"{iid}:surge:{idx}")
                while len(surges) < surge_total:
                    surges.append("recover_fatigue")
            action = {"type": "attack", "actor": self.hero_id, "target": m["id"],
                      "weapon": iid, "dice": dice, "defense": defense}
            if surges:
                action["surges"] = surges
            if self.act(action):
                return True
        return False

    def take_turn(self) -> None:
        if not self.act({"type": "start_turn", "hero": self.hero_id}):
            return
        for _ in range(4):
            state = self.state()
            if state.get("winner") or state["phase"] != "hero_turn" or state.get("active") != self.hero_id:
                break
            if state.get("actions_left", 0) <= 0:
                # 행동이 떨어지면 영웅 위업으로 한 번 더 움직인다
                hero_now = state["heroes"][self.hero_id]
                if not hero_now.get("heroic_feat_used"):
                    action = {"type": "use_heroic_feat", "hero": self.hero_id}
                    if self.hero_id == "avric_albright":
                        action["dice"] = [{"die": "red", "face": self.rng.randint(1, 6)}
                                           for _ in range(2)]
                    if self.act(action):
                        continue
                break
            hero = state["heroes"][self.hero_id]
            if hero.get("knocked_out") or not hero.get("position"):
                # 쓰러진 영웅은 일어서기 시도, 안 되면 턴 종료
                dice = [{"die": "red", "face": self.rng.randint(1, 6)} for _ in range(2)]
                if not self.act({"type": "stand_up", "hero": self.hero_id, "dice": dice}):
                    # 토큰 칸이 막혀 있으면 주변 빈 칸을 골라 재시도
                    token = hero.get("ko_position") or hero.get("position")
                    if token:
                        occupied = {tuple(h["position"]) for h in state["heroes"].values() if h.get("position")}
                        occupied |= {tuple(c) for m in state["monsters"].values()
                                     for c in (m.get("cells") or [m["position"]])}
                        for dx in (-1, 0, 1):
                            for dy in (-1, 0, 1):
                                pos = [token[0] + dx, token[1] + dy]
                                if tuple(pos) not in occupied and tuple(pos) in self.cells:
                                    if self.act({"type": "stand_up", "hero": self.hero_id,
                                                 "dice": dice, "position": pos}):
                                        dx = dy = 99
                                        break
                            if dx == 99:
                                break
                break
            ko_ally = next((h for h in state["heroes"].values()
                            if h["id"] != self.hero_id and h.get("knocked_out")), None)
            if ko_ally and self.act({"type": "revive", "hero": self.hero_id, "target": ko_ally["id"],
                                     "dice": [{"die": "red", "face": self.rng.randint(1, 6)} for _ in range(2)]}):
                continue
            hero_now = state["heroes"][self.hero_id]
            if hero_now.get("position"):
                for token in state.get("search_tokens", []):
                    pos = token.get("pos") or token.get("position")
                    if pos and max(abs(pos[0]-hero_now["position"][0]),
                                   abs(pos[1]-hero_now["position"][1])) <= 1:
                        if self.act({"type": "search", "hero": self.hero_id, "pos": list(pos)}):
                            break
                else:
                    pass
            hero_now = state["heroes"][self.hero_id]
            # 상태 이상 버리기 (기절·이동불가)
            if any(c in hero_now.get("conditions", []) for c in ("stunned", "immobilized")):
                if self.act({"type": "discard_condition", "actor": self.hero_id}):
                    continue
            # 수색 카드(포션) 사용: 체력이 절반 이하일 때
            hp_left = hero_now.get("max_health", 0) - hero_now.get("damage", 0)
            if hp_left * 2 <= hero_now.get("max_health", 0):
                for card in hero_now.get("search_cards", []):
                    if not card.get("flipped") and self.act(
                            {"type": "use_search_card", "hero": self.hero_id, "card": card["id"]}):
                        break
            # 수색으로 얻은 무기 장착 시도
            for iid in hero_now.get("equipment", []):
                self.act({"type": "equip", "hero": self.hero_id, "item": iid})
            # 시작 기술 사용 시도 (조건이 안 맞으면 서버가 거절하고 넘어간다)
            hero_cls = state["heroes"][self.hero_id].get("class_id")
            cls = next((c for c in self.catalog.get("classes", []) if c["id"] == hero_cls), {})
            for skill in cls.get("starting_skills", []):
                sid = skill.get("id") if isinstance(skill, dict) else skill
                if sid and self.act({"type": "use_skill", "hero": self.hero_id, "skill_id": sid}):
                    break
            if self.try_attack(state):
                continue
            if self.role == "blocker":
                focus = [m for m in state["monsters"].values() if m.get("group") == "goblin_archer"]
            else:
                focus = [m for m in state["monsters"].values() if m.get("is_mauler")]
            targets = [tuple(c) for m in (focus or list(state["monsters"].values()))
                       for c in (m.get("cells") or [m["position"]])]
            path = self.bfs_path(state, tuple(hero["position"]), targets,
                                 state.get("movement_points", 0) or hero.get("speed", 4))
            if not path:
                # 피로가 가득하면 휴식으로 회복
                if hero.get("fatigue", 0) >= hero.get("stamina", 0) and \
                        self.act({"type": "rest", "hero": self.hero_id}):
                    continue
                # 피로를 써서라도 마울러에게 붙는다
                if hero.get("fatigue", 0) < hero.get("stamina", 0) and \
                        self.act({"type": "gain_movement", "actor": self.hero_id, "fatigue": 1}):
                    continue
                break
            if not self.act({"type": "move", "actor": self.hero_id, "path": path}):
                break
        state = self.state()
        if not state.get("winner") and state.get("active") == self.hero_id:
            self.act({"type": "end_turn", "hero": self.hero_id})


def main(personality: str | None = None, seed: int = 20261215) -> dict:
    rng = random.Random(seed)
    svc = GameService(repo=InMemorySessionRepository(), overlord_selector=HeuristicSelector(personality_name=personality, seed=seed))
    client = TestClient(create_app(service=svc))
    catalog = client.get("/api/static").json()

    t0 = time.perf_counter()
    sid = client.post("/api/sessions", json={"heroes": HEROES_3, "seed": 42}).json()["session_id"]
    setup_s = time.perf_counter() - t0

    roles = ["striker", "blocker", "striker"]
    players = [SimulatedPlayer(client, sid, h["hero_id"], catalog, rng, role=roles[i]) for i, h in enumerate(HEROES_3)]
    report = {"personality": personality or "balanced", "seed": seed, "setup_s": round(setup_s, 3), "rounds": [], "rule_chat": None, "reconnect_ok": None}

    with client.websocket_connect(f"/ws/{sid}") as ws1, \
            client.websocket_connect(f"/ws/{sid}") as ws2, \
            client.websocket_connect(f"/ws/{sid}") as ws3:
        syncs = [ws.receive_json() for ws in (ws1, ws2, ws3)]
        assert all(m["type"] == "sync" for m in syncs)

        for round_no in range(1, 31):
            state = client.get(f"/api/sessions/{sid}").json()["state"]
            if state.get("winner"):
                break
            t_round = time.perf_counter()
            for player in players:
                st = client.get(f"/api/sessions/{sid}").json()["state"]
                if st.get("winner") or st["phase"] != "hero_turn":
                    break
                if st["heroes"][player.hero_id].get("activated"):
                    continue
                player.take_turn()
            st = client.get(f"/api/sessions/{sid}").json()["state"]
            overlord_s = None
            decisions = 0
            if not st.get("winner") and st["phase"] == "overlord_turn":
                t_ov = time.perf_counter()
                ov = client.post(f"/api/sessions/{sid}/overlord-turn",
                                 json={"seed": 42})
                overlord_s = round(time.perf_counter() - t_ov, 3)
                decisions = len(ov.json()["decisions"])
            st = client.get(f"/api/sessions/{sid}").json()["state"]
            report["rounds"].append({
                "round": round_no,
                "round_s": round(time.perf_counter() - t_round, 3),
                "overlord_s": overlord_s,
                "decisions": decisions,
                "tokens": st.get("overlord_fatigue_tokens"),
                "monsters_left": len(st["monsters"]),
            })
            if round_no == 2:
                # 플레이 중 룰 질문 (StubRAG 없는 환경에서는 실제 RAG 경로 확인용)
                res = client.post("/api/chat/rules", json={"question": "시야선은 어떻게 확인하나요?"})
                report["rule_chat"] = {"status": res.status_code,
                                       "abstained": res.json().get("abstained")}
            if st.get("winner"):
                break

    # 한 명 재접속해 상태가 같은지 확인
    before = client.get(f"/api/sessions/{sid}").json()["state"]
    with client.websocket_connect(f"/ws/{sid}") as ws:
        msg = ws.receive_json()
    report["reconnect_ok"] = msg["state"] == before
    final = client.get(f"/api/sessions/{sid}").json()["state"]
    # 종료 시 플레이 일지 완성본을 만들어 노션에 올린다
    fin = client.post(f"/api/sessions/{sid}/play-log/finalize")
    report["play_log"] = fin.json().get("notion") if fin.status_code == 200 else {"uploaded": False}
    report["winner"] = final.get("winner")
    report["final_round"] = final["round"]
    report["players"] = [
        {"hero": p.hero_id, "actions": p.actions_done, "errors": len(p.errors),
         "error_samples": p.errors[:3]}
        for p in players
    ]
    return report


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=2))
