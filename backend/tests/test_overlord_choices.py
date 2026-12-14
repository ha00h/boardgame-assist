"""어두운 매력(조종당하는 영웅) · 무작위 조종기 · 영웅이 쓰러질 때 선택적 카드 뽑기 · 광분(공격 행동 정확히 1회 추가).
규칙 근거: 어두운 매력 카드 글(overlord_cards.json) / 몬스터 활성화 행동 2회·공격 1회 u1.txt L1112-1113 /
영웅이 쓰러질 때 뽑기 u1.txt L1565-1566 ('may'), ko_rules L872 (한글은 필수처럼 읽힘 → 영어를 따름) / 광분 예시 u1.txt L1719-1722, ko L947-956"""
import json

import pytest

from app.controller import RandomController
from app.engine import Engine, RuleError, replay
from app.policy import never_draw, placeholder_ko_draw_policy
from conftest import build, do, put
from test_cards import PAIRS, G, J, S0, give, game, overlord_turn

FAIL = [{"shield": 3}, {"shield": 4}]       # 정신력 시험 실패 (그리스반 정신력 3)
PASS = [S0, S0]


def err(engine, s, **a):
    with pytest.raises(RuleError) as e:
        engine.apply(s, a)
    return str(e.value)


def charmed(engine, fail=True, seed_cards=("dark_charm#1",), **kw):
    s, _ = game(engine, ov_first=("dash#1", "dash#2"), **kw)
    s = overlord_turn(engine, s)
    for c in seed_cards:
        give(s, c)
    return do(engine, s, type="play_overlord_card", card="dark_charm#1", target=G, test=FAIL if fail else PASS)


def controlled(engine, **kw):
    return do(engine, charmed(engine, **kw), type="control_hero", hero=G)


# ------------------------------------------------------------------ 조종
def test_control_requires_failed_charm_and_runs_once(engine):
    s = charmed(engine, fail=False)
    assert "조종할 수 있게 된 영웅이 아닙니다" in err(engine, s, type="control_hero", hero=G)
    s = charmed(engine)
    assert s.charmed_hero == G and not s.control_active
    assert "조종할 수 있게 된 영웅이 아닙니다" in err(engine, s, type="control_hero", hero=J)
    assert "영웅 턴이 아닙니다" in err(engine, s, type="move", actor=G, path=[[0, 5]])           # control_hero 로 조종을 시작하기 전에는 못 움직임
    c = do(engine, s, type="control_hero", hero=G)
    assert c.active == G and c.control_active and c.actions_left == 2
    assert "조종 중인 영웅이 있습니다" in err(engine, c, type="activate_monster", monster="ettin_1")
    assert "end_control" in err(engine, c, type="end_overlord_turn")
    e = do(engine, c, type="end_control", hero=G)
    assert e.active is None and not e.control_active
    assert "이미 조종했습니다" in err(engine, e, type="control_hero", hero=G)


def test_controlled_hero_moves_like_a_monster_without_fatigue(engine):
    s = controlled(engine)
    s2 = do(engine, s, type="move", actor=G, path=[[0, 5], [0, 4]])
    assert s2.heroes[G].position == (0, 4) and s2.actions_left == 1 and s2.movement_points == 1
    assert s2.heroes[G].fatigue == 0
    assert "영웅 턴이 아닙니다" in err(engine, s2, type="move", actor=J, path=[[2, 6]])              # 조종 중이 아닌 영웅은 오버로드 턴에 못 움직임
    assert "영웅 턴이 아닙니다" in err(engine, s2, type="gain_movement", actor=G, fatigue=1)          # [피로]로 추가 이동 불가
    assert "적" in err(engine, s, type="move", actor=G, path=[[1, 6]])                                 # 다른 영웅은 적: 지나갈 수 없음
    assert "차례가 아닙니다" in err(engine, s, type="move", actor="ettin_1", path=[[8, 4]])


