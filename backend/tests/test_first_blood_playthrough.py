"""First Blood 완주 시나리오 (엔진 동결 게이트).

실제 87칸 지도에서 말 순간이동(put)이나 체력 직접 조작 없이,
합법 행동만으로 영웅 승리와 오버로드 승리를 각각 끝까지 진행한다.
주사위는 눈 선택 입력으로 고정한다. 몬스터/영웅 한쪽은 일부러
공격하지 않으므로 밸런스 검증이 아니라 완주 가능성 검증이다.
"""
import heapq
from collections import deque

from app.engine import Engine, QuestMap, RuleError, load_static, replay

PAIRS = [("grisban_the_thirsty", "berserker"),
         ("jain_fairwood", "wildlander"),
         ("avric_albright", "disciple")]


class Game:
    def __init__(self):
        self.static = load_static()
        self.qmap = QuestMap.from_quest(self.static.quests["first_blood"])
        self.eng = Engine(self.static, self.qmap)
        heroes = [{"hero_id": h, "class_id": c, "position": p}
                  for (h, c), p in zip(PAIRS, [(9, 9), (10, 9), (9, 10)])]
        monsters = [{"group": "goblin_archer", "rank": r, "position": p}
                    for r, p in [("minion", (10, 5)), ("minion", (11, 5)),
                                 ("minion", (10, 6)), ("master", (11, 6))]]
        monsters.append({"group": "ettin", "rank": "master", "position": (5, 0)})
        markers = [m for m in self.static.quests["first_blood"]["map"]["search_markers"]["markers"]
                   if m["min_heroes"] <= len(PAIRS)]
        self.s, events = self.eng.new_game(
            heroes, monsters, mauler="ettin_1",
            search_tokens=[{"pos": tuple(m["pos"])} for m in markers])
        self.events = list(events)
        self.actions = []

    def apply(self, action):
        self.s, events = self.eng.apply(self.s, action)
        self.events.extend(events)
        self.actions.append(action)

    def assert_replay(self):
        assert replay(self.events).to_dict() == self.s.to_dict()

    # ---------------------------------------------------------- 영웅 쪽
    def _weapon(self, hid):
        hero = self.s.heroes[hid]
        for iid in hero.equipment:
            item = self.eng._item(hero, iid)
            if item and item.get("attack_type") in ("melee", "ranged"):
                return iid, item
        raise AssertionError("무기가 없음")

    def _attack_mauler(self, hid):
        iid, item = self._weapon(hid)
        faces = {"blue": 4, "red": 6, "yellow": 6}   # 고정된 좋은 눈
        return {"type": "attack", "actor": hid, "target": "ettin_1", "weapon": iid,
                "dice": [{"die": c, "face": faces[c]} for c in item["attack"]],
                "defense": [{"die": c, "face": 1}
                            for c in self.s.monsters["ettin_1"].defense]}

    def _can_attack_mauler(self, hid):
        try:
            self.eng.apply(self.s, self._attack_mauler(hid))
            return True
        except RuleError:
            return False

    def _move_hero_toward_mauler(self, hid):
        hero = self.s.heroes[hid]
        start, mp = hero.position, hero.speed
        figs = self.eng._figures(self.s)
        targets = self.s.monsters["ettin_1"].cells
        best, parent, queue = {start: 0}, {}, deque([start])
        while queue:
            cur = queue.popleft()
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if dx == dy == 0:
                        continue
                    p = (cur[0] + dx, cur[1] + dy)
                    if not self.qmap.passable(p):
                        continue
                    occ = figs.get(p)
                    if occ and occ in self.s.monsters:
                        continue
                    cost = best[cur] + self.qmap.step_cost(p)
                    if cost > mp or cost >= best.get(p, 999):
                        continue
                    best[p], parent[p] = cost, cur
                    queue.append(p)

        def dist(p):
            return min(max(abs(p[0] - t[0]), abs(p[1] - t[1])) for t in targets)

        cells = [p for p in best if p != start and p not in figs]
        if not cells:
            return False
        _, item = self._weapon(hid)
        if item["attack_type"] == "ranged":
            cells.sort(key=lambda p: (0 if 2 <= dist(p) <= 4 else 1,
                                      abs(dist(p) - 3), best[p]))
        else:
            cells.sort(key=lambda p: (dist(p), best[p]))
            if dist(cells[0]) >= dist(start):
                return False
        path = [cells[0]]
        while parent[path[-1]] != start:
            path.append(parent[path[-1]])
        self.apply({"type": "move", "actor": hid,
                    "path": [list(p) for p in reversed(path)]})
        return True

    def hero_turn_attacking_mauler(self, hid):
        self.apply({"type": "start_turn", "hero": hid})
        for _ in range(4):
            if self.s.phase == "ended" or self.s.actions_left <= 0:
                break
            if self._can_attack_mauler(hid):
                self.apply(self._attack_mauler(hid))
                continue
            if self._move_hero_toward_mauler(hid):
                continue
            break
        if self.s.phase != "ended" and self.s.active == hid:
            self.apply({"type": "end_turn", "hero": hid})

    # ---------------------------------------------------------- 오버로드 쪽
    def _move_goblin_to_exit(self, mid):
        monster = self.s.monsters[mid]
        start, mp = monster.position, monster.speed
        figs = self.eng._figures(self.s)
        exits = set(self.qmap.exit_cells)
        best, parent, pq = {start: 0}, {}, [(0, start)]
        while pq:
            cost, cur = heapq.heappop(pq)
            if cost != best.get(cur):
                continue
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if dx == dy == 0:
                        continue
                    p = (cur[0] + dx, cur[1] + dy)
                    if not self.qmap.passable(p):
                        continue
                    occ = figs.get(p)
                    if occ and occ != mid:
                        continue
                    new_cost = cost + self.qmap.step_cost(p)
                    if new_cost >= best.get(p, 999):
                        continue
                    best[p], parent[p] = new_cost, cur
                    heapq.heappush(pq, (new_cost, p))
        reachable = [e for e in exits if e in best and e not in figs]
        if not reachable:
            return False
        dest = min(reachable, key=lambda e: best[e])
        full = [dest]
        while parent[full[-1]] != start:
            full.append(parent[full[-1]])
        path, cost = [], 0
        for p in reversed(full):
            step = self.qmap.step_cost(p)
            if cost + step > mp:
                break
            path.append(p)
            cost += step
        if not path:
            return False
        action = {"type": "move", "actor": mid, "path": [list(p) for p in path]}
        if path[-1] in exits and cost + 1 <= mp:
            action["exit_map"] = True
        self.apply(action)
        return True

    def overlord_turn(self, goblins_escape=False):
        for mid in list(self.s.monsters):
            if self.s.phase == "ended" or mid not in self.s.monsters:
                continue
            self.apply({"type": "activate_monster", "monster": mid})
            if goblins_escape and self.s.monsters[mid].group == "goblin_archer":
                for _ in range(2):
                    if mid not in self.s.monsters or self.s.actions_left <= 0:
                        break
                    if self.s.monsters[mid].position in self.qmap.exit_cells:
                        self.apply({"type": "move", "actor": mid,
                                    "path": [], "exit_map": True})
                        break
                    if not self._move_goblin_to_exit(mid):
                        break
            if mid in self.s.monsters and self.s.active == mid:
                self.apply({"type": "end_activation", "monster": mid})
        if self.s.phase == "ended":
            return
        reinforcement = None
        goblins = [m for m in self.s.monsters.values() if m.group == "goblin_archer"]
        if len(goblins) < 4:   # 영웅 3명 고블린 무리 제한: 부하 3 + 두목 1
            figs = self.eng._figures(self.s)
            for cell in sorted(self.qmap.region("wild_garden")):
                if cell not in figs:
                    reinforcement = {"group": "goblin_archer", "rank": "minion",
                                     "position": list(cell)}
                    break
        action = {"type": "end_overlord_turn"}
        if reinforcement:
            action["reinforcement"] = reinforcement
        self.apply(action)


def test_first_blood_heroes_win_playthrough():
    game = Game()
    assert len(game.s.search_tokens) == 3
    for _ in range(10):
        for hid, _ in PAIRS:
            if game.s.phase == "ended":
                break
            game.hero_turn_attacking_mauler(hid)
        if game.s.phase == "ended":
            break
        game.overlord_turn(goblins_escape=False)   # 몬스터는 공격하지 않음
    assert game.s.phase == "ended" and game.s.winner == "heroes"
    assert "ettin_1" not in game.s.monsters
    game.assert_replay()


def test_first_blood_overlord_wins_playthrough():
    game = Game()
    for _ in range(10):
        for hid, _ in PAIRS:   # 영웅은 아무것도 하지 않음
            game.apply({"type": "start_turn", "hero": hid})
            game.apply({"type": "end_turn", "hero": hid})
        game.overlord_turn(goblins_escape=True)
        if game.s.phase == "ended":
            break
    assert game.s.phase == "ended" and game.s.winner == "overlord"
    assert game.s.overlord_fatigue_tokens == 5
    game.assert_replay()
