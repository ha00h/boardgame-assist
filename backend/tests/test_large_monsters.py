"""거대 몬스터(에틴 2x2): 점유 칸 · 배치 · 이동(축소→확대) · 물 · 공격 거리/시야 · 폭발 · 첫 피 지도 구역.
규칙 근거(줄 번호): user/u1.txt L1743-1754, L1694-1703, L1263-1270, L1431-1437, L2023-2026 / ko_rules.pdftotext_layout.txt L984-990, L926-942, L672-678, L1103-1105"""
import pytest

from app.engine import Engine, QuestMap, RuleError, replay
from app.engine.state import occupied
from conftest import ETTIN_ANCHORS, build, do, put, to_overlord_turn

G, J = "grisban_the_thirsty", "jain_fairwood"
PAIRS = [(G, "berserker"), (J, "wildlander")]


def err(engine, s, **a):
    with pytest.raises(RuleError) as e:
        engine.apply(s, a)
    return str(e.value)


def ettin_turn(engine, place=None):
    """오버로드 턴에서 에틴(ettin_1)을 활성화한 상태. place: 에틴 좌상단 칸."""
    s, _ = build(engine, PAIRS)
    s = to_overlord_turn(engine, s)
    if place:
        put(s, "ettin_1", place)
    return do(engine, s, type="activate_monster", monster="ettin_1")


def square(x, y):
    return {(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)}


# ------------------------------------------------------------------ 데이터
def test_ettin_is_large_2x2_in_static_data(static):
    e = static.monsters["ettin"]
    assert e["size"] == "large" and e["footprint"] == [2, 2] and e["size_source"] == "사용자 확인 2026-12-14"
    for g in ("goblin_archer", "cave_spider"):                       # 크기 원문 없음 → null (1칸 처리, 애매)
        assert static.monsters[g]["size"] is None and static.monsters[g]["footprint"] is None
    assert static.monster_profile("ettin", "minion", 2)["footprint"] == [2, 2]
    assert static.monster_profile("goblin_archer", "minion", 2)["footprint"] == [1, 1]


# ------------------------------------------------------------------ 점유 · 배치
def test_setup_occupies_every_footprint_cell(engine):
    s, _ = build(engine, PAIRS)
    ettin = s.monsters["ettin_1"]
    assert ettin.size == "large" and ettin.position == (8, 0) and set(ettin.cells) == square(8, 0)
    figs = engine._figures(s)
    assert all(figs[c] == "ettin_1" for c in square(8, 0))
    assert occupied(s.monsters["goblin_archer_1"]) == [s.monsters["goblin_archer_1"].position]


def test_setup_placement_validation(engine):
    heroes = [{"hero_id": G, "class_id": "berserker", "position": (0, 6)}, {"hero_id": J, "class_id": "wildlander", "position": (1, 6)}]
    goblins = [{"group": "goblin_archer", "rank": "minion", "position": (11, 4)}, {"group": "goblin_archer", "rank": "minion", "position": (12, 4)},
               {"group": "goblin_archer", "rank": "master", "position": (11, 5)}]

    def new(pos, hs=heroes):
        return engine.new_game(hs, goblins + [{"group": "ettin", "rank": "minion", "position": pos}], mauler="ettin_1")
    assert set(new((10, 2))[0].monsters["ettin_1"].cells) == square(10, 2)
    with pytest.raises(RuleError, match="구역"):                      # (12,2) 는 구역 안이 아니다 (x 8..12 이지만 y 4 칸 중 (13,*) 포함)
        new((12, 2))
    with pytest.raises(RuleError, match="구역"):                      # 아래 줄이 구역 밖
        new((8, 3))
    with pytest.raises(RuleError, match="지도 밖|막힌"):
        new((13, 7))