def test_controlled_hero_can_attack_itself_once_and_cannot_use_cards_or_fatigue(engine):
    s = controlled(engine)
    atk = dict(type="attack", actor=G, target=G, weapon="chipped_greataxe", dice=[{"damage": 2}, {"damage": 1}], defense=[S0])
    s2, ev = engine.apply(s, atk)
    assert s2.heroes[G].damage == 3 and s2.heroes[G].fatigue == 0 and s2.actions_left == 1 and s2.attacked
    assert "한 번만" in err(engine, s2, **atk)                                                           # 몬스터처럼 공격 행동은 1회
    for k, v in (("skill_id", "rage"), ("search_cards", [{"card": "potion_life#1"}]), ("defense_use", ["wooden_shield"]), ("overlord_cards", [{"card": "dash#1"}])):
        assert "조종당하는 영웅" in err(engine, s, **atk, **{k: v})
    s3, ev = engine.apply(s, {**atk, "target": J})                                                      # 다른 영웅(인접)도 공격 가능
    assert s3.heroes[J].damage == 3 and s3.heroes[G].damage == 0


def test_controlled_attack_knockout_and_ko_draw_choice(engine):
    s = controlled(engine)
    s.heroes[J].damage = 6                                                                              # 제인 체력 8
    atk = dict(type="attack", actor=G, target=J, weapon="chipped_greataxe", dice=[{"damage": 3}, {"damage": 3}], defense=[S0])
    n = len(s.overlord_hand)
    s1, ev = engine.apply(s, atk)
    assert s1.heroes[J].knocked_out and len(s1.overlord_hand) == n                                     # 결정 없음 → 안 뽑음
    assert [e["data"]["source"] for e in ev if e["type"] == "overlord_ko_draw_decided"] == ["no_decision"]
    s2, ev = engine.apply(s, {**atk, "ko_draw": True})
    assert len(s2.overlord_hand) == n + 1
    s.heroes[G].damage = 13                                                                              # 자기 자신을 쓰러뜨리면 조종 종료
    s3, ev = engine.apply(s, {**atk, "target": G, "ko_draw": False})
    assert s3.heroes[G].knocked_out and not s3.control_active and s3.active is None
    assert any(e["type"] == "hero_control_ended" and e["data"].get("forced") for e in ev)
    assert "이미 조종했습니다" in err(engine, s3, type="control_hero", hero=G)


def test_start_of_turn_cards_close_after_control_and_charm_resets_next_round(engine):
    s = controlled(engine, seed_cards=("dark_charm#1", "word_of_pain#1"))
    assert "첫 몬스터를" in err(engine, s, type="play_overlord_card", card="word_of_pain#1")      # 조종 시작이 첫 활성화로 창을 닫음
    s = do(engine, s, type="end_control", hero=G)
    assert "첫 몬스터를" in err(engine, s, type="play_overlord_card", card="word_of_pain#1")
    for m in list(s.monsters):
        s = do(engine, s, type="activate_monster", monster=m)
        s = do(engine, s, type="end_activation", monster=m)
    s = do(engine, s, type="end_overlord_turn")
    assert s.charmed_hero is None and not s.control_done and s.round == 2


