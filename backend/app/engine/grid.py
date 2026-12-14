"""지도(격자) 추상화. 실제 First Blood 지도는 아직 없어서 GridMap 을 갈아 끼울 수 있게 둔다.

GridMap 은 칸 좌표 (x, y) 기준으로 다음만 알려 주면 된다.
- passable(pos): 지도 안이고 장애물이 아닌가
- step_cost(pos): 그 칸에 들어가는 이동 점수 (기본 1, 물 2)
- region(name): 지도조각/구역 이름 -> 칸 집합 (퀘스트 JSON 의 region_id)
- exit_cells: 지도 밖으로 나갈 수 있는 가장자리 칸
- distance(a, b): 사거리 계산용 칸 수 (인접 = 1)
- line_of_sight(a, b, blocked): 시야선
RectGrid 는 테스트·임시용 사각형 지도다.
"""
from __future__ import annotations

from fractions import Fraction
from typing import Iterable

Pos = tuple[int, int]


def chebyshev(a: Pos, b: Pos) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


class GridMap:
    """지도 인터페이스(기본 구현은 모두 NotImplemented)."""

    def passable(self, pos: Pos) -> bool:
        raise NotImplementedError

    def step_cost(self, pos: Pos) -> int:
        return 1

    def region(self, name: str) -> frozenset[Pos]:
        return frozenset()

    @property
    def exit_cells(self) -> frozenset[Pos]:
        return frozenset()

    def distance(self, a: Pos, b: Pos) -> int:
        return chebyshev(a, b)

    def los_walls(self) -> set:
        """시야를 막는 지도 요소(장애물 칸, 지도 밖 칸)."""
        return set()

    def line_of_sight(self, a: Pos, b: Pos, blocked: Iterable[Pos]) -> bool:
        """룰북 '시야선': 한 칸의 모서리에서 다른 칸의 모서리로 막힌 칸을 지나지 않는 직선이 있으면 보인다.
        막힌 칸의 가장자리를 따라가면 막힘, 모서리 한 점만 스치면 통과. 인접 칸은 항상 보인다."""
        if chebyshev(a, b) <= 1:
            return True
        walls = {tuple(p) for p in blocked} | set(self.los_walls())
        walls.discard(a)
        walls.discard(b)
        for ca in ((a[0] + i, a[1] + j) for i in (0, 1) for j in (0, 1)):
            for cb in ((b[0] + i, b[1] + j) for i in (0, 1) for j in (0, 1)):
                p = (Fraction(ca[0]), Fraction(ca[1]))
                q = (Fraction(cb[0]), Fraction(cb[1]))
                if all(self._free(p, q, w) for w in walls):
                    return True
        return False


    @staticmethod
    def _free(p, q, w: Pos) -> bool:
        hit = _clip(p, q, w[0], w[1])
        if hit is None:
            return True
        t0, t1 = hit
        if t0 == t1:  # 한 점만 닿음: 그 점이 칸의 모서리면 통과
            x = p[0] + (q[0] - p[0]) * t0
            y = p[1] + (q[1] - p[1]) * t0
            return x in (w[0], w[0] + 1) and y in (w[1], w[1] + 1)
        return False


def _clip(p: tuple[Fraction, Fraction], q: tuple[Fraction, Fraction], cx: int, cy: int):
    """선분 p-q 와 닫힌 정사각형 [cx,cx+1]x[cy,cy+1] 의 교차 구간 (t0, t1) 또는 None."""
    t0, t1 = Fraction(0), Fraction(1)
    for lo, hi, p0, d in ((cx, cx + 1, p[0], q[0] - p[0]), (cy, cy + 1, p[1], q[1] - p[1])):
        if d == 0:
            if p0 < lo or p0 > hi:
                return None
            continue
        ta, tb = Fraction(lo - p0) / d, Fraction(hi - p0) / d
        if ta > tb:
            ta, tb = tb, ta
        t0, t1 = max(t0, ta), min(t1, tb)
        if t0 > t1:
            return None
    return t0, t1


class RectGrid(GridMap):
    """width x height 사각형 지도. obstacles 는 막힌 칸, water 는 이동 점수 2."""

    def __init__(self, width: int, height: int, obstacles: Iterable[Pos] = (), water: Iterable[Pos] = (),
                 regions: dict[str, Iterable[Pos]] | None = None, exits: Iterable[Pos] = ()):
        self.width, self.height = width, height
        self.obstacles = frozenset(tuple(p) for p in obstacles)
        self.water = frozenset(tuple(p) for p in water)
        self._regions = {k: frozenset(tuple(p) for p in v) for k, v in (regions or {}).items()}
        self._exits = frozenset(tuple(p) for p in exits)

    def passable(self, pos: Pos) -> bool:
        return 0 <= pos[0] < self.width and 0 <= pos[1] < self.height and pos not in self.obstacles

    def step_cost(self, pos: Pos) -> int:
        return 2 if pos in self.water else 1

    def region(self, name: str) -> frozenset[Pos]:
        return self._regions.get(name, frozenset())

    def los_walls(self) -> set:
        return set(self.obstacles)

    @property
    def exit_cells(self) -> frozenset[Pos]:
        return self._exits


class QuestMap(GridMap):
    """퀘스트 JSON 의 map 항목(칸 목록 + 지도조각 id)으로 만드는 실제 지도.

    - 칸 집합 밖의 칸은 지도 밖(이동 불가, 시야를 막음)
    - 물 칸은 들어갈 때 이동 점수 2 (룰북 user/u1.txt L2016-2023)
    - 구역(region): 8A/12A/... 지도조각 id, areas 의 이름(fire_pit, wild_garden, exit, entrance)
    """

    def __init__(self, cells: dict, water=(), obstacles=(), regions=None, exits=()):
        self.cells = dict(cells)                      # (x, y) -> 지도조각 id
        self.water = frozenset(tuple(p) for p in water)
        self.obstacles = frozenset(tuple(p) for p in obstacles)
        self._regions = {k: frozenset(tuple(p) for p in v) for k, v in (regions or {}).items()}
        self._exits = frozenset(tuple(p) for p in exits)
        xs = [c[0] for c in self.cells]; ys = [c[1] for c in self.cells]
        self._box = (min(xs) - 1, max(xs) + 1, min(ys) - 1, max(ys) + 1)

    @classmethod
    def from_quest(cls, data: dict) -> "QuestMap":
        m = data["map"]
        cells = {tuple(c["pos"]): c["tile"] for c in m["cells"]}
        regions: dict[str, set] = {}
        for pos, tile in cells.items():
            regions.setdefault(tile, set()).add(pos)
        for name, area in m.get("areas", {}).items():
            regions[name] = {tuple(c) for c in area["cells"]}
        return cls(cells, water=m["terrain"]["water"]["cells"], obstacles=m["terrain"]["obstacles"]["cells"],
                   regions=regions, exits=m["exit"]["edge_cells"])

    def passable(self, pos: Pos) -> bool:
        return tuple(pos) in self.cells and tuple(pos) not in self.obstacles

    def step_cost(self, pos: Pos) -> int:
        return 2 if tuple(pos) in self.water else 1

    def region(self, name: str) -> frozenset[Pos]:
        return self._regions.get(name, frozenset())

    @property
    def exit_cells(self) -> frozenset[Pos]:
        return self._exits

    def los_walls(self) -> set:
        x0, x1, y0, y1 = self._box
        outside = {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1) if (x, y) not in self.cells}
        return outside | set(self.obstacles)
