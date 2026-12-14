"""첫 피 실제 지도(QuestMap): 칸 집합, 물 이동 점수, 시야선, 입구 시작, 출구 탈출, 수색 마커."""
import pytest

from app.engine import Engine, QuestMap, RuleError, load_static
from conftest import do, put, to_overlord_turn

G, J = "grisban_the_thirsty", "jain_fairwood"


@pytest.fixture
def qmap(static):
    return QuestMap.from_quest(static.quests["first_blood"])


@pytest.fixture
def qengine(static, qmap):
    return Engine(static, qmap)


def err(engine, s, **a):
    with pytest.raises(RuleError) as e:
        engine.apply(s, a)
    return str(e.value)


def qbuild(engine, n=2):
    pairs = [(G, "berserker"), (J, "wildlander"), ("avric_albright", "disciple"), ("widow_tarha", "necromancer")][:n]
    ent = [(9, 9), (10, 9), (9, 10), (10, 10)]
    heroes = [{"hero_id": h, "class_id": c, "position": ent[i]} for i, (h, c) in enumerate(pairs)]
    monsters = []
    cells = {"goblin_archer": [(10, 5), (11, 5), (10, 6), (11, 6), (9, 5)], "ettin": [(5, 0), (7, 0), (5, 2)]}      # 에틴은 2x2: position 은 좌상단 칸
    cur = {"goblin_archer": 0, "ettin": 0}
    for g in ("goblin_archer", "ettin"):
        mn, ms = engine.static.group_limit(g, n)
        for rank, cnt in (("minion", mn), ("master", ms)):
            for _ in range(cnt):
                monsters.append({"group": g, "rank": rank, "position": cells[g][cur[g]]})
                cur[g] += 1
    return engine.new_game(heroes, monsters, mauler="ettin_1")


def test_map_cells_and_regions(qmap):
    assert len(qmap.cells) == 87
    assert qmap.cells[(5, 0)] == "8A" and qmap.cells[(1, 1)] == "EX" and qmap.cells[(12, 5)] == "E3"
    assert len(qmap.region("fire_pit")) == 18 and len(qmap.region("wild_garden")) == 12      # 8A+E1, 26A+E3
    assert {(4, 1), (4, 2)} <= qmap.region("fire_pit") and {(12, 5), (12, 6)} <= qmap.region("wild_garden")
    assert qmap.region("entrance") == {(9, 9), (10, 9), (9, 10), (10, 10)}
    assert qmap.exit_cells == {(1, 1), (2, 1)}
    assert qmap.passable((6, 5)) and not qmap.passable((0, 0)) and not qmap.passable((3, 3))
    assert qmap.step_cost((1, 4)) == 2 and qmap.step_cost((0, 4)) == 1        # 물: 2
    assert len(qmap.water) == 8


def test_setup_on_real_map(qengine):
    s, _ = qbuild(qengine)
    assert s.heroes[G].position == (9, 9) and s.monsters["ettin_1"].position == (5, 0)
    heroes = [{"hero_id": G, "class_id": "berserker", "position": (5, 8)},
              {"hero_id": J, "class_id": "wildlander", "position": (10, 9)}]
    with pytest.raises(RuleError, match="입구"):
        qengine.new_game(heroes, [], mauler="ettin_1")


def test_setup_rejects_wrong_spawn_area(qengine):
    s, _ = qbuild(qengine)
    mons = [{"group": m.group, "rank": m.rank, "position": m.position} for m in s.monsters.values()]
    mons[0]["position"] = (5, 8)                                               # 고블린을 9A 에
    heroes = [{"hero_id": G, "class_id": "berserker", "position": (9, 9)},
              {"hero_id": J, "class_id": "wildlander", "position": (10, 9)}]
    with pytest.raises(RuleError, match="지정된 구역"):
        qengine.new_game(heroes, mons, mauler="ettin_1")


