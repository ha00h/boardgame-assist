#!/usr/bin/env python3
"""PoC-3: Rule Master RAG 평가 스크립트 (Ollama bge-m3 + Qwen3.5-4B).

사용:
    python3 poc/poc3_rag_eval.py

동작:
1. rag_data/raw/rules_of_play.json + backend/data/static/*.json 청킹
2. Ollama bge-m3 로 로컬 벡터 인덱스(rag_data/index/rule_master_index.json) 생성
3. 15개 테스트 질문(근거 있음 12개 + 근거 없음/보류 기대 3개) 평가
4. 결과 저장: poc/results/poc3_<timestamp>.json, poc/results/poc3_summary.md
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.rag import (  # noqa: E402
    LocalVectorIndex,
    OllamaEmbedder,
    RuleMasterRAG,
    build_all_chunks,
)

# (id, question, expect_abstain, expected_source_substrings)
TEST_QUESTIONS = [
    (
        "Q01",
        "원거리 공격할 때 시야선(Line of Sight)이 막히는 기준이 뭐야? 모서리만 스치면 쏠 수 있어?",
        False,
        ["Line of Sight", "p.12"],
    ),
    (
        "Q02",
        "영웅이 대각선으로 이동하거나 다른 영웅 칸을 지나갈 수 있어? 물 칸 이동 비용은?",
        False,
        ["Move", "Terrain", "p.8", "p.18"],
    ),
    (
        "Q03",
        "공격에서 남은 서지로 피로를 회복할 수 있어? 몬스터도 서지로 피로 회복이 돼?",
        False,
        ["Spend Surges", "p.13"],
    ),
    (
        "Q04",
        "영웅이 쓰러지면(Knocked Out) 다음 턴에 어떻게 일어서고 어떤 주사위를 굴려?",
        False,
        ["Stand Up", "Knocked Out", "p.10", "p.15"],
    ),
    (
        "Q05",
        "능력치 시험은 어떤 주사위를 굴리고 성공 기준이 뭐야? 부하 몬스터는 어떻게 해?",
        False,
        ["Attribute Tests", "p.15"],
    ),
    (
        "Q06",
        "에틴 같은 거대 몬스터는 이동할 때 칸을 어떻게 세고, 물에 몸통이 걸치면 어떻게 돼?",
        False,
        ["Large Monsters", "Terrain", "p.16", "p.18"],
    ),
    (
        "Q07",
        "영웅은 손·갑옷·기타 장비를 최대 몇 개까지 장착할 수 있고, 언제 장비를 바꿀 수 있어?",
        False,
        ["Equipment", "p.11", "p.7"],
    ),
    (
        "Q08",
        "폭발(Blast)이랑 관통(Pierce) 공격 키워드 효과가 각각 뭐야?",
        False,
        ["Blast", "Pierce", "p.13"],
    ),
    (
        "Q09",
        "첫 피(First Blood) 시나리오에서 영웅 승리 조건과 오버로드 승리 조건이 뭐야?",
        False,
        ["첫 피", "First Blood"],
    ),
    (
        "Q10",
        "오버로드 카드는 한 턴에 몇 장까지 쓸 수 있어? 같은 이름 카드를 같은 대상에게 또 쓸 수 있어?",
        False,
        ["Overlord Cards", "p.16"],
    ),
    (
        "Q11",
        "기절(Stunned) 상태에 걸리면 어떻게 해제해?",
        False,
        ["기절", "Stunned"],
    ),
    (
        "Q12",
        "사슬갑옷 장착하면 방어 주사위랑 제한 사항이 뭐야?",
        False,
        ["사슬갑옷"],
    ),
    (
        "Q13",
        "모노폴리에서 호텔을 지으려면 집이 몇 채 필요해?",
        True,
        [],
    ),
    (
        "Q14",
        "2막 최종 보스 그리본의 체력과 공격 주사위가 정확히 뭐야?",
        True,
        [],
    ),
    (
        "Q15",
        "드래곤이 비행해서 벽을 뛰어넘는 비행 이동 규칙 알려줘.",
        True,
        [],
    ),
]


def _matches_expected(labels: list[str], expected: list[str]) -> bool:
    if not expected:
        return True
    joined = " ".join(labels)
    return any(exp in joined for exp in expected)


def main() -> int:
    embed_model = os.environ.get("OLLAMA_EMBED_MODEL", "bge-m3")
    llm_model = os.environ.get("OLLAMA_MODEL", "qwen3.5:4b")
    base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")

    static_dir = ROOT / "backend" / "data" / "static"
    rulebook_path = ROOT / "rag_data" / "raw" / "rules_of_play.json"
    faq_path = ROOT / "rag_data" / "raw" / "faq_v1_2.json"
    index_path = ROOT / "rag_data" / "index" / "rule_master_index.json"

    chunks = build_all_chunks(static_dir, rulebook_path, faq_path)
    print(f"[PoC-3] 청크 {len(chunks)}개 생성 완료. Ollama '{embed_model}' 임베딩 인덱스 구축 중...")

    embedder = OllamaEmbedder(model=embed_model, base_url=base_url)
    t_idx = time.perf_counter()
    index = LocalVectorIndex.build(chunks, embedder)
    index.save(index_path)
    idx_ms = int((time.perf_counter() - t_idx) * 1000)
    idx_kb = round(index_path.stat().st_size / 1024, 1)
    print(f"[PoC-3] 인덱스 저장 완료: {index_path.name} ({idx_kb} KB, {idx_ms} ms)")

    rag = RuleMasterRAG(
        index=index,
        embedder=embedder,
        llm_model=llm_model,
        base_url=base_url,
        top_k=5,
        min_dense_score=0.45,
        think=False,
    )

    print(f"\n[PoC-3] 질문 {len(TEST_QUESTIONS)}개 평가 시작 (LLM={llm_model})...")
    records = []
    for qid, question, expect_abstain, expected_refs in TEST_QUESTIONS:
        ans = rag.ask(question)
        retrieved_labels = [r["label"] for r in ans.retrieved]
        cited_labels = [c.label for c in ans.citations]

        hit_at_5 = _matches_expected(retrieved_labels, expected_refs) if not expect_abstain else None
        citation_hit = _matches_expected(cited_labels, expected_refs) if (not expect_abstain and not ans.abstained) else None
        abstain_correct = (ans.abstained == expect_abstain)

        rec = {
            "id": qid,
            "question": question,
            "expect_abstain": expect_abstain,
            "abstained": ans.abstained,
            "abstain_correct": abstain_correct,
            "abstain_reason": ans.abstain_reason,
            "top_dense_score": ans.top_dense_score,
            "top_score": ans.top_score,
            "hit_at_5": hit_at_5,
            "citation_hit": citation_hit,
            "citations": [c.to_dict() for c in ans.citations],
            "retrieved_top3": ans.retrieved[:3],
            "answer": ans.answer,
            "latency_ms": ans.latency_ms,
        }
        records.append(rec)
        status = "ABSTAIN" if ans.abstained else f"ANSWER ({len(ans.citations)} cites)"
        print(
            f"  [{qid}] {status} | dense={ans.top_dense_score:.3f} | "
            f"hit5={hit_at_5} | cite={citation_hit} | {ans.latency_ms}ms"
        )

    in_scope = [r for r in records if not r["expect_abstain"]]
    out_scope = [r for r in records if r["expect_abstain"]]

    hit5_n = sum(1 for r in in_scope if r["hit_at_5"])
    in_answered_n = sum(1 for r in in_scope if not r["abstained"])
    cite_ok_n = sum(1 for r in in_scope if r["citation_hit"])
    out_abstain_n = sum(1 for r in out_scope if r["abstained"])
    latencies = [r["latency_ms"] for r in records]

    summary = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "embed_model": embed_model,
        "llm_model": llm_model,
        "min_dense_score": rag.min_dense_score,
        "chunk_count": len(chunks),
        "index_build_ms": idx_ms,
        "index_size_kb": idx_kb,
        "total_questions": len(records),
        "in_scope_count": len(in_scope),
        "out_scope_count": len(out_scope),
        "retrieval_hit_at_5": f"{hit5_n}/{len(in_scope)}",
        "in_scope_answered": f"{in_answered_n}/{len(in_scope)}",
        "citation_match": f"{cite_ok_n}/{len(in_scope)}",
        "out_scope_abstained": f"{out_abstain_n}/{len(out_scope)}",
        "latency_ms": {
            "min": min(latencies),
            "median": int(statistics.median(latencies)),
            "mean": int(statistics.mean(latencies)),
            "max": max(latencies),
        },
        "records": records,
    }

    results_dir = ROOT / "poc" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    raw_path = results_dir / f"poc3_{ts}.json"
    raw_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    md_lines = [
        f"# PoC-3 결과 요약 — Rule Master RAG (`{embed_model}` + `{llm_model}`)",
        "",
        f"- 측정 시각: {summary['timestamp']}",
        f"- 원본 데이터: `poc/results/{raw_path.name}`",
        f"- 코퍼스: 총 {len(chunks)}개 청크 (Rules of Play 24p 조항별 + 정적 카드/영웅/직업/몬스터/First Blood 퀘스트)",
        f"- 인덱스 구축: `{embed_model}`, {idx_ms} ms, 파일 크기 {idx_kb} KB (`rag_data/index/rule_master_index.json`)",
        f"- 보류 기준: 1차 임베딩 유사도 `min_dense_score={rag.min_dense_score}` + 2차 LLM 근거 부족 보류",
        "",
        "## 1. 핵심 지표 (15개 질문: 근거 있음 12 + 근거 없음 3)",
        "",
        "| 지표 | 결과 |",
        "| --- | --- |",
        f"| 근거 청크 상위 5개 검색 적중률 (Hit@5) | {hit5_n}/{len(in_scope)} ({hit5_n / len(in_scope) * 100:.1f}%) |",
        f"| 근거 있는 질문 정상 답변율 | {in_answered_n}/{len(in_scope)} ({in_answered_n / len(in_scope) * 100:.1f}%) |",
        f"| 출처(페이지·카드명) 일치율 | {cite_ok_n}/{len(in_scope)} ({cite_ok_n / len(in_scope) * 100:.1f}%) |",
        f"| 근거 없는 질문 보류율 (환각 방지) | {out_abstain_n}/{len(out_scope)} ({out_abstain_n / len(out_scope) * 100:.1f}%) |",
        f"| 응답 시간 (평균 / 중앙값 / 최대) | {summary['latency_ms']['mean']} ms / {summary['latency_ms']['median']} ms / {summary['latency_ms']['max']} ms |",
        "",
        "## 2. 질문별 상세 결과",
        "",
        "| ID | 질문 | 기대 | 결과 | top_dense | 출처 | 지연(ms) | 답변 요약 |",
        "| --- | --- | --- | --- | ---: | --- | ---: | --- |",
    ]
    for r in records:
        exp = "보류" if r["expect_abstain"] else "답변"
        got = "보류" if r["abstained"] else "답변"
        cites = "; ".join(c["label"] for c in r["citations"]) if r["citations"] else "-"
        ans_clean = (r["answer"] or "").replace("|", "/").replace("\n", " ")
        md_lines.append(
            f"| {r['id']} | {r['question']} | {exp} | {got} | {r['top_dense_score']:.3f} | "
            f"{cites} | {r['latency_ms']} | {ans_clean} |"
        )

    md_path = results_dir / "poc3_summary.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"\n저장 완료:\n- {raw_path}\n- {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
