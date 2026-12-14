"""오버로드 턴 러너 및 Ollama LLM 선택기(재시도·fallback) 단위 테스트."""
import json

from app.engine import Engine, QuestMap, load_static, replay
from app.overlord import (
    Decision,
    HeuristicSelector,
    OllamaOverlordSelector,
    OllamaResponse,
    build_decision_schema,
    build_system_prompt,
    run_overlord_turn,
)

PAIRS = [
    ("grisban_the_thirsty", "berserker"),
    ("jain_fairwood", "wildlander"),
    ("avric_albright", "disciple"),
]


def setup_overlord_turn(hero_positions=((9, 9), (10, 9), (9, 10))):
    static = load_static()
    eng = Engine(static, QuestMap.from_quest(static.quests["first_blood"]))
    heroes = [
        {"hero_id": h, "class_id": c, "position": p}
        for (h, c), p in zip(PAIRS, hero_positions)
    ]
    monsters = [
        {"group": "goblin_archer", "rank": r, "position": p}
        for r, p in [
            ("minion", (10, 5)),
            ("minion", (11, 5)),
            ("minion", (10, 6)),
            ("master", (11, 6)),
        ]
    ]
    monsters.append({"group": "ettin", "rank": "master", "position": (5, 0)})
    state, init_events = eng.new_game(heroes, monsters, mauler="ettin_1")
    all_events = list(init_events)
    for hero_id, _ in PAIRS:
        state, ev = eng.apply(state, {"type": "start_turn", "hero": hero_id})
        all_events.extend(ev)
        state, ev = eng.apply(state, {"type": "end_turn", "hero": hero_id})
        all_events.extend(ev)
    assert state.phase == "overlord_turn"
    return eng, state, all_events


def fixed_dice(colors):
    faces = {"blue": 4, "red": 6, "yellow": 6, "brown": 1, "gray": 1, "black": 1}
    return [{"die": c, "face": faces[c]} for c in colors]


