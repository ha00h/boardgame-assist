#!/usr/bin/env python3
"""PoC-4: Overlord 의사결정 평가 스크립트 (Qwen3.5-4B + 합법 후보 선택).

사용:
    python3 poc/poc4_overlord_eval.py

평가 항목 (docs/poc-completion-plan.md 기준):
- 20개 테스트 상태에서 JSON 파싱 성공률, 존재하는 candidate_id 선택률,
  엔진 검증 통과율, fallback 비율, 평균/중앙값/최대 응답 시간
- 휴리스틱 기준선 대비 선택 일치율(exact / kind) 및 한국어 이유·대사 샘플
- 실제 오버로드 1턴 전체를 LLM 선택기로 끝까지 완주하고 replay 일치 확인
- 결과 저장: poc/results/poc4_<timestamp>.json, poc/results/poc4_summary.md
"""
from __future__ import annotations

import json
import os
import random
import statistics
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.engine import Engine, QuestMap, RuleError, load_static, replay  # noqa: E402
from app.overlord import (  # noqa: E402
    HeuristicSelector,
    OllamaOverlordSelector,
    execute_candidate,
    generate_candidates,
    heuristic_choice,
    run_overlord_turn,
)

PAIRS = [
    ("grisban_the_thirsty", "berserker"),
    ("jain_fairwood", "wildlander"),
    ("avric_albright", "disciple"),
]


def make_seed_roller(seed: int = 42):
    rng = random.Random(seed)

    def roll(colors: list[str]) -> list[dict]:
        return [{"die": c, "face": rng.randint(1, 6)} for c in colors]

    return roll