# ------------------------------------------------------------------ 무작위 조종기
def test_random_controller_is_deterministic_legal_and_never_spends_fatigue(engine):
    base = charmed(engine)
    give_potions = base.clone()
    give_potions.heroes[G].search_cards.append({"id": "potion_life#1", "card": "potion_life", "flipped": False})
    runs = {}
    targets = set()
    for seed in range(12):
        c = RandomController(engine, seed)
        s1, ev1, acts1 = c.play(give_potions, G)
        s2, ev2, acts2 = RandomController(engine, seed).play(give_potions, G)
        assert acts1 == acts2 and s1.to_dict() == s2.to_dict()                                         # 같은 seed 면 같은 입력·같은 결과
        assert not s1.control_active and s1.active is None
        assert s1.heroes[G].fatigue == 0 and s1.heroes[J].fatigue == 0                                  # [피로] 를 받게 하지 않음
        assert not [e for e in ev1 if e["type"] in ("search_card_flipped", "fatigue_changed")]
        assert all(a["type"] in ("control_hero", "attack", "move", "end_control") for a in acts1)
        assert "gain_movement" not in [a["type"] for a in acts1] and not any(a.get("search_cards") or a.get("surges") or a.get("skill_id") for a in acts1)
        assert not any(c_["flipped"] for c_ in s1.heroes[G].search_cards)                               # 포션은 쓰지 않음
        for a in acts1:
            if a["type"] == "attack":
                targets.add(a["target"])
        # 입력 목록을 그대로 다시 적용하면 같은 결과 (재생 가능)
        s = give_potions
        for a in acts1:
            s, _ = engine.apply(s, a)
        assert s.to_dict() == s1.to_dict()
        runs[seed] = acts1
    assert targets == {G, J}                                                                           # 자기 자신도, 다른 영웅도 고름
    assert len({json.dumps(v, sort_keys=True) for v in runs.values()}) > 3                              # seed 가 다르면 선택이 다름


def test_random_controller_moves_when_cannot_attack_and_ends_when_stuck(engine):
    s = controlled(engine)
    s = do(engine, s, type="attack", actor=G, target=G, dice=[{"damage": 0}, {"damage": 0}], defense=[S0], weapon="chipped_greataxe")   # 공격 소진
    c = RandomController(engine, 3)
    a = c.next_action(s, G)
    assert a["type"] == "move"
    s = do(engine, s, type="move", actor=G, path=[[0, 5]])
    s = do(engine, s, type="move", actor=G, path=[[0, 4]], new_action=False)
    s = do(engine, s, type="move", actor=G, path=[[0, 3]], new_action=False)                             # 이동 점수(속도 3) 소진, 행동 1회 남음
    s.actions_left = 0
    assert RandomController(engine, 3).next_action(s, G) == {"type": "end_control", "hero": G}


# ------------------------------------------------------------------ 영웅이 쓰러질 때 오버로드 카드 뽑기 (선택)
def ko_state(engine, **kw):
    s, _ = game(engine, ov_first=("dash#1", "dash#2", "frenzy#1", "frenzy#2"), **kw)
    s = overlord_turn(engine, s)
    s = do(engine, s, type="activate_monster", monster="ettin_1")
    put(s, "ettin_1", (5, 6)); put(s, G, (4, 6))
    s.heroes[G].damage = 13
    return s


KO = dict(type="attack", actor="ettin_1", target=G, dice=[{"damage": 3}, {"damage": 3}], defense=[S0])


def test_ko_draw_input_flag_overrides_everything(engine):
    s = ko_state(engine)
    n = len(s.overlord_hand)
    for flag, expect in ((True, n + 1), (False, n)):
        s2, ev = engine.apply(s, {**KO, "ko_draw": flag})
        assert len(s2.overlord_hand) == expect
        assert [(e["data"]["draw"], e["data"]["source"]) for e in ev if e["type"] == "overlord_ko_draw_decided"] == [(flag, "input")]
    assert "true/false" in err(engine, s, **KO, ko_draw="yes")
    s3, ev = engine.apply(s, KO)                                                                         # 입력도 훅도 없으면 안 뽑음 (한글 룰북의 '필수' 기본값을 쓰지 않음)
    assert len(s3.overlord_hand) == n and [e["data"]["source"] for e in ev if e["type"] == "overlord_ko_draw_decided"] == ["no_decision"]