def test_setup_rejects_overlapping_large_monsters(engine):
    four = [(G, "berserker"), (J, "wildlander"), ("avric_albright", "disciple"), ("widow_tarha", "necromancer")]
    from conftest import ENTRANCE, WILD_GARDEN
    heroes = [{"hero_id": h, "class_id": c, "position": ENTRANCE[i]} for i, (h, c) in enumerate(four)]
    gob = [{"group": "goblin_archer", "rank": r, "position": WILD_GARDEN[i]} for i, r in enumerate(["minion"] * 4 + ["master"])]
    ok = [{"group": "ettin", "rank": "minion", "position": (8, 0)}, {"group": "ettin", "rank": "master", "position": (10, 0)}]
    engine.new_game(heroes, gob + ok, mauler="ettin_1")
    bad = [{"group": "ettin", "rank": "minion", "position": (8, 0)}, {"group": "ettin", "rank": "master", "position": (9, 1)}]   # (9,1) 겹침
    with pytest.raises(RuleError, match="이미 다른 말"):
        engine.new_game(heroes, gob + bad, mauler="ettin_1")


def test_heroes_cannot_enter_any_footprint_cell(engine):
    s, _ = build(engine, PAIRS)
    put(s, G, (7, 1))                                                  # 에틴(8,0)~(9,1) 바로 왼쪽
    s = do(engine, s, type="start_turn", hero=G)
    assert "적" in err(engine, s, type="move", actor=G, path=[[8, 1]])
    put(s, G, (8, 2))
    assert "적" in err(engine, s, type="move", actor=G, path=[[9, 1]])    # 안쪽 칸도 점유


# ------------------------------------------------------------------ 이동: 한 칸짜리로 세고, 끝난 칸을 포함하도록 다시 놓는다
def test_large_move_counts_as_single_figure_then_expands(engine):
    s = ettin_turn(engine, (3, 4))                                     # 칸 (3..4, 4..5), 속도 3
    s2 = do(engine, s, type="move", actor="ettin_1", from_cell=[4, 5], path=[[5, 6], [6, 7]], place=[5, 6])
    e = s2.monsters["ettin_1"]
    assert set(e.cells) == square(5, 6) and e.position == (5, 6) and s2.movement_points == 1   # 2칸 이동 → 3-2
    figs = engine._figures(s2)
    assert not any(figs.get(c) for c in square(3, 4)) and all(figs[c] == "ettin_1" for c in square(5, 6))


def test_large_move_needs_from_cell_place_and_end_cell_inside(engine):
    s = ettin_turn(engine, (3, 4))
    base = dict(type="move", actor="ettin_1", from_cell=[4, 5], path=[[5, 6]], place=[5, 6])
    assert "from_cell" in err(engine, s, **{**base, "from_cell": None})
    assert "점유한 칸이 아닙니다" in err(engine, s, **{**base, "from_cell": [0, 0]})
    assert "place" in err(engine, s, **{**base, "place": None})
    assert "포함하도록" in err(engine, s, **{**base, "place": [6, 6]})          # (5,6) 이 안 들어감
    assert "한 칸씩" in err(engine, s, **{**base, "path": [[6, 6]]})          # from_cell 에서 시작해 한 칸씩
    assert "이동 경로가 비어" in err(engine, s, **{**base, "path": []})


def test_large_move_start_cell_choice_matters(engine):
    s = ettin_turn(engine, (3, 4))
    # (3,4) 에서 시작하면 [2,3] 으로 한 칸 이동 후 왼쪽 위로 확장
    s2 = do(engine, s, type="move", actor="ettin_1", from_cell=[3, 4], path=[[2, 3]], place=[1, 2])
    assert set(s2.monsters["ettin_1"].cells) == square(1, 2)
    assert "한 칸씩" in err(engine, s, type="move", actor="ettin_1", from_cell=[4, 5], path=[[2, 3]], place=[1, 2])


def test_large_move_placement_blocked_by_map_obstacle_and_figures(engine):
    s = ettin_turn(engine, (3, 4))
    mv = dict(type="move", actor="ettin_1", from_cell=[4, 4], path=[[5, 3]])
    assert "막힌" in err(engine, s, **mv, place=[5, 2])               # (6,2) 장애물 포함
    put(s, G, (5, 4))                                                  # 영웅이 새 몸통 자리에 있음
    assert "다른 말" in err(engine, s, type="move", actor="ettin_1", from_cell=[4, 4], path=[[4, 3]], place=[4, 3])
    s = ettin_turn(engine, (0, 3))
    assert "지도 밖" in err(engine, s, type="move", actor="ettin_1", from_cell=[0, 3], path=[[0, 2]], place=[-1, 1])