def test_water_costs_two_movement(qengine):
    s, _ = qbuild(qengine)
    s = do(qengine, s, type="start_turn", hero=G)
    put(s, G, (0, 4))                                                          # 그리스반 속도 3
    s2 = do(qengine, s, type="move", actor=G, path=[[1, 4]])                    # 물 진입 = 2
    assert s2.movement_points == 1
    assert "이동 점수가 부족" in err(qengine, s2, type="move", actor=G, path=[[1, 5]])   # 남은 1 < 2
    s3 = do(qengine, s, type="move", actor=G, path=[[0, 5]])                    # 일반 칸 = 1
    assert s3.movement_points == 2


def test_cannot_move_off_map_cells(qengine):
    s, _ = qbuild(qengine)
    s = do(qengine, s, type="start_turn", hero=G)
    put(s, G, (5, 0))
    assert "지나갈 수 없는" in err(qengine, s, type="move", actor=G, path=[[5, -1]])
    assert "지나갈 수 없는" in err(qengine, s, type="move", actor=G, path=[[4, 0]])      # (4,0) 은 지도 밖


def test_line_of_sight_outside_map_blocks(qmap):
    # (4,1)-(4,2) 는 E1. (3,1) 과 (5,1) 은 지도 밖/8A. 지도 밖 칸이 시야를 막는지 확인
    assert qmap.line_of_sight((4, 1), (4, 2), [])                              # 인접
    open_line = qmap.line_of_sight((5, 0), (8, 3), [])                          # 8A 내부 대각선
    assert open_line
    # (9,4) 는 지도 밖: (10,4)(26A) 에서 (8,4)(지도 밖) ... 두 칸 사이 지도 밖을 지나는 경우
    assert not qmap.line_of_sight((10, 4), (6, 4), [])                          # 사이 (7..9,4): (8,4),(9,4) 지도 밖, (7,4) 16A


def test_goblin_exits_through_exit_edge(qengine):
    s, _ = qbuild(qengine)
    s = to_overlord_turn(qengine, s)
    s = do(qengine, s, type="activate_monster", monster="goblin_archer_1")     # 고블린 궁수 속도 5
    put(s, "goblin_archer_1", (2, 3))
    s2 = do(qengine, s, type="move", actor="goblin_archer_1", path=[[2, 2], [2, 1]], exit_map=True)   # 3 + 탈출 1
    assert "goblin_archer_1" not in s2.monsters and s2.overlord_fatigue_tokens == 1
    put(s, "goblin_archer_1", (1, 3))
    assert "가장자리" in err(qengine, s, type="move", actor="goblin_archer_1", path=[[1, 2]], exit_map=True)   # (1,2) 는 출구 조각이지만 가장자리 칸 아님


def test_exit_needs_one_extra_point(qengine):
    s, _ = qbuild(qengine)
    s = to_overlord_turn(qengine, s)
    s = do(qengine, s, type="activate_monster", monster="goblin_archer_1")
    put(s, "goblin_archer_1", (1, 1))
    s2 = do(qengine, s, type="move", actor="goblin_archer_1", path=[], exit_map=True)
    assert s2.overlord_fatigue_tokens == 1


def test_ettin_cannot_escape(qengine):
    s, _ = qbuild(qengine)
    s = to_overlord_turn(qengine, s)
    for m in ("goblin_archer_1", "goblin_archer_2", "goblin_archer_3"):
        s = do(qengine, s, type="activate_monster", monster=m)
        s = do(qengine, s, type="end_activation", monster=m)
    s = do(qengine, s, type="activate_monster", monster="ettin_1")
    put(s, "ettin_1", (1, 1))
    assert "나갈 수 없습니다" in err(qengine, s, type="move", actor="ettin_1", path=[], exit_map=True)


def test_search_markers_by_hero_count(static):
    sm = static.quests["first_blood"]["map"]["search_markers"]["markers"]
    for n, count in ((2, 2), (3, 3), (4, 4)):
        assert sum(1 for m in sm if m["min_heroes"] <= n) == count