def test_ko_draw_policy_hook_decides_only_without_input(engine, static, grid):
    seen = []

    def policy(view):
        seen.append(view)
        return view["hand_size"] < 4

    eng = Engine(static, grid, ko_draw_policy=policy)
    s = ko_state(eng)
    assert len(s.overlord_hand) == 3
    s2, ev = eng.apply(s, KO)
    assert len(s2.overlord_hand) == 4 and [e["data"]["source"] for e in ev if e["type"] == "overlord_ko_draw_decided"] == ["policy"]
    assert set(seen[0]) >= {"hero", "hand_size", "deck_size", "discard_size", "heroes_total", "heroes_knocked_out", "round"} and seen[0]["hand_size"] == 3
    s3, ev = eng.apply(s, {**KO, "ko_draw": False})                                                       # 입력이 훅보다 우선: 훅은 부르지 않음
    assert len(s3.overlord_hand) == 3 and len(seen) == 1
    # 재생은 훅 없이도 같다 (결정이 이벤트에 남음)
    s4, ev4 = eng.apply(s, KO)
    assert Engine.replay(s.log + ev4).to_dict()["overlord_hand"] == s4.overlord_hand


def test_placeholder_policy_hand_and_deck_size():
    v = {"hero": G, "hand_size": 2, "deck_size": 5, "discard_size": 0, "heroes_total": 2, "heroes_knocked_out": 1, "round": 1}
    assert placeholder_ko_draw_policy(v) is True
    assert placeholder_ko_draw_policy({**v, "hand_size": 5}) is False          # 손이 많으면 안 뽑음
    assert placeholder_ko_draw_policy({**v, "deck_size": 0}) is False          # 덱이 비면 안 뽑음 (재섞기 입력이 따로 필요)
    assert never_draw(v) is False


def test_placeholder_policy_plugged_into_engine(engine, static, grid):
    eng = Engine(static, grid, ko_draw_policy=placeholder_ko_draw_policy)
    s = ko_state(eng)
    s2, ev = eng.apply(s, KO)
    assert len(s2.overlord_hand) == 4
    for _ in range(4):
        s.overlord_hand.append(s.overlord_deck.pop(0))                                                   # 손 7장
    s3, ev = eng.apply(s, KO)
    assert len(s3.overlord_hand) == 7 and [e["data"]["draw"] for e in ev if e["type"] == "overlord_ko_draw_decided"] == [False]


# ------------------------------------------------------------------ 광분: 공격 행동 정확히 1회 추가
def frenzy_state(engine):
    s, _ = game(engine, ov_first=("frenzy#1", "frenzy#2"))
    s = overlord_turn(engine, s)
    give(s, "frenzy#1")
    put(s, G, (7, 6))
    s = do(engine, s, type="activate_monster", monster="goblin_archer_1")
    s = do(engine, s, type="play_overlord_card", card="frenzy#1", target="goblin_archer_1")
    atk = dict(type="attack", actor="goblin_archer_1", target=G, line_of_sight=True, dice=[{"damage": 0, "range": 9}, {"damage": 0}],
               defense=[S0] * len(s.heroes[G].defense))
    return s, atk


def test_frenzy_gives_exactly_one_extra_attack_beyond_the_one_attack_limit(engine):
    s, atk = frenzy_state(engine)
    s = do(engine, s, **atk)                       # 일반 공격 행동 1회 (행동 2회 중 1회 사용)
    assert s.actions_left == 1 and s.bonus_actions["attack"] == 1
    s = do(engine, s, **atk)                       # 광분의 추가 공격: 일반 행동을 쓰지 않음
    assert s.actions_left == 1 and s.bonus_actions["attack"] == 0
    assert "한 번만" in err(engine, s, **atk)      # 세 번째 공격은 안 됨
    s = do(engine, s, type="move", actor="goblin_archer_1", path=[[10, 4]], new_action=True)            # 남은 일반 행동으로 이동은 가능
    assert s.actions_left == 0


def test_frenzy_extra_attack_works_even_after_all_normal_actions_are_used(engine):
    s, atk = frenzy_state(engine)
    s = do(engine, s, type="move", actor="goblin_archer_1", path=[[10, 4]], new_action=True)
    s = do(engine, s, type="move", actor="goblin_archer_1", path=[[9, 4]], new_action=True)
    assert s.actions_left == 0
    s = do(engine, s, **atk)                       # 일반 행동 0회여도 추가 공격 행동 1회
    assert s.bonus_actions["attack"] == 0 and "한 번만" in err(engine, s, **atk)