def test_large_move_cannot_pass_through_hero_but_passes_own_old_cells(engine):
    s = ettin_turn(engine, (3, 4))
    put(s, G, (5, 4))
    assert "적" in err(engine, s, type="move", actor="ettin_1", from_cell=[4, 4], path=[[5, 4]], place=[5, 4])
    # 자기 옛 칸은 지나갈 수 있다: (3,4) 에서 (4,4)(자기 칸) -> (4,3)
    s2 = do(engine, s, type="move", actor="ettin_1", from_cell=[3, 4], path=[[4, 4], [4, 3]], place=[3, 2])
    assert set(s2.monsters["ettin_1"].cells) == square(3, 2)


def test_large_move_water_cost_only_on_traversed_cell(engine):
    s = ettin_turn(engine, (3, 4))                                     # 물 (5,4),(5,5)
    s2 = do(engine, s, type="move", actor="ettin_1", from_cell=[4, 4], path=[[5, 4]], place=[5, 4])   # 지나간 물 = 점수 2
    assert s2.movement_points == 1 and set(s2.monsters["ettin_1"].cells) == square(5, 4)
    # 물 옆에서 끝내고 물 칸에 몸통을 놓는 것은 점수 없이 가능 (u1 L2023-2026)
    s3 = do(engine, s, type="move", actor="ettin_1", from_cell=[4, 4], path=[[4, 3]], place=[4, 3])
    assert s3.movement_points == 2
    s4 = do(engine, s, type="move", actor="ettin_1", from_cell=[4, 4], path=[[5, 3]], place=[4, 3])   # (5,4) 물 포함, 지나가진 않음
    assert (5, 4) in s4.monsters["ettin_1"].cells and s4.movement_points == 2


def test_large_move_interrupt_then_continue_and_replay(engine):
    s0, ev0 = build(engine, PAIRS)
    s0 = to_overlord_turn(engine, s0)
    put(s0, "ettin_1", (3, 4))
    s, ev1 = engine.apply(s0, dict(type="activate_monster", monster="ettin_1"))
    s, ev2 = engine.apply(s, dict(type="move", actor="ettin_1", from_cell=[4, 4], path=[[5, 3]], place=[4, 2]))   # 잠시 멈춤
    assert set(s.monsters["ettin_1"].cells) == square(4, 2) and s.movement_points == 2
    s, ev3 = engine.apply(s, dict(type="move", actor="ettin_1", from_cell=[5, 2], path=[[6, 1]], place=[6, 0], new_action=False))
    assert set(s.monsters["ettin_1"].cells) == square(6, 0) and s.movement_points == 1
    moved = [e for e in ev2 + ev3 if e["type"] == "moved"]
    assert moved[0]["data"]["cells"] and moved[1]["data"]["anchor"] == [6, 0]


def test_replay_reproduces_large_monster_state(engine):
    s, ev = build(engine, PAIRS)
    allev = list(ev)
    for h in (G, J):
        s, e = engine.apply(s, dict(type="start_turn", hero=h)); allev += e
        s, e = engine.apply(s, dict(type="end_turn", hero=h)); allev += e
    for a in (dict(type="activate_monster", monster="ettin_1"),
              dict(type="move", actor="ettin_1", from_cell=[8, 1], path=[[8, 2], [7, 3]], place=[7, 2])):
        s, e = engine.apply(s, a); allev += e
    assert set(s.monsters["ettin_1"].cells) == square(7, 2)
    assert replay(allev).to_dict() == s.to_dict()


def test_large_monster_cannot_exit_map_todo(engine):
    s = ettin_turn(engine, (3, 4))
    assert "나갈 수 없습니다" in err(engine, s, type="move", actor="ettin_1", from_cell=[3, 4], path=[], place=[3, 4], exit_map=True)


