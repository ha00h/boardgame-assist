"""Rule Master RAG 임베딩 및 로컬 벡터 저장소 (PoC-3).

- 임베딩: Ollama /api/embed (기본 모델: bge-m3, 한국어·영어 다국어 지원)
- 벡터 저장소: 표준 라이브러리 기반 경량 JSON 인덱스 (정규화 코사인 유사도 + 키워드 보너스)
"""
from __future__ import annotations

import json
import math
import os
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .chunker import RuleChunk

DEFAULT_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
DEFAULT_EMBED_MODEL = os.environ.get("OLLAMA_EMBED_MODEL", "bge-m3")

_TOKEN_RE = re.compile(r"[0-9A-Za-z가-힣]{2,}")


def _normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0.0:
        return vec
    return [x / norm for x in vec]


def _dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _tokenize(text: str) -> set[str]:
    return {t.lower() for t in _TOKEN_RE.findall(text)}


class Embedder(Protocol):
    model: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class OllamaEmbedder:
    """표준 라이브러리 urllib 기반 Ollama /api/embed 클라이언트."""

    def __init__(
        self,
        model: str = DEFAULT_EMBED_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        timeout_s: float = 60.0,
        batch_size: int = 16,
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s
        self.batch_size = max(1, batch_size)

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        out: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i : i + self.batch_size]
            body = {"model": self.model, "input": batch}
            req = urllib.request.Request(
                f"{self.base_url}/api/embed",
                data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            embeddings = payload.get("embeddings") or []
            if len(embeddings) != len(batch):
                raise RuntimeError(
                    f"임베딩 개수 불일치: 요청 {len(batch)}, 응답 {len(embeddings)}"
                )
            out.extend(_normalize([float(x) for x in vec]) for vec in embeddings)
        return out


@dataclass(frozen=True)
class SearchHit:
    chunk: RuleChunk
    score: float
    dense_score: float
    lexical_bonus: float


class LocalVectorIndex:
    """로컬 JSON 기반 정규화 벡터 인덱스 + 하이브리드 키워드 보너스."""

    def __init__(
        self,
        chunks: list[RuleChunk],
        vectors: list[list[float]],
        embed_model: str = DEFAULT_EMBED_MODEL,
    ):
        if len(chunks) != len(vectors):
            raise ValueError("chunks와 vectors 길이가 같아야 합니다.")
        self.chunks = chunks
        self.vectors = vectors
        self.embed_model = embed_model
        self._chunk_tokens = [
            _tokenize(f"{c.source_title} {c.section} {c.content}") for c in chunks
        ]

    @classmethod
    def build(cls, chunks: list[RuleChunk], embedder: Embedder) -> "LocalVectorIndex":
        texts = [
            f"{c.source_title} | {c.section}\n{c.content}" for c in chunks
        ]
        vectors = embedder.embed(texts)
        return cls(chunks=chunks, vectors=vectors, embed_model=embedder.model)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "embed_model": self.embed_model,
            "count": len(self.chunks),
            "items": [
                {"chunk": c.to_dict(), "vector": v}
                for c, v in zip(self.chunks, self.vectors)
            ],
        }
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "LocalVectorIndex":
        payload = json.loads(path.read_text(encoding="utf-8"))
        chunks = [RuleChunk.from_dict(it["chunk"]) for it in payload["items"]]
        vectors = [it["vector"] for it in payload["items"]]
        return cls(
            chunks=chunks,
            vectors=vectors,
            embed_model=payload.get("embed_model", DEFAULT_EMBED_MODEL),
        )

    def search(
        self,
        query: str,
        embedder: Embedder,
        top_k: int = 5,
        lexical_weight: float = 0.08,
    ) -> list[SearchHit]:
        if not self.chunks:
            return []
        q_vec = embedder.embed([query])[0]
        q_tokens = _tokenize(query)

        hits: list[SearchHit] = []
        for chunk, vec, c_tokens in zip(self.chunks, self.vectors, self._chunk_tokens):
            dense = _dot(q_vec, vec)
            if q_tokens:
                overlap = len(q_tokens & c_tokens) / len(q_tokens)
            else:
                overlap = 0.0
            bonus = lexical_weight * overlap
            hits.append(
                SearchHit(
                    chunk=chunk,
                    score=dense + bonus,
                    dense_score=dense,
                    lexical_bonus=bonus,
                )
            )
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k]
