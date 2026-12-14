#!/usr/bin/env python3
"""PoC-3 추가 평가: 공식 ERRATA & FAQ V1.2 (2~5쪽) 16문항 테스트.

현재 인덱스(Rules of Play 24p + 정적 카드/First Blood 데이터, FAQ 미포함)가
실제 플레이어가 묻는 공식 FAQ 엣지 케이스 질문에 얼마나 정확히 답하고,
인덱스 범위 밖 질문(다른 퀘스트·확장팩)에서는 제대로 보류하는지 검증한다.

사용:
    python3 poc/poc3_faq_eval.py
"""
from __future__ import annotations

import json
import os
import statistics
import sys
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

# (id, page, category, question, official_faq_answer, in_current_corpus)
FAQ_QUESTIONS = [
    # Page 2
    (
        "F01", 2, "일반룰",
        "영웅 플레이어들은 첫 영웅이 행동을 시작하기 전에 차례를 미리 다 정해야 합니까?",
        "아니오. 누가 첫 번째 턴을 진행할지만 정하고, 각 영웅 턴이 끝난 뒤에 다음 차례를 정할 수 있다.",
        True,
    ),
    (
        "F02", 2, "시야·인접",
        "말이 있는 칸의 코너를 목표로 시야를 시험할 때, 해당 칸에 서있는 말도 시야를 막습니까?",
        "예. 선이 막힌 칸(말·장애물)을 지나가면 목표 칸은 시야에 없다(목표 칸도 마찬가지).",
        True,
    ),
    (
        "F03", 2, "시야·인접",
        "벽(지도 조각의 검정색 가장자리)으로 막혀있는 칸들은 서로 인접한 칸입니까?",
        "아니오. 벽으로 막힌 칸들은 인접하지도 않고 시야에도 없다.",
        True,
    ),
    (
        "F04", 2, "상태이상",
        "스턴(기절) 상태이상은 해당 말의 턴을 완전히 무효로 합니까?",
        "아니오. 첫 행동으로 기절 카드/토큰을 버리고, 이후 두 번째 행동을 이행할 수 있다.",
        True,
    ),
    (
        "F05", 2, "상태이상",
        "말이 이동 행동 중에 이동불가가 된다면 어떻게 합니까?",
        "해당 말의 이동 행동은 즉시 끝나고 이동 점수는 0이 된다.",
        True,
    ),
    (
        "F06", 2, "기절한 영웅",
        "자신의 턴 중에 영웅이 패배하면 어떻게 됩니까?",
        "해당 영웅의 턴은 즉시 끝난다.",
        True,
    ),
    # Page 3
    (
        "F07", 3, "기절한 영웅",
        "쓰러진(기절한) 영웅은 일어나기(Stand Up) 행동을 한 후에 다른 행동을 할 수 있습니까?",
        "아니오. 일어나기 행동을 하면 해당 영웅의 턴이 즉시 끝난다.",
        True,
    ),
    (
        "F08", 3, "이동",
        "만약 말이 이동 행동을 멈추고 다른 행동을 한다면, 해당 말은 빈칸에 있어야 합니까?",
        "예. 말은 이동을 끝내거나 중단할 때 반드시 빈칸에 서있어야 한다.",
        True,
    ),
    (
        "F09", 3, "거대 몬스터",
        "거대 몬스터가 용암이 있는 칸에 걸쳐져 있다면 상처를 입습니까?",
        "아니오. 용암 칸에 들어갈 때만 상처를 입으며, 이동을 끝낸 칸에만 들어간 것으로 간주된다.",
        True,
    ),
    (
        "F10", 3, "사역마",
        "말로 취급되는 사역마가 피로도를 얻게 되면 어떻게 됩니까?",
        "몬스터와 마찬가지로 해당하는 수의 상처(피해)를 대신 얻는다.",
        True,
    ),
    # Page 4
    (
        "F11", 4, "몬스터",
        "거대 몬스터가 이동을 중단하고 다른 행동을 할 때, 서 있는 칸은 모두 빈칸이어야 합니까?",
        "예. 놓여져 있는 모든 칸이 비어있지 않으면 이동 행동을 중단할 수 없다.",
        True,
    ),
    (
        "F12", 4, "몬스터·오버로드 카드",
        "오버로드 카드 '광분'을 몬스터에게 사용하면 활성화 중에 2번의 공격 행동을 할 수 있습니까?",
        "예. 광분 카드가 사용된 몬스터는 활성화 중에 2번의 공격 행동을 할 수 있다.",
        True,
    ),
    (
        "F13", 4, "오버로드 카드",
        "'고통의 말' 카드는 영웅이 얻는 각 상처마다 피로도를 1개씩 얻게 합니까?",
        "아니오. 상처를 입을 때마다 피로도를 1개씩 얻는다(예: 상처 3개 받아도 피로 1개).",
        True,
    ),
    (
        "F14", 4, "퀘스트 가이드(범위 밖)",
        "'뚱뚱한 고블린' 접전 2에서 스프릭이 남아있는 수감자들을 집어들고 심문할 수 있습니까?",
        "(FAQ 원문: 집어들고 옮길 수 있으나 고문실 안에서만 심문 가능) — 현재 코퍼스 범위 밖 → 보류 기대",
        False,
    ),
    # Page 5
    (
        "F15", 5, "퀘스트 가이드(범위 밖)",
        "'그림자 금고'에서 자카렛이 패배하고 입구에 놓일 때 모든 생명력이 회복된 상태로 놓입니까?",
        "(FAQ 원문: 예, 모두 회복) — 현재 코퍼스 범위 밖 → 보류 기대",
        False,
    ),
    (
        "F16", 5, "웜의 소굴 확장(범위 밖)",
        "영웅이 패배하면 그 영웅의 캐릭터판에 있는 용맹 토큰들도 버려야 합니까?",
        "(FAQ 원문: 아니오, 웜의 소굴 확장 규칙) — 현재 코퍼스 범위 밖 → 보류 기대",
        False,
    ),
]