# ------------------------------------------------------------------ 공격: 점유한 어느 칸에서든 인접·거리를 잰다, 대상 칸 선언
def test_hero_melee_adjacent_to_any_cell_and_declared_cell(engine):
    s, _ = build(engine, PAIRS)
    put(s, "ettin_1", (8, 2))                                          # 칸 (8..9, 2..3)
    put(s, G, (10, 4))                                                 # (9,3) 에만 인접
    s = do(engine, s, type="start_turn", hero=G)
    base = dict(type="attack", actor=G, target="ettin_1", weapon="chipped_greataxe", dice=[{"damage": 2}, {"damage": 1}], defense=[0, 0])
    s2, ev = engine.apply(s, base)
    d = next(e for e in ev if e["type"] == "attack_resolved")["data"]
    assert d["target_cell"] == [9, 3] and s2.monsters["ettin_1"].damage == 3
    assert "인접" in err(engine, s, **base, target_cell=[8, 2])          # 선언한 칸이 인접하지 않음
    assert "선언한 칸" in err(engine, s, **base, target_cell=[0, 0])     # 에틴 칸이 아님
    do(engine, s, **base, target_cell=[9, 3])
    put(s, G, (11, 5))
    assert "인접" in err(engine, s, **base)


def test_large_monster_attacks_from_any_cell(engine):
    s, _ = build(engine, PAIRS)
    s = to_overlord_turn(engine, s)
    put(s, "ettin_1", (5, 6))                                          # (5..6, 6..7)
    put(s, G, (7, 7))                                                  # (6,7)/(6,6) 에 인접
    s = do(engine, s, type="activate_monster", monster="ettin_1")
    s2, ev = engine.apply(s, dict(type="attack", actor="ettin_1", target=G, dice=[{"damage": 2}, {"damage": 1}], defense=[0]))
    d = next(e for e in ev if e["type"] == "attack_resolved")["data"]
    assert d["distance"] == 1 and s2.heroes[G].damage == 3


def test_ranged_line_of_sight_blocked_by_large_monster_cells(engine):
    s, _ = build(engine, PAIRS)
    put(s, J, (2, 4)); put(s, "goblin_archer_1", (9, 4)); put(s, "ettin_1", (5, 4))        # 사이 (5..6, 4..5) 에 에틴
    s = do(engine, s, type="start_turn", hero=J)
    base = dict(type="attack", actor=J, target="goblin_archer_1", weapon="yew_shortbow", dice=[{"damage": 1, "range": 9}, {"damage": 0}], defense=[0])
    assert "시야선" in err(engine, s, **base)
    put(s, "ettin_1", (5, 0))
    do(engine, s, **base)


# ------------------------------------------------------------------ 폭발: 인접 말 모두, 한 말은 한 번만
def _blast_setup(engine, monkeypatch):
    s, _ = build(engine, PAIRS)
    ab = engine.static.classes["berserker"]["starting_equipment"][0]["abilities"][0]
    monkeypatch.setitem(ab, "effects", {"trigger": "on_surge", "cost": {"surge": 1}, "condition": None,
                                        "apply": [{"type": "blast", "params": {}}]})
    put(s, "ettin_1", (5, 6))                                          # 칸 (5..6, 6..7)
    put(s, "goblin_archer_1", (4, 6))                                  # 대상: 에틴 두 칸 (5,6),(5,7) 에 인접
    put(s, G, (3, 6)); put(s, J, (4, 5))                               # J 는 아군, 대상 칸에 인접
    return do(engine, s, type="start_turn", hero=G)


def test_blast_hits_large_monster_once_and_friendly_fire(engine, monkeypatch):
    s = _blast_setup(engine, monkeypatch)
    nd = len(s.heroes[J].defense)
    base = dict(type="attack", actor=G, target="goblin_archer_1", weapon="chipped_greataxe",
                dice=[{"damage": 2}, {"damage": 0, "surge": 1}], defense=[0, 0][:len(s.monsters["goblin_archer_1"].defense)],
                surges=["chipped_greataxe#0"])
    assert "blast_defense.ettin_1" in err(engine, s, **base, blast_defense={J: [0] * nd})
    s2, ev = engine.apply(s, {**base, "blast_defense": {"ettin_1": [0, 0], J: [{"shield": 0}] * nd}})
    hits = [e["data"]["victim"] for e in ev if e["type"] == "blast_hit"]
    assert sorted(hits) == sorted(["ettin_1", J])                       # 에틴은 4칸 중 2칸이 인접해도 한 번
    assert s2.monsters["ettin_1"].damage == 2 and s2.heroes[J].damage == 2
    assert G not in hits                                                # 공격자 자신은 제외 (애매)
    s3, ev = engine.apply(s, {**base, "blast_defense": {"ettin_1": [{"shield": 5}, 0], J: [0] * nd}})
    assert s3.monsters["ettin_1"].damage == 0                           # 방어는 말마다 따로


