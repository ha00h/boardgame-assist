#!/usr/bin/env python3
"""PoC-6: 엔진 기반 오버로드 LoRA 합성 데이터 생성기 + 자동 검증.

First Blood 87칸 실제 지도에서 다양한 시드·국면(초반/중반/탈출 직전/저체력 영웅/기절/에틴 근접전)을
엔진으로 생성하고, 각 몬스터 활성화 시점의 합법 후보(decision_view)와
휴리스틱 최적 선택 + 자연스러운 한국어 이유/오버로드 대사 쌍을 만든다.

- train / valid / test 는 서로 다른 시드 범위에서 생성해 상태 중복이 없다.
- 모든 샘플은 엔진 dry-run 및 JSON/대사 품질(숫자·한자·메타 용어 금지) 자동 검증을 통과한 것만 저장한다.

사용:
    python3 finetune/generate/make_dataset.py
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.engine import Engine, QuestMap, RuleError, load_static  # noqa: E402
from app.overlord import (  # noqa: E402
    build_system_prompt,
    compact_decision_prompt,
    execute_candidate,
    generate_candidates,
    heuristic_choice,
    next_monster_to_activate,
)

HERO_POOL = [
    ("grisban_the_thirsty", "berserker"),
    ("jain_fairwood", "wildlander"),
    ("avric_albright", "disciple"),
    ("leoric_of_the_book", "runemaster"),
    ("syndrael", "knight"),
    ("tomble_burrowell", "thief"),
    ("widow_tarha", "necromancer"),
    ("ashrian", "spiritspeaker"),
]

# 대사 금지 패턴: 아라비아 숫자, 한자(CJK), 게임 메타 용어
_DIGIT_RE = re.compile(r"[0-9]")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_BANNED_META = ("토큰", "좌표", "게임", "주사위", "라운드", "턴", "칸", "마우스")

DIALOGUES = {
    "escape_matchpoint": [
        "이제 끝이다! 마지막 부하가 출구를 넘어 어둠의 승리를 완성한다!",
        "막아보려 해도 이미 늦었다. 승리는 나의 것이다!",
        "너희의 발버둥도 여기까지다. 어둠의 계획이 마침내 이루어졌다!",
    ],
    "escape": [
        "멍청한 영웅들아, 내 부하가 빠져나가는 꼴을 그저 지켜보아라!",
        "출구는 열려 있다. 한 걸음씩 어둠의 승리가 가까워지는구나.",
        "너희가 허둥대는 사이 내 고블린은 이미 어둠 속으로 사라졌다!",
        "어리석기는! 한 놈도 막지 못하면서 무슨 영웅 행세냐!",
    ],
    "attack_low_hp": [
        "비틀거리는 꼴이 참으로 가련하구나. 지금 끝장을 내주마!",
        "숨이 턱끝까지 차올랐군. 마지막 일격을 받아라!",
        "약해진 먹잇감을 놓칠 내가 아니다. 무릎을 꿇어라!",
        "그 상처로 얼마나 더 버틸 수 있을까? 어둠 속으로 쓰러져라!",
    ],
    "attack_mauler": [
        "마울러의 거대한 철퇴 앞에서 산산조각이 나거라!",
        "내 가장 강력한 괴물이 너희를 짓밟아 줄 것이다!",
        "감히 마울러 앞에 서다니, 그 대가를 피로 치르거라!",
    ],
    "attack_ranged": [
        "어둠 속에서 날아드는 화살을 피할 수 있을 것 같으냐!",
        "멀리서 숨어 봐야 소용없다. 고블린의 화살이 네 심장을 겨눈다!",
        "화살비를 내려주마. 도망칠 곳은 어디에도 없다!",
        "내 궁수들의 시야에 들어온 순간 이미 늦었다!",
    ],
    "move_exit": [
        "서둘러라! 영웅들이 정신 차리기 전에 출구로 달려가라!",
        "막을 테면 막아 보아라. 내 부하들은 멈추지 않고 출구로 향한다!",
        "길은 열려 있다. 어둠의 전령이여, 출구를 향해 나아가라!",
        "한 걸음만 더 나아가면 너희의 패배가 굳어질 것이다!",
    ],
    "move_hero_mauler": [
        "마울러여, 저 오만한 영웅들을 향해 진격하라!",
        "도망쳐 봐야 소용없다. 거대한 그림자가 너희를 덮칠 것이다!",
        "땅이 울리는 소리가 들리느냐? 마울러가 너희를 쫓아간다!",
    ],
    "move_hero": [
        "사냥감을 포위하라! 숨 쉴 틈도 주지 마라!",
        "거리를 좁혀라. 곧 어둠의 칼날이 너희를 덮칠 것이다!",
        "어디로 숨든 찾아내어 끝장내 주겠다!",
    ],
    "discard_stun": [
        "고작 이런 방해로 내 부하를 묶어둘 수 있을 줄 알았느냐!",
        "정신을 차려라! 다시 일어나 저 영웅들에게 복수하라!",
        "잠시의 혼란은 끝났다. 이제 반격할 차례다!",
    ],
    "wait": [
        "서두를 필요는 없다. 어둠은 언제나 인내하는 자의 편이니.",
        "잠시 숨을 고르며 너희의 다음 실수를 기다려 주마.",
        "움직이지 않아도 너희의 파멸은 이미 정해져 있다.",
    ],
}


def _make_reason_and_dialogue(state, monster_id: str, cand, rng: random.Random) -> tuple[str, str]:
    monster = state.monsters[monster_id]
    kind = cand.kind
    target = state.heroes.get(cand.target_id) if cand.target_id else None
    target_name = target.name if target else "영웅"
    target_hp = (target.max_health - target.damage) if target else 99

    if kind == "escape":
        if state.overlord_fatigue_tokens >= 4:
            reason = f"{monster.name}이(가) 출구로 탈출해 마지막 피로 토큰을 얻어 즉시 승리한다."
            dialogue = rng.choice(DIALOGUES["escape_matchpoint"])
        else:
            reason = f"{monster.name}이(가) 출구로 탈출해 오버로드 피로 토큰을 확보한다."
            dialogue = rng.choice(DIALOGUES["escape"])
    elif kind in ("attack", "move_attack"):
        verb = "제자리에서" if kind == "attack" else "유리한 위치로 이동해"
        if target_hp <= 4:
            reason = f"남은 체력이 적은 {target_name}을(를) {verb} 집중 공격해 쓰러뜨린다."
            dialogue = rng.choice(DIALOGUES["attack_low_hp"])
        elif monster.is_mauler:
            reason = f"마울러가 {verb} {target_name}에게 강력한 근접 압박을 가한다."
            dialogue = rng.choice(DIALOGUES["attack_mauler"])
        else:
            reason = f"{monster.name}이(가) {verb} {target_name}을(를) 원거리 공격해 압박한다."
            dialogue = rng.choice(DIALOGUES["attack_ranged"])
    elif kind == "move_exit":
        reason = f"{monster.name}이(가) 다음 탈출을 위해 출구 방향으로 최대한 전진한다."
        dialogue = rng.choice(DIALOGUES["move_exit"])
    elif kind == "move_hero":
        if monster.is_mauler:
            reason = f"마울러가 {target_name} 쪽으로 접근해 다음 턴 근접 공격 거리를 확보한다."
            dialogue = rng.choice(DIALOGUES["move_hero_mauler"])
        else:
            reason = f"{monster.name}이(가) {target_name} 쪽으로 이동해 공격 각을 만든다."
            dialogue = rng.choice(DIALOGUES["move_hero"])
    elif kind == "discard_stun":
        reason = f"기절 상태인 {monster.name}이(가) 먼저 기절을 해제해 다음 행동을 준비한다."
        dialogue = rng.choice(DIALOGUES["discard_stun"])
    else:
        reason = f"유리한 행동이 없어 {monster.name}의 활성화를 마친다."
        dialogue = rng.choice(DIALOGUES["wait"])

    return reason, dialogue


def _validate_dialogue(dialogue: str) -> None:
    if not dialogue.strip():
        raise ValueError("빈 대사")
    if _DIGIT_RE.search(dialogue):
        raise ValueError(f"대사에 숫자 포함: {dialogue}")
    if _CJK_RE.search(dialogue):
        raise ValueError(f"대사에 한자 포함: {dialogue}")
    for word in _BANNED_META:
        if word in dialogue:
            raise ValueError(f"대사에 메타 용어 '{word}' 포함: {dialogue}")


def _make_random_overlord_state(rng: random.Random, static, qmap: QuestMap):
    """엔진으로 합법 초기 게임을 만든 뒤, 다양한 중반 국면(위치·체력·토큰·기절)을 구성한다."""
    eng = Engine(static, qmap)
    n_heroes = 3
    chosen_heroes = rng.sample(HERO_POOL, n_heroes)
    entrance = sorted(qmap.region("entrance"))
    heroes = [
        {"hero_id": h, "class_id": c, "position": entrance[i]}
        for i, (h, c) in enumerate(chosen_heroes)
    ]

    wg = sorted(qmap.region("wild_garden"))
    fp = sorted(qmap.region("fire_pit"))
    mn_g, ms_g = static.group_limit("goblin_archer", n_heroes)
    gob_positions = rng.sample(wg, mn_g + ms_g)
    monsters = [
        {"group": "goblin_archer", "rank": "minion", "position": gob_positions[i]}
        for i in range(mn_g)
    ] + [
        {"group": "goblin_archer", "rank": "master", "position": gob_positions[mn_g + i]}
        for i in range(ms_g)
    ]
    monsters.append({"group": "ettin", "rank": "master", "position": (5, 0)})

    state, _ = eng.new_game(heroes, monsters, mauler="ettin_1")
    for hid, _ in chosen_heroes:
        state, _ = eng.apply(state, {"type": "start_turn", "hero": hid})
        state, _ = eng.apply(state, {"type": "end_turn", "hero": hid})

    # 다양한 국면 변형 (합법 칸에만 배치)
    all_cells = sorted(c for c in qmap.cells if qmap.passable(c))
    occupied_cells = set()

    # 에틴 위치(2x2): 50% 확률로 불구덩이~중앙 복도 이동
    if rng.random() < 0.55:
        valid_2x2 = [
            (x, y)
            for (x, y) in all_cells
            if all(qmap.passable((x + dx, y + dy)) for dx in (0, 1) for dy in (0, 1))
        ]
        e_pos = rng.choice(valid_2x2)
        ettin = state.monsters["ettin_1"]
        ettin.position = e_pos
        ettin.cells = [(e_pos[0] + dx, e_pos[1] + dy) for dy in (0, 1) for dx in (0, 1)]
        occupied_cells.update(ettin.cells)
    else:
        occupied_cells.update(state.monsters["ettin_1"].cells)

    # 영웅 재배치 및 체력·피로 변동
    free_cells = [c for c in all_cells if c not in occupied_cells]
    scenario_mode = rng.choice(["opening", "skirmish", "escape_race", "ettin_melee", "wounded"])
    for h in state.heroes.values():
        if scenario_mode == "ettin_melee":
            near_ettin = [
                c
                for c in free_cells
                if min(max(abs(c[0] - ec[0]), abs(c[1] - ec[1])) for ec in state.monsters["ettin_1"].cells)
                <= rng.choice([1, 2, 3])
            ]
            pos = rng.choice(near_ettin) if near_ettin else rng.choice(free_cells)
        elif scenario_mode != "opening":
            pos = rng.choice(free_cells)
        else:
            pos = h.position if h.position not in occupied_cells else rng.choice(free_cells)
        h.position = pos
        occupied_cells.add(pos)
        free_cells.remove(pos)
        if scenario_mode in ("wounded", "skirmish", "ettin_melee"):
            h.damage = rng.randint(0, max(0, h.max_health - 1))
            h.fatigue = rng.randint(0, h.stamina)

    # 고블린 재배치 (일부는 출구 근처/출구 위)
    exits = sorted(qmap.exit_cells)
    for m in list(state.monsters.values()):
        if m.group != "goblin_archer":
            continue
        if scenario_mode == "escape_race" and rng.random() < 0.45:
            cand_cells = [
                c for c in free_cells
                if min(max(abs(c[0] - e[0]), abs(c[1] - e[1])) for e in exits) <= 3
            ]
            pos = rng.choice(cand_cells) if cand_cells else rng.choice(free_cells)
        elif scenario_mode != "opening" and rng.random() < 0.65:
            pos = rng.choice(free_cells)
        else:
            pos = m.position if m.position not in occupied_cells else rng.choice(free_cells)
        m.position = pos
        m.cells = [pos]
        occupied_cells.add(pos)
        if pos in free_cells:
            free_cells.remove(pos)

    state.overlord_fatigue_tokens = rng.randint(0, 4)
    state.round = rng.randint(1, 5)

    # 12% 확률로 몬스터 1마리 기절 상태
    if rng.random() < 0.12:
        stun_target = rng.choice(list(state.monsters.values()))
        stun_target.conditions.append("stunned")

    return eng, state


def _generate_split(
    target_count: int,
    seed_start: int,
    static,
    qmap: QuestMap,
    seen_hashes: set[str],
) -> list[dict]:
    samples: list[dict] = []
    seed = seed_start
    fixed_dice = lambda colors: [{"die": c, "face": 4} for c in colors]

    while len(samples) < target_count:
        rng = random.Random(seed)
        seed += 1
        eng, state = _make_random_overlord_state(rng, static, qmap)
        system_prompt = build_system_prompt(eng)

        # 한 상태에서 1~2마리 몬스터 활성화 샘플 추출
        steps = rng.choice([1, 2])
        for _ in range(steps):
            if len(samples) >= target_count or state.phase != "overlord_turn":
                break
            mid = next_monster_to_activate(eng, state)
            if mid is None:
                break
            try:
                cands = generate_candidates(eng, state, mid)
                picked = heuristic_choice(cands)
                # 엔진 실제 실행 가능성 검증
                next_state, _, _ = execute_candidate(eng, state, picked, dice_roller=fixed_dice)
            except RuleError:
                break

            prompt_text = compact_decision_prompt(state, mid, cands)
            h = hashlib.sha256(prompt_text.encode("utf-8")).hexdigest()
            if h in seen_hashes:
                state = next_state
                continue
            seen_hashes.add(h)

            reason, dialogue = _make_reason_and_dialogue(state, mid, picked, rng)
            _validate_dialogue(dialogue)

            assistant_obj = {
                "candidate_id": picked.candidate_id,
                "reason": reason,
                "dialogue": dialogue,
            }
            assistant_text = json.dumps(assistant_obj, ensure_ascii=False)
            # JSON 역직렬화 및 candidate_id 존재 자동 검증
            parsed = json.loads(assistant_text)
            assert parsed["candidate_id"] in {c.candidate_id for c in cands}

            samples.append(
                {
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {
                            "role": "user",
                            "content": (
                                "아래 상태와 합법 후보 중 최선의 하나를 골라 JSON으로 답하라.\n"
                                f"{prompt_text}"
                            ),
                        },
                        {"role": "assistant", "content": assistant_text},
                    ],
                    "meta": {
                        "seed": seed - 1,
                        "monster_id": mid,
                        "chosen_kind": picked.kind,
                        "candidate_count": len(cands),
                        "candidate_kinds": {c.candidate_id: c.kind for c in cands},
                        "state_hash": h[:12],
                    },
                }
            )
            state = next_state

    return samples


def _write_jsonl(path: Path, rows: list[dict], include_meta: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            obj = r if include_meta else {"messages": r["messages"]}
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def main() -> int:
    static = load_static()
    qmap = QuestMap.from_quest(static.quests["first_blood"])
    seen: set[str] = set()

    print("[PoC-6] 엔진 기반 합성 데이터 생성 시작...")
    train = _generate_split(320, seed_start=1000, static=static, qmap=qmap, seen_hashes=seen)
    valid = _generate_split(40, seed_start=5000, static=static, qmap=qmap, seen_hashes=seen)
    test = _generate_split(40, seed_start=9000, static=static, qmap=qmap, seen_hashes=seen)

    out_dir = ROOT / "finetune" / "data"
    _write_jsonl(out_dir / "train.jsonl", train, include_meta=False)
    _write_jsonl(out_dir / "valid.jsonl", valid, include_meta=False)
    _write_jsonl(out_dir / "test.jsonl", test, include_meta=True)

    # 분포 출력
    for name, rows in [("train", train), ("valid", valid), ("test", test)]:
        counts: dict[str, int] = {}
        for r in rows:
            k = r["meta"]["chosen_kind"]
            counts[k] = counts.get(k, 0) + 1
        print(f"  {name:5s}: {len(rows)}건 | kind 분포={dict(sorted(counts.items()))}")

    # 중복 없음 최종 검증
    t_hashes = {r["meta"]["state_hash"] for r in train}
    v_hashes = {r["meta"]["state_hash"] for r in valid}
    e_hashes = {r["meta"]["state_hash"] for r in test}
    assert not (t_hashes & v_hashes)
    assert not (t_hashes & e_hashes)
    assert not (v_hashes & e_hashes)
    print(f"[PoC-6] 자동 검증 통과 (중복 0건). 저장 위치: {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