def main() -> int:
    embed_model = os.environ.get("OLLAMA_EMBED_MODEL", "bge-m3")
    llm_model = os.environ.get("OLLAMA_MODEL", "qwen3.5:4b")
    base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")

    static_dir = ROOT / "backend" / "data" / "static"
    rulebook_path = ROOT / "rag_data" / "raw" / "rules_of_play.json"
    faq_path = ROOT / "rag_data" / "raw" / "faq_v1_2.json"
    index_path = ROOT / "rag_data" / "index" / "rule_master_index.json"

    embedder = OllamaEmbedder(model=embed_model, base_url=base_url)
    chunks = build_all_chunks(static_dir, rulebook_path, faq_path)
    index = LocalVectorIndex.build(chunks, embedder)
    index.save(index_path)

    rag = RuleMasterRAG(
        index=index,
        embedder=embedder,
        llm_model=llm_model,
        base_url=base_url,
        top_k=5,
        min_dense_score=0.45,
        think=False,
    )

    print(f"[PoC-3 FAQ] 공식 FAQ 2~5쪽 {len(FAQ_QUESTIONS)}문항 평가 시작 (코퍼스: 룰북+FAQ+정적카드 {len(chunks)}청크)...")
    records = []
    for fid, page, cat, q, official, in_corpus in FAQ_QUESTIONS:
        ans = rag.ask(q)
        rec = {
            "id": fid,
            "faq_page": page,
            "category": cat,
            "question": q,
            "official_faq_answer": official,
            "in_current_corpus": in_corpus,
            "abstained": ans.abstained,
            "abstain_reason": ans.abstain_reason,
            "top_dense_score": ans.top_dense_score,
            "citations": [c.to_dict() for c in ans.citations],
            "answer": ans.answer,
            "latency_ms": ans.latency_ms,
        }
        records.append(rec)
        tag = "ABSTAIN" if ans.abstained else f"ANSWER ({len(ans.citations)} cites)"
        scope = "IN " if in_corpus else "OUT"
        print(f"  [{fid} p.{page} {scope}] {tag} | dense={ans.top_dense_score:.3f} | {ans.latency_ms}ms")

    in_recs = [r for r in records if r["in_current_corpus"]]
    out_recs = [r for r in records if not r["in_current_corpus"]]
    in_answered = sum(1 for r in in_recs if not r["abstained"])
    out_abstained = sum(1 for r in out_recs if r["abstained"])
    lats = [r["latency_ms"] for r in records]

    summary = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "note": "공식 ERRATA & FAQ V1.2 (2~5쪽) 16문항을 FAQ 미포함 인덱스(Rules of Play + 정적 카드)로 평가",
        "in_corpus_answered": f"{in_answered}/{len(in_recs)}",
        "out_corpus_abstained": f"{out_abstained}/{len(out_recs)}",
        "latency_ms": {
            "mean": int(statistics.mean(lats)),
            "median": int(statistics.median(lats)),
            "max": max(lats),
        },
        "records": records,
    }

    results_dir = ROOT / "poc" / "results"
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    raw_path = results_dir / f"poc3_faq_{ts}.json"
    raw_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    md_lines = [
        "# PoC-3 추가 평가 — 공식 FAQ V1.2 (2~5쪽) 16문항 (FAQ 코퍼스 추가 후)",
        "",
        f"- 측정 시각: {summary['timestamp']}",
        f"- 원본 데이터: `poc/results/{raw_path.name}`",
        f"- 조건: Rules of Play 24p + **공식 ERRATA & FAQ V1.2 (핵심 1~4쪽)** + 정적 카드/First Blood ({len(chunks)}청크)",
        "",
        "## 1. 요약",
        "",
        "| 지표 | 결과 |",
        "| --- | --- |",
        f"| 코퍼스 내 질문(13문항) 답변율 | {in_answered}/{len(in_recs)} ({in_answered / len(in_recs) * 100:.1f}%) |",
        f"| 코퍼스 밖 질문(3문항: 다른 퀘스트·확장팩) 보류율 | {out_abstained}/{len(out_recs)} ({out_abstained / len(out_recs) * 100:.1f}%) |",
        f"| 응답 시간 (평균 / 중앙값 / 최대) | {summary['latency_ms']['mean']} ms / {summary['latency_ms']['median']} ms / {summary['latency_ms']['max']} ms |",
        "",
        "## 2. 문항별 비교 (공식 FAQ 정답 vs RAG 답변)",
        "",
        "| ID | FAQ 쪽 | 영역 | 범위 | 결과 | top_dense | 출처 | 공식 FAQ 정답 | RAG 답변 |",
        "| --- | ---: | --- | --- | --- | ---: | --- | --- | --- |",
    ]
    for r in records:
        scope = "코퍼스 내" if r["in_current_corpus"] else "범위 밖"
        got = "보류" if r["abstained"] else "답변"
        cites = "; ".join(c["label"] for c in r["citations"]) if r["citations"] else "-"
        off = r["official_faq_answer"].replace("|", "/")
        ans_clean = (r["answer"] or "").replace("|", "/").replace("\n", " ")
        md_lines.append(
            f"| {r['id']} | p.{r['faq_page']} | {r['category']} | {scope} | {got} | "
            f"{r['top_dense_score']:.3f} | {cites} | {off} | {ans_clean} |"
        )

    md_path = results_dir / "poc3_faq_summary.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"\n저장 완료:\n- {raw_path}\n- {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
