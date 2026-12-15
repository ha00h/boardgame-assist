#!/opt/homebrew/anaconda3/bin/python
"""PoC-6: Base vs LoRA 동일 테스트셋(held-out test.jsonl) 정량·정성 비교 평가.

실행:
    /opt/homebrew/anaconda3/bin/python poc/poc6_base_vs_lora_eval.py

측정 항목 (docs/poc-completion-plan.md 기준, schema enum 강제 없이 순수 생성 평가):
- JSON 파싱 성공률
- 존재하는 candidate_id 선택률 (규칙/후보 준수율)
- 휴리스틱 정답 candidate_id 완전 일치율 & kind 일치율
- 대사 품질 자동 지표 (한자 미혼입, 숫자 미혼입, 메타 용어 미노출, 대사 중복률)
- 종류별(kind) 일치율 — v1에서 측정 불가했던 종류까지 확인
- 평균/중앙값/최대 응답 시간(ms) 및 MLX 피크 메모리(GB)

v2 변경 (finetune/EXPERIMENT_LOG.md 참조):
- 반복 패널티 적용 (v1 JSON 실패가 전부 이유 반복 루프였다)
- --adapter / --limit 인자로 체크포인트별 평가 가능
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import mlx.core as mx
from mlx_lm import generate, load
from mlx_lm.sample_utils import make_logits_processors, make_sampler

ROOT = Path(__file__).resolve().parent.parent
MODEL_ID = "mlx-community/Qwen3.5-4B-MLX-4bit"
ADAPTER_PATH = ROOT / "finetune" / "adapters" / "qwen35_4b_overlord"
TEST_PATH = ROOT / "finetune" / "data" / "test.jsonl"
RESULTS_DIR = ROOT / "poc" / "results"

_DIGIT_RE = re.compile(r"[0-9]")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_BANNED_META = ("토큰", "좌표", "게임", "주사위", "라운드", "턴", "칸", "마우스")


def _strip_fence(text: str) -> str:
    s = text.strip()
    if s.startswith("```"):
        lines = s.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        return "\n".join(lines).strip()
    return s


def _extract_valid_ids_and_kinds(row: dict) -> dict[str, str]:
    meta_kinds = (row.get("meta") or {}).get("candidate_kinds")
    if isinstance(meta_kinds, dict) and meta_kinds:
        return meta_kinds
    user_content = row["messages"][1]["content"]
    idx = user_content.find("{")
    view = json.loads(user_content[idx:])
    return {c["candidate_id"]: c["kind"] for c in view["candidates"]}


def _eval_model(label: str, adapter_path: str | None, rows: list[dict], repetition_penalty: float = 1.15) -> dict:
    print(f"\n[PoC-6] {label} 모델 로드 중... (adapter={adapter_path or 'None'})")
    mx.reset_peak_memory()
    t_load = time.perf_counter()
    model, tokenizer = load(MODEL_ID, adapter_path=adapter_path)
    load_ms = int((time.perf_counter() - t_load) * 1000)
    print(f"  로드 완료 ({load_ms} ms). 테스트 {len(rows)}건 추론 시작...")

    sampler = make_sampler(temp=0.0)
    logits_processors = make_logits_processors(
        repetition_penalty=repetition_penalty,
        repetition_context_size=64,
    )
    records = []

    for idx, row in enumerate(rows, 1):
        msgs = row["messages"][:2]  # system + user
        gold = json.loads(row["messages"][2]["content"])
        valid_map = _extract_valid_ids_and_kinds(row)
        gold_id = gold["candidate_id"]
        gold_kind = valid_map[gold_id]

        prompt = tokenizer.apply_chat_template(
            msgs,
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        t0 = time.perf_counter()
        raw = generate(
            model,
            tokenizer,
            prompt=prompt,
            max_tokens=200,
            sampler=sampler,
            logits_processors=logits_processors,
            verbose=False,
        )
        lat_ms = int((time.perf_counter() - t0) * 1000)

        cleaned = _strip_fence(raw)
        parsed = None
        json_ok = False
        cand_ok = False
        exact_match = False
        kind_match = False
        chosen_id = None
        chosen_kind = None
        reason = ""
        dialogue = ""
        no_cjk = False
        no_digits = False
        no_meta = False

        try:
            obj = json.loads(cleaned)
            if isinstance(obj, dict) and all(
                isinstance(obj.get(k), str) for k in ("candidate_id", "reason", "dialogue")
            ):
                parsed = obj
                json_ok = True
                chosen_id = obj["candidate_id"].strip()
                reason = obj["reason"].strip()
                dialogue = obj["dialogue"].strip()
                if chosen_id in valid_map:
                    cand_ok = True
                    chosen_kind = valid_map[chosen_id]
                    exact_match = chosen_id == gold_id
                    kind_match = chosen_kind == gold_kind
                if dialogue:
                    no_cjk = not bool(_CJK_RE.search(dialogue))
                    no_digits = not bool(_DIGIT_RE.search(dialogue))
                    no_meta = not any(w in dialogue for w in _BANNED_META)
        except json.JSONDecodeError:
            pass

        clean_dialogue = bool(dialogue) and no_cjk and no_digits and no_meta
        records.append(
            {
                "idx": idx,
                "monster_id": row["meta"]["monster_id"],
                "gold_id": gold_id,
                "gold_kind": gold_kind,
                "chosen_id": chosen_id,
                "chosen_kind": chosen_kind,
                "json_ok": json_ok,
                "cand_ok": cand_ok,
                "exact_match": exact_match,
                "kind_match": kind_match,
                "no_cjk": no_cjk,
                "no_digits": no_digits,
                "no_meta": no_meta,
                "clean_dialogue": clean_dialogue,
                "latency_ms": lat_ms,
                "reason": reason,
                "dialogue": dialogue,
                "raw": raw,
            }
        )
        if idx % 10 == 0 or idx == len(rows):
            print(
                f"  [{label}] {idx:02d}/{len(rows)} | "
                f"json={sum(r['json_ok'] for r in records)}/{idx} | "
                f"cand={sum(r['cand_ok'] for r in records)}/{idx} | "
                f"exact={sum(r['exact_match'] for r in records)}/{idx}"
            )

    # 종류별 일치율과 대사 중복률
    per_kind: dict[str, dict[str, int]] = {}
    for r in records:
        bucket = per_kind.setdefault(r["gold_kind"], {"n": 0, "kind_match": 0, "exact_match": 0})
        bucket["n"] += 1
        bucket["kind_match"] += int(r["kind_match"])
        bucket["exact_match"] += int(r["exact_match"])
    dialogues = [r["dialogue"] for r in records if r["dialogue"]]
    dialogue_counts = Counter(dialogues)
    most_common_dialogue, most_common_count = (
        dialogue_counts.most_common(1)[0] if dialogue_counts else ("", 0)
    )

    peak_gb = round(mx.get_peak_memory() / (1024**3), 2)
    n = len(records)
    lats = [r["latency_ms"] for r in records]
    del model, tokenizer
    mx.clear_cache()

    return {
        "label": label,
        "load_ms": load_ms,
        "peak_memory_gb": peak_gb,
        "n": n,
        "json_ok": sum(r["json_ok"] for r in records),
        "cand_ok": sum(r["cand_ok"] for r in records),
        "exact_match": sum(r["exact_match"] for r in records),
        "kind_match": sum(r["kind_match"] for r in records),
        "no_cjk": sum(r["no_cjk"] for r in records),
        "no_digits": sum(r["no_digits"] for r in records),
        "no_meta": sum(r["no_meta"] for r in records),
        "clean_dialogue": sum(r["clean_dialogue"] for r in records),
        "per_kind": per_kind,
        "dialogue_unique": len(dialogue_counts),
        "dialogue_total": len(dialogues),
        "dialogue_most_common": most_common_dialogue,
        "dialogue_most_common_count": most_common_count,
        "latency_ms": {
            "mean": int(statistics.mean(lats)),
            "median": int(statistics.median(lats)),
            "max": max(lats),
        },
        "records": records,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="PoC-6 Base vs LoRA 평가")
    parser.add_argument("--adapter", default=str(ADAPTER_PATH), help="LoRA 어댑터 경로 (체크포인트 비교용)")
    parser.add_argument("--limit", type=int, default=0, help="테스트 건수 제한 (0=전체)")
    parser.add_argument("--repetition-penalty", type=float, default=1.15)
    parser.add_argument("--skip-base", action="store_true", help="Base 평가 생략 (체크포인트 비교 시)")
    args = parser.parse_args()

    rows = [json.loads(line) for line in TEST_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.limit:
        rows = rows[: args.limit]
    base_res = None if args.skip_base else _eval_model("Base", None, rows, args.repetition_penalty)
    lora_res = _eval_model("LoRA", args.adapter, rows, args.repetition_penalty)
    if base_res is None:
        base_res = lora_res  # 요약 표 형식 유지용 (변화 0으로 표시됨)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    raw_path = RESULTS_DIR / f"poc6_{ts}.json"
    payload = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "model": MODEL_ID,
        "adapter_path": args.adapter,
        "repetition_penalty": args.repetition_penalty,
        "test_count": len(rows),
        "base": base_res,
        "lora": lora_res,
    }
    raw_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    n = len(rows)

    def pct(v: int) -> str:
        return f"{v}/{n} ({v / n * 100:.1f}%)"

    md_lines = [
        f"# PoC-6 결과 요약 — Base vs LoRA 비교 (`{MODEL_ID}`)",
        "",
        f"- 측정 시각: {payload['timestamp']}",
        f"- 원본 데이터: `poc/results/{raw_path.name}`",
        f"- 평가 조건: 학습에 미포함된 held-out 테스트 **{n}건** (`finetune/data/test.jsonl`), `enable_thinking=False`, `temp=0.0`, 반복 패널티 {args.repetition_penalty}, **스키마 enum 강제 없는 순수 생성**",
        "",
        "## 1. Base vs LoRA 정량 비교",
        "",
        "| 지표 | Base (`Qwen3.5-4B-MLX-4bit`) | LoRA (`qwen35_4b_overlord`) | 변화 |",
        "| --- | --- | --- | --- |",
        f"| JSON 파싱 성공률 | {pct(base_res['json_ok'])} | {pct(lora_res['json_ok'])} | {lora_res['json_ok'] - base_res['json_ok']:+d}건 |",
        f"| 존재하는 `candidate_id` 선택률 | {pct(base_res['cand_ok'])} | {pct(lora_res['cand_ok'])} | {lora_res['cand_ok'] - base_res['cand_ok']:+d}건 |",
        f"| 행동 종류(`kind`) 일치율 | {pct(base_res['kind_match'])} | {pct(lora_res['kind_match'])} | {lora_res['kind_match'] - base_res['kind_match']:+d}건 |",
        f"| 최적 `candidate_id` 완전 일치율 | {pct(base_res['exact_match'])} | {pct(lora_res['exact_match'])} | {lora_res['exact_match'] - base_res['exact_match']:+d}건 |",
        f"| 깨끗한 한국어 대사 비율 (한자·숫자·메타 용어 없음) | {pct(base_res['clean_dialogue'])} | {pct(lora_res['clean_dialogue'])} | {lora_res['clean_dialogue'] - base_res['clean_dialogue']:+d}건 |",
        f"| 평균 / 중앙값 응답 시간 | {base_res['latency_ms']['mean']} ms / {base_res['latency_ms']['median']} ms | {lora_res['latency_ms']['mean']} ms / {lora_res['latency_ms']['median']} ms | - |",
        f"| MLX 피크 메모리 | {base_res['peak_memory_gb']} GB | {lora_res['peak_memory_gb']} GB | - |",
        f"| 대사 종류 수 (중복률) | {base_res['dialogue_unique']}/{base_res['dialogue_total']} | {lora_res['dialogue_unique']}/{lora_res['dialogue_total']} | - |",
        f"| 가장 많이 반복된 대사 비율 | {base_res['dialogue_most_common_count']}/{n} | {lora_res['dialogue_most_common_count']}/{n} | - |",
        "",
        "## 2. 종류별 일치율 (LoRA)",
        "",
        "| 정답 kind | 건수 | kind 일치 | 완전 일치 |",
        "| --- | ---: | ---: | ---: |",
    ]
    for kind in sorted(lora_res["per_kind"]):
        b = lora_res["per_kind"][kind]
        md_lines.append(f"| `{kind}` | {b['n']} | {b['kind_match']}/{b['n']} | {b['exact_match']}/{b['n']} |")
    md_lines += [
        "",
        "## 3. 대사·선택 샘플 비교 (앞 10건)",
        "",
        "| # | 정답 kind | Base 선택 | Base 대사 | LoRA 선택 | LoRA 대사 |",
        "| ---: | --- | --- | --- | --- | --- |",
    ]
    for b, l in zip(base_res["records"][:10], lora_res["records"][:10]):
        bd = (b["dialogue"] or b["raw"][:60]).replace("|", "/").replace("\n", " ")
        ld = (l["dialogue"] or l["raw"][:60]).replace("|", "/").replace("\n", " ")
        b_tag = f"`{b['chosen_kind']}`" + (" ✓" if b["exact_match"] else "")
        l_tag = f"`{l['chosen_kind']}`" + (" ✓" if l["exact_match"] else "")
        md_lines.append(f"| {b['idx']} | `{b['gold_kind']}` | {b_tag} | {bd} | {l_tag} | {ld} |")

    md_path = RESULTS_DIR / "poc6_summary.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"\n저장 완료:\n- {raw_path}\n- {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