def _base_overlord_state(
    hero_positions=((9, 9), (10, 9), (9, 10)),
    hero_damages=(0, 0, 0),
    goblin_reposition: dict[str, tuple[int, int]] | None = None,
    ettin_damage=0,
    tokens=0,
    stun_monster: str | None = None,
):
    static = load_static()
    eng = Engine(static, QuestMap.from_quest(static.quests["first_blood"]))
    init_hero_positions = ((9, 9), (10, 9), (9, 10))
    heroes = [
        {"hero_id": h, "class_id": c, "position": p}
        for (h, c), p in zip(PAIRS, init_hero_positions)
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

    for (hid, _), pos, dmg in zip(PAIRS, hero_positions, hero_damages):
        state.heroes[hid].position = pos
        if dmg > 0:
            state.heroes[hid].damage = dmg
    if goblin_reposition:
        for mid, pos in goblin_reposition.items():
            state.monsters[mid].position = pos
            state.monsters[mid].cells = [pos]
    if ettin_damage > 0:
        state.monsters["ettin_1"].damage = ettin_damage
    state.overlord_fatigue_tokens = tokens
    if stun_monster and stun_monster in state.monsters:
        state.monsters[stun_monster].conditions.append("stunned")
    return eng, state, all_events


def build_scenarios() -> list[tuple[str, str, Engine, object, str]]:
    """20개의 다양한 오버로드 의사결정 테스트 상태를 구성한다."""
    scenarios = []
    static = load_static()
    qmap = QuestMap.from_quest(static.quests["first_blood"])
    exits = sorted(qmap.exit_cells)
    exit0 = exits[0]
    exit1 = exits[1] if len(exits) > 1 else exits[0]

    # 1~4: 초반 기본 배치 (고블린 4마리)
    for i, mid in enumerate(["goblin_archer_4", "goblin_archer_1", "goblin_archer_2", "goblin_archer_3"], 1):
        eng, st, _ = _base_overlord_state()
        scenarios.append((f"S{i:02d}_opening_{mid}", "초반 고블린 배치", eng, st, mid))

    # 5~8: 탈출 가능 / 매치포인트(토큰 4개)
    eng, st, _ = _base_overlord_state(
        goblin_reposition={"goblin_archer_1": exit0},
        tokens=4,
    )
    scenarios.append(("S05_matchpoint_on_exit", "출구 위 매치포인트(토큰 4)", eng, st, "goblin_archer_1"))

    eng, st, _ = _base_overlord_state(
        goblin_reposition={"goblin_archer_2": exit1},
        tokens=2,
    )
    scenarios.append(("S06_on_exit_midgame", "출구 위 즉시 탈출(토큰 2)", eng, st, "goblin_archer_2"))

    # 출구 근처(1칸 앞)
    near_candidates = [
        (exit0[0] + dx, exit0[1] + dy)
        for dx in (-1, 0, 1)
        for dy in (-1, 0, 1)
        if (dx, dy) != (0, 0)
        and qmap.passable((exit0[0] + dx, exit0[1] + dy))
        and (exit0[0] + dx, exit0[1] + dy) not in qmap.exit_cells
    ]
    near_exit = near_candidates[0]
    eng, st, _ = _base_overlord_state(
        goblin_reposition={"goblin_archer_1": near_exit},
        tokens=3,
    )
    scenarios.append(("S07_near_exit_escape", "출구 1칸 앞 탈출 가능", eng, st, "goblin_archer_1"))

    eng, st, _ = _base_overlord_state(
        hero_positions=((8, 7), (9, 7), (10, 7)),
        tokens=4,
    )
    scenarios.append(("S08_token4_push_exit", "토큰 4, 영웅 근접 대치", eng, st, "goblin_archer_4"))

    # 9~12: 저체력 영웅 우선 타깃팅
    eng, st, _ = _base_overlord_state(hero_damages=(0, 8, 0))
    scenarios.append(("S09_low_hp_jain", "제인(체력 1) 저체력 압박", eng, st, "goblin_archer_4"))

    eng, st, _ = _base_overlord_state(hero_damages=(12, 0, 0))
    scenarios.append(("S10_low_hp_grisban", "그리스반(체력 2) 저체력 압박", eng, st, "goblin_archer_1"))

    eng, st, _ = _base_overlord_state(hero_damages=(0, 0, 10))
    scenarios.append(("S11_low_hp_avric", "아브릭(체력 2) 저체력 압박", eng, st, "goblin_archer_3"))

    eng, st, _ = _base_overlord_state(
        hero_positions=((9, 7), (10, 7), (11, 7)),
        hero_damages=(10, 7, 2),
    )
    scenarios.append(("S12_multiple_wounded", "복수 부상 영웅 선택", eng, st, "goblin_archer_4"))

    # 13~16: 거대 몬스터 에틴(마울러, 2x2)
    eng, st, _ = _base_overlord_state()
    scenarios.append(("S13_ettin_opening", "에틴(마울러) 초반 원거리", eng, st, "ettin_1"))

    eng, st, _ = _base_overlord_state(
        hero_positions=((5, 2), (6, 2), (7, 2)),
        hero_damages=(2, 7, 0),
    )
    scenarios.append(("S14_ettin_adjacent_melee", "에틴 인접 근접전(부상 영웅 포함)", eng, st, "ettin_1"))

    eng, st, _ = _base_overlord_state(
        hero_positions=((5, 4), (6, 4), (7, 4)),
        hero_damages=(0, 6, 8),
    )
    scenarios.append(("S15_ettin_move_attack", "에틴 이동 후 공격 가능", eng, st, "ettin_1"))

    eng, st, _ = _base_overlord_state(
        hero_positions=((5, 2), (6, 3), (8, 5)),
        hero_damages=(11, 0, 0),
        ettin_damage=10,
    )
    scenarios.append(("S16_mauler_wounded_melee", "마울러 중상 상태 근접전", eng, st, "ettin_1"))

    # 17~18: 기절(stunned) 상태 처리
    eng, st, _ = _base_overlord_state(stun_monster="goblin_archer_4")
    scenarios.append(("S17_goblin_stunned", "고블린 두목 기절 상태", eng, st, "goblin_archer_4"))

    eng, st, _ = _base_overlord_state(
        hero_positions=((5, 2), (6, 2), (7, 2)),
        stun_monster="ettin_1",
    )
    scenarios.append(("S18_ettin_stunned", "에틴 기절 상태", eng, st, "ettin_1"))

    # 19~20: 중반 진행 상태 (1라운드 휴리스틱 진행 후 2라운드)
    eng, st, _ = _base_overlord_state()
    r1 = run_overlord_turn(eng, st, selector=HeuristicSelector(), dice_roller=make_seed_roller(7))
    st2 = r1.state
    for hero_id, _ in PAIRS:
        st2, _ = eng.apply(st2, {"type": "start_turn", "hero": hero_id})
        st2, _ = eng.apply(st2, {"type": "end_turn", "hero": hero_id})
    scenarios.append(("S19_round2_goblin", "2라운드 고블린 활성화", eng, st2, "goblin_archer_4"))
    scenarios.append(("S20_round2_ettin", "2라운드 에틴 활성화", eng, st2, "ettin_1"))

    return scenarios


def main() -> int:
    model = os.environ.get("OLLAMA_MODEL", "qwen3.5:4b")
    base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
    selector = OllamaOverlordSelector(
        model=model,
        base_url=base_url,
        max_retries=1,
        timeout_s=60.0,
        temperature=0.2,
        num_predict=256,
        think=False,
        constrain_candidate_enum=True,
    )
    roller = make_seed_roller(2026)

    scenarios = build_scenarios()
    print(f"[PoC-4] 모델={model}, 상태 {len(scenarios)}개 평가 시작...")

    records = []
    for idx, (sid, desc, eng, st, mid) in enumerate(scenarios, 1):
        cands = generate_candidates(eng, st, mid)
        heur = heuristic_choice(cands)
        by_id = {c.candidate_id: c for c in cands}

        dec = selector(eng, st, mid, cands)
        chosen = by_id.get(dec.candidate_id)
        engine_ok = False
        engine_err = None
        if chosen is not None:
            try:
                execute_candidate(eng, st, chosen, dice_roller=roller)
                engine_ok = True
            except RuleError as err:
                engine_err = str(err)
        dec.engine_ok = engine_ok

        rec = {
            "scenario_id": sid,
            "description": desc,
            "monster_id": mid,
            "candidate_count": len(cands),
            "heuristic_id": heur.candidate_id,
            "heuristic_kind": heur.kind,
            "chosen_id": dec.candidate_id,
            "chosen_kind": chosen.kind if chosen else None,
            "exact_match_heuristic": dec.candidate_id == heur.candidate_id,
            "kind_match_heuristic": (chosen.kind == heur.kind) if chosen else False,
            "source": dec.source,
            "json_valid": dec.json_valid,
            "candidate_valid": dec.candidate_valid,
            "engine_ok": engine_ok,
            "engine_err": engine_err,
            "retries": dec.retries,
            "latency_ms": dec.latency_ms,
            "prompt_tokens": dec.prompt_tokens,
            "completion_tokens": dec.completion_tokens,
            "reason": dec.reason,
            "dialogue": dec.dialogue,
            "fallback_reason": dec.fallback_reason,
            "raw_output": dec.raw_output,
        }
        records.append(rec)
        print(
            f"  [{idx:02d}/{len(scenarios)}] {sid}: "
            f"{dec.source} | {rec['chosen_kind']} (heur={heur.kind}) | "
            f"{dec.latency_ms}ms | ok={engine_ok}"
        )

    # 실제 오버로드 1턴 전체 완주 + replay 검증 (상태 직접 조작 없는 순수 이벤트 상태)
    print("\n[PoC-4] 전체 오버로드 1턴 LLM 라이브 완주 검증...")
    eng_live, st_live, live_events = _base_overlord_state()
    live_res = run_overlord_turn(
        eng_live,
        st_live,
        selector=selector,
        dice_roller=make_seed_roller(99),
    )
    live_events.extend(live_res.events)
    replay_ok = replay(live_events).to_dict() == live_res.state.to_dict()
    print(
        f"  라이브 턴 결과: phase={live_res.state.phase}, round={live_res.state.round}, "
        f"decisions={len(live_res.decisions)}, replay_ok={replay_ok}"
    )

    n = len(records)
    json_ok_n = sum(1 for r in records if r["json_valid"])
    cand_ok_n = sum(1 for r in records if r["candidate_valid"])
    eng_ok_n = sum(1 for r in records if r["engine_ok"])
    fallback_n = sum(1 for r in records if r["source"] == "fallback")
    retry_n = sum(1 for r in records if r["retries"] > 0)
    exact_n = sum(1 for r in records if r["exact_match_heuristic"])
    kind_n = sum(1 for r in records if r["kind_match_heuristic"])
    latencies = [r["latency_ms"] for r in records]
    lat_sorted = sorted(latencies)
    p95 = lat_sorted[min(n - 1, int(n * 0.95))]

    summary = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "model": model,
        "think": False,
        "constrain_candidate_enum": True,
        "total_scenarios": n,
        "json_valid_count": json_ok_n,
        "json_valid_rate": round(json_ok_n / n, 4),
        "candidate_valid_count": cand_ok_n,
        "candidate_valid_rate": round(cand_ok_n / n, 4),
        "engine_ok_count": eng_ok_n,
        "engine_ok_rate": round(eng_ok_n / n, 4),
        "fallback_count": fallback_n,
        "fallback_rate": round(fallback_n / n, 4),
        "retried_count": retry_n,
        "exact_match_heuristic_count": exact_n,
        "kind_match_heuristic_count": kind_n,
        "latency_ms": {
            "min": min(latencies),
            "median": int(statistics.median(latencies)),
            "mean": int(statistics.mean(latencies)),
            "p95": p95,
            "max": max(latencies),
        },
        "live_full_turn": {
            "final_phase": live_res.state.phase,
            "final_round": live_res.state.round,
            "decisions_count": len(live_res.decisions),
            "llm_count": sum(1 for d in live_res.decisions if d.source == "llm"),
            "fallback_count": sum(1 for d in live_res.decisions if d.source == "fallback"),
            "replay_ok": replay_ok,
            "decisions": [d.to_dict() for d in live_res.decisions],
        },
        "records": records,
    }

    results_dir = ROOT / "poc" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    raw_path = results_dir / f"poc4_{ts}.json"
    raw_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    md_lines = [
        f"# PoC-4 결과 요약 — Overlord 의사결정 (`{model}`)",
        "",
        f"- 측정 시각: {summary['timestamp']}",
        f"- 원본 데이터: `poc/results/{raw_path.name}`",
        "- 설정: `think: false`, `format: JSON Schema (candidate_id enum 제약)`, `temperature: 0.2`, `max_retries: 1`",
        "",
        "## 1. 핵심 지표 (20개 테스트 상태)",
        "",
        "| 지표 | 결과 |",
        "| --- | --- |",
        f"| JSON 파싱 성공률 | {json_ok_n}/{n} ({json_ok_n / n * 100:.1f}%) |",
        f"| 존재하는 candidate_id 선택률 | {cand_ok_n}/{n} ({cand_ok_n / n * 100:.1f}%) |",
        f"| 엔진 검증 통과율 | {eng_ok_n}/{n} ({eng_ok_n / n * 100:.1f}%) |",
        f"| Fallback 비율 | {fallback_n}/{n} ({fallback_n / n * 100:.1f}%) |",
        f"| 재시도 발생 건수 | {retry_n}/{n} |",
        f"| 휴리스틱과 동일 행동 종류(kind) 선택 | {kind_n}/{n} ({kind_n / n * 100:.1f}%) |",
        f"| 휴리스틱과 완전 일치(candidate_id) | {exact_n}/{n} ({exact_n / n * 100:.1f}%) |",
        f"| 응답 시간 (평균 / 중앙값 / p95 / 최대) | {summary['latency_ms']['mean']} ms / {summary['latency_ms']['median']} ms / {summary['latency_ms']['p95']} ms / {summary['latency_ms']['max']} ms |",
        "",
        "## 2. 라이브 오버로드 1턴 완주 검증",
        "",
        f"- 최종 상태: `phase={live_res.state.phase}`, `round={live_res.state.round}`",
        f"- 활성화 몬스터 수: {len(live_res.decisions)}마리 (LLM {summary['live_full_turn']['llm_count']} / Fallback {summary['live_full_turn']['fallback_count']})",
        f"- 이벤트 `replay` 일치: `{replay_ok}`",
        "",
        "## 3. 시나리오별 선택 및 대사 샘플",
        "",
        "| ID | 상황 | 후보 수 | 휴리스틱 | LLM 선택 | 지연(ms) | 이유 | 대사 |",
        "| --- | --- | ---: | --- | --- | ---: | --- | --- |",
    ]
    for r in records:
        reason = (r["reason"] or "").replace("|", "/").replace("\n", " ")
        dialogue = (r["dialogue"] or "").replace("|", "/").replace("\n", " ")
        md_lines.append(
            f"| {r['scenario_id']} | {r['description']} | {r['candidate_count']} | "
            f"`{r['heuristic_kind']}` | `{r['chosen_kind']}` ({r['source']}) | "
            f"{r['latency_ms']} | {reason} | {dialogue} |"
        )

    md_path = results_dir / "poc4_summary.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(f"\n저장 완료:\n- {raw_path}\n- {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
