"""Rule Master RAG 질의응답 · 출처 표시 · 보류 (PoC-3).

질문 -> bge-m3 검색 -> (1차 점수 보류) -> Qwen3.5-4B 근거 기반 답변 + chunk_id 출처 강제 -> (2차 근거 부족 보류).
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
from dataclasses import asdict, dataclass, field
from typing import Any

from ..overlord.llm import ChatClient, OllamaClient
from .store import Embedder, LocalVectorIndex, SearchHit

DEFAULT_LLM_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3.5:4b")
DEFAULT_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")

ABSTAIN_MESSAGE = "제공된 룰북과 카드 데이터에서 정확한 근거를 찾지 못해 답변을 보류합니다."

RAG_SYSTEM_PROMPT = (
    "너는 보드게임 'Descent 2판: First Blood'의 Rule Master(룰 안내자)다.\n"
    "규칙:\n"
    "1. [근거 목록]에 있는 영어 룰북 원문이나 한국어 카드 내용을 읽고, 질문에 해당하는 규칙이 있으면 "
    "반드시 한국어로 정확하고 간결하게 번역·요약해 abstained=false로 답하라(2~4문장).\n"
    "2. 실제로 참고한 근거의 chunk_id만 used_chunk_ids에 넣어라.\n"
    "3. 오직 [근거 목록] 어디에도 질문의 답이 전혀 없을 때(다른 보드게임, 근거에 없는 2막 보스 수치, 존재하지 않는 규칙 등)만 "
    "추측하지 말고 abstained=true, used_chunk_ids=[]로 보류하라.\n"
    "4. 반드시 지정된 JSON 객체 하나만 출력하라."
)


def build_rag_schema(retrieved_chunk_ids: list[str]) -> dict[str, Any]:
    id_item: dict[str, Any] = {"type": "string"}
    if retrieved_chunk_ids:
        id_item["enum"] = list(retrieved_chunk_ids)
    return {
        "type": "object",
        "properties": {
            "used_chunk_ids": {
                "type": "array",
                "items": id_item,
            },
            "answer": {"type": "string"},
            "abstained": {"type": "boolean"},
        },
        "required": ["used_chunk_ids", "answer", "abstained"],
    }


@dataclass(frozen=True)
class Citation:
    chunk_id: str
    source_doc: str
    source_title: str
    page_no: int | None
    section: str
    label: str
    score: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RagAnswer:
    question: str
    answer: str
    abstained: bool
    abstain_reason: str | None = None
    citations: list[Citation] = field(default_factory=list)
    retrieved: list[dict[str, Any]] = field(default_factory=list)
    top_score: float = 0.0
    top_dense_score: float = 0.0
    latency_ms: int = 0
    model_name: str | None = None
    raw_output: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["citations"] = [c.to_dict() for c in self.citations]
        return data


def _to_citation(hit: SearchHit) -> Citation:
    c = hit.chunk
    return Citation(
        chunk_id=c.chunk_id,
        source_doc=c.source_doc,
        source_title=c.source_title,
        page_no=c.page_no,
        section=c.section,
        label=c.citation_label(),
        score=round(hit.score, 4),
    )


class RuleMasterRAG:
    """근거 기반 룰 안내 + 출처 강제 + 보류 파이프라인."""

    def __init__(
        self,
        index: LocalVectorIndex,
        embedder: Embedder,
        *,
        chat_client: ChatClient | None = None,
        llm_model: str = DEFAULT_LLM_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        top_k: int = 5,
        min_dense_score: float = 0.45,
        timeout_s: float = 45.0,
        temperature: float = 0.1,
        num_predict: int = 384,
        think: bool = False,
    ):
        self.index = index
        self.embedder = embedder
        self.chat_client: ChatClient = chat_client or OllamaClient(base_url=base_url)
        self.llm_model = llm_model
        self.top_k = top_k
        self.min_dense_score = min_dense_score
        self.timeout_s = timeout_s
        self.temperature = temperature
        self.num_predict = num_predict
        self.think = think

    def ask(self, question: str) -> RagAnswer:
        t0 = time.perf_counter()
        hits = self.index.search(question, self.embedder, top_k=self.top_k)
        retrieved_summary = [
            {
                "chunk_id": h.chunk.chunk_id,
                "label": h.chunk.citation_label(),
                "score": round(h.score, 4),
                "dense_score": round(h.dense_score, 4),
                "lexical_bonus": round(h.lexical_bonus, 4),
            }
            for h in hits
        ]

        if not hits:
            return RagAnswer(
                question=question,
                answer=ABSTAIN_MESSAGE,
                abstained=True,
                abstain_reason="검색 결과 없음",
                retrieved=retrieved_summary,
                latency_ms=int((time.perf_counter() - t0) * 1000),
                model_name=self.llm_model,
            )

        top_score = hits[0].score
        top_dense = hits[0].dense_score

        # 1차 보류: 임베딩 유사도가 기준 미만이면 LLM 호출 없이 즉시 보류
        if top_dense < self.min_dense_score:
            return RagAnswer(
                question=question,
                answer=ABSTAIN_MESSAGE,
                abstained=True,
                abstain_reason=f"검색 유사도 부족 (top_dense={top_dense:.3f} < {self.min_dense_score})",
                retrieved=retrieved_summary,
                top_score=round(top_score, 4),
                top_dense_score=round(top_dense, 4),
                latency_ms=int((time.perf_counter() - t0) * 1000),
                model_name=self.llm_model,
            )

        hit_by_id = {h.chunk.chunk_id: h for h in hits}
        evidence_blocks = []
        for h in hits:
            c = h.chunk
            evidence_blocks.append(
                f"[{c.chunk_id}] 출처: {c.citation_label()}\n{c.content}"
            )
        user_msg = (
            f"질문: {question}\n\n"
            "[근거 목록]\n"
            + "\n\n---\n\n".join(evidence_blocks)
        )
        schema = build_rag_schema(list(hit_by_id.keys()))
        messages = [
            {"role": "system", "content": RAG_SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ]

        try:
            resp = self.chat_client.chat(
                model=self.llm_model,
                messages=messages,
                fmt=schema,
                think=self.think,
                num_predict=self.num_predict,
                temperature=self.temperature,
                timeout_s=self.timeout_s,
                keep_alive="30m",
            )
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as err:
            return RagAnswer(
                question=question,
                answer=ABSTAIN_MESSAGE,
                abstained=True,
                abstain_reason=f"LLM 호출 오류: {err}",
                retrieved=retrieved_summary,
                top_score=round(top_score, 4),
                top_dense_score=round(top_dense, 4),
                latency_ms=int((time.perf_counter() - t0) * 1000),
                model_name=self.llm_model,
            )

        total_ms = int((time.perf_counter() - t0) * 1000)
        try:
            parsed = json.loads(resp.content.strip())
        except json.JSONDecodeError as err:
            return RagAnswer(
                question=question,
                answer=ABSTAIN_MESSAGE,
                abstained=True,
                abstain_reason=f"JSON 파싱 실패: {err.msg}",
                retrieved=retrieved_summary,
                top_score=round(top_score, 4),
                top_dense_score=round(top_dense, 4),
                latency_ms=total_ms,
                model_name=self.llm_model,
                raw_output=resp.content,
            )

        abstained = bool(parsed.get("abstained"))
        answer_text = str(parsed.get("answer") or "").strip()
        used_ids = [
            cid for cid in (parsed.get("used_chunk_ids") or [])
            if isinstance(cid, str) and cid in hit_by_id
        ]
        # 중복 제거(순서 보존)
        seen: set[str] = set()
        unique_ids = []
        for cid in used_ids:
            if cid not in seen:
                seen.add(cid)
                unique_ids.append(cid)

        # 2차 보류: LLM이 보류 판단했거나 유효 출처가 하나도 없으면 보류 처리
        if abstained or not unique_ids or not answer_text:
            return RagAnswer(
                question=question,
                answer=answer_text or ABSTAIN_MESSAGE,
                abstained=True,
                abstain_reason="근거 불충분으로 LLM 보류 판단",
                retrieved=retrieved_summary,
                top_score=round(top_score, 4),
                top_dense_score=round(top_dense, 4),
                latency_ms=total_ms,
                model_name=self.llm_model,
                raw_output=resp.content,
            )

        citations = [_to_citation(hit_by_id[cid]) for cid in unique_ids]
        return RagAnswer(
            question=question,
            answer=answer_text,
            abstained=False,
            citations=citations,
            retrieved=retrieved_summary,
            top_score=round(top_score, 4),
            top_dense_score=round(top_dense, 4),
            latency_ms=total_ms,
            model_name=self.llm_model,
            raw_output=resp.content,
        )