class FakeChatClient:
    """테스트용 모의 Ollama 클라이언트."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_heuristic_full_overlord_turn_and_replay():
    eng, state, all_events = setup_overlord_turn()
    result = run_overlord_turn(
        eng,
        state,
        selector=HeuristicSelector(),
        dice_roller=fixed_dice,
    )
    all_events.extend(result.events)

    assert result.state.phase == "hero_turn"
    assert result.state.round == 2
    assert len(result.decisions) == 5
    assert all(d.source == "heuristic" and d.engine_ok is True for d in result.decisions)
    assert replay(all_events).to_dict() == result.state.to_dict()


def test_heuristic_reinforcement_after_goblin_removed():
    eng, state, all_events = setup_overlord_turn()
    # 고블린 1마리를 출구 칸에 두어 즉시 탈출 -> 턴 끝에 지원군 1마리 보충 확인
    exit_cell = sorted(eng.grid.exit_cells)[0]
    state.monsters["goblin_archer_1"].position = exit_cell
    state.monsters["goblin_archer_1"].cells = [exit_cell]

    result = run_overlord_turn(
        eng,
        state,
        selector=HeuristicSelector(),
        dice_roller=fixed_dice,
    )
    assert result.state.phase == "hero_turn"
    assert result.state.overlord_fatigue_tokens == 1
    assert any(e["type"] == "monster_added" for e in result.events)
    goblins = [m for m in result.state.monsters.values() if m.group == "goblin_archer"]
    assert len(goblins) == 4


def test_ollama_selector_valid_json_choice():
    eng, state, _ = setup_overlord_turn()
    captured_ids = []

    class PickingClient:
        def chat(self, **kwargs):
            # 스키마에 전달된 enum 중 첫 번째 합법 후보를 고른다
            cid = kwargs["fmt"]["properties"]["candidate_id"]["enum"][0]
            captured_ids.append(cid)
            payload = {
                "candidate_id": cid,
                "reason": "가장 유리한 공격 위치다.",
                "dialogue": "어둠 속에서 화살이 날아간다.",
            }
            return OllamaResponse(
                content=json.dumps(payload, ensure_ascii=False),
                latency_ms=120,
                prompt_tokens=300,
                completion_tokens=45,
                done_reason="stop",
            )

    selector = OllamaOverlordSelector(client=PickingClient())
    result = run_overlord_turn(eng, state, selector=selector, dice_roller=fixed_dice)

    assert result.state.phase == "hero_turn"
    assert len(result.decisions) == 5
    assert all(d.source == "llm" for d in result.decisions)
    assert all(d.json_valid and d.candidate_valid and d.engine_ok for d in result.decisions)
    assert all(d.retries == 0 for d in result.decisions)
    assert [d.candidate_id for d in result.decisions] == captured_ids


def test_ollama_selector_retries_on_bad_json_then_succeeds():
    eng, state, _ = setup_overlord_turn()
    first_cid = "goblin_archer_4:wait"
    client = FakeChatClient(
        [
            OllamaResponse(content="이건 JSON이 아닙니다", latency_ms=50),
            OllamaResponse(
                content=json.dumps(
                    {
                        "candidate_id": first_cid,
                        "reason": "재시도 후 대기 선택.",
                        "dialogue": "잠시 숨을 고른다.",
                    },
                    ensure_ascii=False,
                ),
                latency_ms=80,
            ),
        ]
    )
    selector = OllamaOverlordSelector(client=client, max_retries=1)
    from app.overlord import generate_candidates

    cands = generate_candidates(eng, state, "goblin_archer_4")
    decision = selector(eng, state, "goblin_archer_4", cands)

    assert decision.source == "llm"
    assert decision.candidate_id == first_cid
    assert decision.retries == 1
    assert decision.json_valid is True
    assert decision.candidate_valid is True
    assert len(client.calls) == 2


def test_ollama_selector_falls_back_on_invalid_candidate_id():
    eng, state, _ = setup_overlord_turn()
    bad_payload = json.dumps(
        {
            "candidate_id": "goblin_archer_4:teleport:99,99",
            "reason": "없는 행동",
            "dialogue": "순간이동!",
        },
        ensure_ascii=False,
    )
    client = FakeChatClient(
        [
            OllamaResponse(content=bad_payload, latency_ms=40),
            OllamaResponse(content=bad_payload, latency_ms=45),
        ]
    )
    selector = OllamaOverlordSelector(client=client, max_retries=1)
    from app.overlord import generate_candidates, heuristic_choice

    cands = generate_candidates(eng, state, "goblin_archer_4")
    decision = selector(eng, state, "goblin_archer_4", cands)

    assert decision.source == "fallback"
    assert decision.candidate_id == heuristic_choice(cands).candidate_id
    assert decision.json_valid is True
    assert decision.candidate_valid is False
    assert "없는 candidate_id" in (decision.fallback_reason or "")


def test_ollama_selector_falls_back_on_timeout_and_turn_never_stalls():
    eng, state, _ = setup_overlord_turn()
    # 모든 몬스터 호출이 TimeoutError를 내도 턴 전체가 fallback으로 완주되어야 한다
    client = FakeChatClient([TimeoutError("read timed out")] * 10)
    selector = OllamaOverlordSelector(client=client, max_retries=1)
    result = run_overlord_turn(eng, state, selector=selector, dice_roller=fixed_dice)

    assert result.state.phase == "hero_turn"
    assert result.state.round == 2
    assert len(result.decisions) == 5
    assert all(d.source == "fallback" and d.engine_ok is True for d in result.decisions)


def test_turn_runner_guards_against_custom_selector_bogus_id():
    eng, state, _ = setup_overlord_turn()

    def bogus_selector(_eng, _state, monster_id, _cands):
        return Decision(
            monster_id=monster_id,
            candidate_id="invalid_id",
            reason="잘못된 ID",
            dialogue="",
            source="llm",
        )

    result = run_overlord_turn(eng, state, selector=bogus_selector, dice_roller=fixed_dice)
    assert result.state.phase == "hero_turn"
    assert all(d.source == "fallback" and d.candidate_valid is False for d in result.decisions)


def test_build_decision_schema_enum_toggle():
    with_enum = build_decision_schema(["a:wait", "a:escape"], constrain_enum=True)
    assert with_enum["properties"]["candidate_id"]["enum"] == ["a:wait", "a:escape"]
    without_enum = build_decision_schema(["a:wait", "a:escape"], constrain_enum=False)
    assert "enum" not in without_enum["properties"]["candidate_id"]


def test_build_system_prompt_injects_quest_rules_dynamically():
    eng, _, _ = setup_overlord_turn()
    fb_prompt = build_system_prompt(eng)
    assert "첫 피 (First Blood)" in fb_prompt
    assert "피로 토큰이 5개" in fb_prompt
    assert "마울러" in fb_prompt

    # 다른 시나리오 JSON이 로드되면 llm.py 수정 없이 해당 시나리오 규칙이 주입된다
    eng.static.quests["custom_quest"] = {
        "quest": {"id": "custom_quest", "name_ko": "뚱뚱한 고블린", "name_en": "A Fat Goblin"},
        "victory": {
            "overlord": {"summary_ko": "포로 3명을 지하 감옥으로 옮기면 오버로드 승리"},
            "heroes": {"summary_ko": "부관 스프릭을 쓰러뜨리면 영웅 승리"},
        },
        "special_rules": [{"summary_ko": "고블린은 포로를 업고 이동할 수 있다."}],
    }
    from app.engine.quest import QuestRules

    eng.quest = QuestRules(quest_id="custom_quest")
    custom_prompt = build_system_prompt(eng)
    assert "뚱뚱한 고블린 (A Fat Goblin)" in custom_prompt
    assert "포로 3명" in custom_prompt
    assert "부관 스프릭" in custom_prompt
    assert "첫 피" not in custom_prompt
