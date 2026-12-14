"""엔진 테스트 공용: 작은 사각형 지도 + 게임 만들기 도우미."""
import pytest

from app.engine import Engine, RectGrid, load_static

ENTRANCE = [(0, 6), (1, 6), (0, 7), (1, 7)]
FIRE_PIT = [(x, y) for x in range(8, 13) for y in range(0, 4)]
ETTIN_ANCHORS = [(8, 0), (10, 0), (8, 2), (10, 2)]   # 에틴은 2x2 거대 몬스터
WILD_GARDEN = [(x, y) for x in range(11, 14) for y in range(4, 7)]
EXIT = (13, 0)


@pytest.fixture(scope="session")
def static():
    return load_static()


@pytest.fixture
def grid():
    return RectGrid(14, 8, obstacles=[(6, 2), (6, 3)], water=[(5, 4), (5, 5)],
                    regions={"entrance": ENTRANCE, "fire_pit": FIRE_PIT, "wild_garden": WILD_GARDEN},
                    exits=[EXIT])


@pytest.fixture
def engine(static, grid):
    return Engine(static, grid)


def build(engine, pairs, mauler="ettin_1", **kw):
    """pairs: [(hero_id, class_id)] -> (state, events). 몬스터는 무리 구성대로 자동 배치."""
    n = len(pairs)
    heroes = [{"hero_id": h, "class_id": c, "position": ENTRANCE[i]} for i, (h, c) in enumerate(pairs)]
    cells_of = {"goblin_archer": WILD_GARDEN, "ettin": ETTIN_ANCHORS}
    monsters = []
    for g in ("goblin_archer", "ettin"):
        mn, ms = engine.static.group_limit(g, n)
        ranks = ["minion"] * mn + ["master"] * ms
        for i, rank in enumerate(ranks):
            monsters.append({"group": g, "rank": rank, "position": cells_of[g][i]})
    kw.setdefault("search_tokens", [{"pos": (2, 2)}])
    return engine.new_game(heroes, monsters, mauler=mauler, **kw)


@pytest.fixture
def game2(engine):
    """영웅 2명: 그리스반(광전사) + 제인(와일드랜더)."""
    s, _ = build(engine, [("grisban_the_thirsty", "berserker"), ("jain_fairwood", "wildlander")])
    return s


def put(s, actor_id, pos):
    """테스트용: 말을 직접 옮긴다 (상태 복사본 수정)."""
    a = s.heroes.get(actor_id) or s.monsters.get(actor_id)
    a.position = pos
    if actor_id in s.monsters:   # 거대 몬스터는 pos 를 좌상단 칸으로 보고 점유 칸을 다시 만든다
        w, h = a.footprint
        a.cells = [(pos[0] + i, pos[1] + j) for j in range(h) for i in range(w)]


def do(engine, s, **action):
    """행동 하나를 적용하고 새 상태만 돌려준다."""
    return engine.apply(s, action)[0]


def to_overlord_turn(engine, s):
    """모든 영웅이 바로 턴을 끝내고 오버로드 턴으로."""
    for h in list(s.heroes):
        if h not in s.done_heroes:
            s = do(engine, s, type="start_turn", hero=h)
            s = do(engine, s, type="end_turn", hero=h)
    return s