def test_no_blast_without_blast_effect(engine):
    s, _ = build(engine, PAIRS)
    put(s, "ettin_1", (5, 6)); put(s, "goblin_archer_1", (4, 6)); put(s, G, (3, 6))
    s = do(engine, s, type="start_turn", hero=G)
    s2, ev = engine.apply(s, dict(type="attack", actor=G, target="goblin_archer_1", weapon="chipped_greataxe",
                                  dice=[{"damage": 1}, {"damage": 0}], defense=[0] * len(s.monsters["goblin_archer_1"].defense)))
    assert not [e for e in ev if e["type"] == "blast_hit"] and s2.monsters["ettin_1"].damage == 0


# ------------------------------------------------------------------ 첫 피 실제 지도: 불구덩이 = 8A+E1, 야생 정원 = 26A+E3
@pytest.fixture
def qengine(static):
    return Engine(static, QuestMap.from_quest(static.quests["first_blood"]))


ENT = [(9, 9), (10, 9), (9, 10), (10, 10)]


def qnew(engine, ettin_pos, goblins=((10, 5), (11, 5), (12, 5)), n=2):
    pairs = [(G, "berserker"), (J, "wildlander")]
    heroes = [{"hero_id": h, "class_id": c, "position": ENT[i]} for i, (h, c) in enumerate(pairs)]
    mons = [{"group": "goblin_archer", "rank": r, "position": p} for r, p in zip(["minion", "minion", "master"], goblins)]
    mons.append({"group": "ettin", "rank": "minion", "position": ettin_pos})
    return engine.new_game(heroes, mons, mauler="ettin_1")


def test_first_blood_ettin_2x2_in_fire_pit_including_e1(qengine):
    s, _ = qnew(qengine, (4, 1))                                       # (4..5, 1..2): E1 두 칸 + 8A 두 칸
    assert set(s.monsters["ettin_1"].cells) == square(4, 1)
    with pytest.raises(RuleError, match="지도 밖"):
        qnew(qengine, (3, 1))
    with pytest.raises(RuleError, match="구역"):
        qnew(qengine, (6, 3))                                          # (6..7, 3..4): 아랫줄은 16A, 불구덩이 밖
    s, _ = qnew(qengine, (7, 0))
    assert set(s.monsters["ettin_1"].cells) == square(7, 0)


def test_first_blood_goblins_and_reinforcement_use_wild_garden_with_e3(qengine):
    s, _ = qnew(qengine, (5, 0), goblins=((12, 5), (11, 5), (10, 5)))   # E3 칸에도 배치 가능
    assert s.monsters["goblin_archer_1"].position == (12, 5)
    with pytest.raises(RuleError, match="지도 밖"):
        qnew(qengine, (5, 0), goblins=((13, 5), (12, 6), (11, 5)))
    with pytest.raises(RuleError, match="구역"):
        qnew(qengine, (5, 0), goblins=((8, 5), (12, 6), (11, 5)))        # 16A 는 야생 정원 밖
    s = to_overlord_turn(qengine, s)
    for m in list(s.monsters):
        s = do(qengine, s, type="activate_monster", monster=m)
        s = do(qengine, s, type="end_activation", monster=m)
    del s.monsters["goblin_archer_1"]
    rein = {"group": "goblin_archer", "rank": "minion", "position": [12, 6]}      # E3 칸에 지원군
    s2 = do(qengine, s, type="end_overlord_turn", reinforcement=rein)
    assert s2.monsters["goblin_archer_4"].position == (12, 6)
    assert "구역" in err(qengine, s, type="end_overlord_turn", reinforcement={**rein, "position": [6, 5]})


def test_first_blood_search_markers_sit_on_area_end_caps(qengine):
    mk = {tuple(m["pos"]): m for m in qengine.static.quests["first_blood"]["map"]["search_markers"]["markers"]}
    assert (4, 1) in qengine.grid.region("fire_pit") and (12, 5) in qengine.grid.region("wild_garden")
    assert mk[(4, 1)]["tile"] == "E1" and mk[(12, 5)]["tile"] == "E3"
