#!/usr/bin/env python3
"""Kapitsa 게이트 테스트: held-out 후보 선택 10건을 JSON Schema 강제로 평가한다.

왜: PoC-6 LoRA의 약점은 JSON 파싱(75%)이었다. Kapitsa는 response_format
JSON Schema를 토큰 마스킹으로 강제해 candidate_id를 합법 후보 enum으로
제한할 수 있다고 한다. 이 스크립트는 그 주장을 실제 held-out 데이터로 검증한다.

게이트 (finetune/EXPERIMENT_LOG.md 참조):
- JSON 파싱 10/10
- 후보 정확도(kind/완전 일치)가 기존 LoRA 평가 이상
- 건당 응답 시간이 기존 LoRA 평균(3,955ms) 이하
하나라도 미달이면 발표 후로 연기하고 기존 구성을 유지한다.

사용:
    # 먼저 다른 터미널에서 서버 실행
    kapitsa serve --private --model ./fused_model
    # 그다음
    python3 poc/kapitsa_gate_test.py [--limit 10] [--model MODEL_ID]
"""
from __future__ import annotations

import argparse
import json
import statistics
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEST_PATH = ROOT / "finetune" / "data" / "test.jsonl"
DEFAULT_URL = "http://127.0.0.1:8000/v1/chat/completions"


def main() -> int:
    parser = argparse.ArgumentParser(description="Kapitsa 게이트 테스트")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--model", default="default", help="서버에 로드된 모델 ID (kapitsa models로 확인)")
    args = parser.parse_args()

    rows = [
        json.loads(line)
        for line in TEST_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ][: args.limit]

    records = []
    for idx, row in enumerate(rows, 1):
        valid_map = row["meta"]["candidate_kinds"]
        gold_id = json.loads(row["messages"][2]["content"])["candidate_id"]
        gold_kind = valid_map[gold_id]
        schema = {
            "type": "object",
            "properties": {
                "candidate_id": {"type": "string", "enum": list(valid_map.keys())},
                # 문자열 길이까지 스키마로 제한해 반복 생성으로 잘리는 경우를 막는다
                "dialogue": {"type": "string", "maxLength": 80},
                "reason": {"type": "string", "maxLength": 80},
            },
            "required": ["candidate_id", "dialogue", "reason"],
            "additionalProperties": False,
        }
        payload = {
            "model": args.model,
            "messages": row["messages"][:2],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "overlord_decision", "schema": schema, "strict": True},
            },
            # Kapitsa Chat Completions는 thinking이 기본 켜짐이라 반드시 끈다
            "reasoning_effort": "none",
            "temperature": 0.0,
            # 스키마 강제는 형식만 보장하고 문자열 길이는 제한하지 않는다.
            # 대사/이유가 반복 생성으로 길어지는 경우를 막기 위해 출력 상한을 둔다.
            "max_tokens": 256,
        }
        req = urllib.request.Request(
            args.url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            content = body["choices"][0]["message"]["content"]
        except Exception as err:  # noqa: BLE001 - 게이트 테스트라 오류를 기록하고 계속
            content = ""
            print(f"[{idx}] 요청 오류: {err}")
        lat_ms = int((time.perf_counter() - t0) * 1000)

        json_ok = False
        chosen_id = None
        dialogue = ""
        try:
            obj = json.loads(content)
            if isinstance(obj, dict) and all(
                isinstance(obj.get(k), str) for k in ("candidate_id", "dialogue", "reason")
            ):
                json_ok = True
                chosen_id = obj["candidate_id"].strip()
                dialogue = obj["dialogue"].strip()
        except json.JSONDecodeError:
            pass

        chosen_kind = valid_map.get(chosen_id) if chosen_id else None
        records.append(
            {
                "idx": idx,
                "gold_kind": gold_kind,
                "chosen_kind": chosen_kind,
                "json_ok": json_ok,
                "cand_ok": chosen_id in valid_map if chosen_id else False,
                "exact_match": chosen_id == gold_id,
                "kind_match": chosen_kind == gold_kind,
                "latency_ms": lat_ms,
                "dialogue": dialogue,
                "raw": content,
            }
        )
        print(
            f"[{idx}/{len(rows)}] json={'OK' if json_ok else 'FAIL'} "
            f"kind={chosen_kind} (정답 {gold_kind}) {lat_ms}ms | {dialogue}"
        )

    n = len(records)
    lats = [r["latency_ms"] for r in records]
    print("\n=== 게이트 판정 ===")
    print(f"JSON 파싱: {sum(r['json_ok'] for r in records)}/{n} (기준 {n}/{n})")
    print(f"후보 유효: {sum(r['cand_ok'] for r in records)}/{n}")
    print(f"kind 일치: {sum(r['kind_match'] for r in records)}/{n} (기존 LoRA 70%)")
    print(f"완전 일치: {sum(r['exact_match'] for r in records)}/{n} (기존 LoRA 57.5%)")
    print(
        f"응답 시간 평균 {int(statistics.mean(lats))}ms / 중앙값 {int(statistics.median(lats))}ms "
        f"(기존 LoRA 평균 3,955ms)"
    )
    gate = (
        all(r["json_ok"] for r in records)
        and sum(r["kind_match"] for r in records) / n >= 0.70
        and statistics.mean(lats) <= 3955
    )
    print(f"게이트: {'통과' if gate else '미달 — 발표 후로 연기, 기존 구성 유지'}")
    return 0 if gate else 1


if __name__ == "__main__":
    raise SystemExit(main())
