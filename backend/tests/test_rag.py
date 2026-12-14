"""Rule Master RAG (PoC-3) 단위 테스트."""
import json
from pathlib import Path

from app.overlord.llm import OllamaResponse
from app.rag import (
    LocalVectorIndex,
    RuleChunk,
    RuleMasterRAG,
    build_all_chunks,
    load_static_chunks,
)

STATIC_DIR = Path(__file__).resolve().parent.parent / "data" / "static"


class FakeEmbedder:
    """키워드 기반 결정론적 모의 임베더 (네트워크 불필요)."""

    model = "fake-embed"
    VOCAB = ["시야선", "이동", "서지", "마울러", "전갈", "기절", "장비", "능력치"]

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            vec = [1.0 if kw in t else 0.0 for kw in self.VOCAB]
            norm = sum(x * x for x in vec) ** 0.5
            out.append([x / norm for x in vec] if norm else vec)
        return out


class FakeChatClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_load_static_chunks_covers_all_categories():
    chunks = load_static_chunks(STATIC_DIR)
    assert len(chunks) >= 50
    docs = {c.source_doc for c in chunks}
    assert "card" in docs
    assert "quest_book" in docs
    assert any("첫 피" in c.source_title for c in chunks)
    assert any("질병" in c.source_title for c in chunks)
    assert any("어두운 매력" in c.source_title for c in chunks)
    assert any("전갈 투구" in c.source_title for c in chunks)


def test_build_all_chunks_with_rulebook_and_faq_json(tmp_path):
    rb = tmp_path / "rules.json"
    rb.write_text(
        json.dumps(
            [{"page_no": 12, "section": "Line of Sight", "content": "시야선 규칙 테스트"}],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    faq = tmp_path / "faq.json"
    faq.write_text(
        json.dumps(
            [{"page_no": 2, "section": "상태이상", "content": "기절 상태는 첫 행동만 소모"}],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    chunks = build_all_chunks(STATIC_DIR, rb, faq)
    rb_chunks = [c for c in chunks if c.source_doc == "rulebook"]
    faq_chunks = [c for c in chunks if c.source_doc == "faq"]
    assert len(rb_chunks) == 1
    assert rb_chunks[0].page_no == 12
    assert "p.12" in rb_chunks[0].citation_label()
    assert len(faq_chunks) == 1
    assert faq_chunks[0].page_no == 2
    assert "FAQ" in faq_chunks[0].citation_label()


def test_vector_index_save_load_and_search(tmp_path):
    chunks = [
        RuleChunk("rb:1", "rulebook", "Rules of Play", 12, "Line of Sight", "시야선 규칙 설명"),
        RuleChunk("rb:2", "rulebook", "Rules of Play", 13, "Spend Surges", "서지 사용 규칙 설명"),
        RuleChunk("q:1", "quest_book", "First Blood", 3, "승리 조건", "마울러 패배 시 영웅 승리"),
    ]
    embedder = FakeEmbedder()
    idx = LocalVectorIndex.build(chunks, embedder)
    save_path = tmp_path / "index.json"
    idx.save(save_path)

    loaded = LocalVectorIndex.load(save_path)
    hits = loaded.search("시야선 어떻게 계산해?", embedder, top_k=2)
    assert hits[0].chunk.chunk_id == "rb:1"
    assert hits[0].dense_score > 0.9


def test_rag_qa_answers_with_verified_citations():
    chunks = [
        RuleChunk("rb:1", "rulebook", "Rules of Play", 12, "Line of Sight", "시야선 규칙 설명"),
        RuleChunk("rb:2", "rulebook", "Rules of Play", 13, "Spend Surges", "서지 사용 규칙 설명"),
    ]
    embedder = FakeEmbedder()
    idx = LocalVectorIndex.build(chunks, embedder)
    chat = FakeChatClient(
        [
            OllamaResponse(
                content=json.dumps(
                    {
                        "abstained": False,
                        "answer": "모서리에서 모서리로 직선을 그어 막히지 않으면 시야선이 있습니다.",
                        "used_chunk_ids": ["rb:1"],
                    },
                    ensure_ascii=False,
                ),
                latency_ms=100,
            )
        ]
    )
    rag = RuleMasterRAG(idx, embedder, chat_client=chat, min_dense_score=0.5)
    ans = rag.ask("시야선 규칙 알려줘")

    assert ans.abstained is False
    assert len(ans.citations) == 1
    assert ans.citations[0].chunk_id == "rb:1"
    assert ans.citations[0].page_no == 12
    assert len(chat.calls) == 1


def test_rag_qa_abstains_without_llm_when_score_low():
    chunks = [
        RuleChunk("rb:1", "rulebook", "Rules of Play", 12, "Line of Sight", "시야선 규칙 설명"),
    ]
    embedder = FakeEmbedder()
    idx = LocalVectorIndex.build(chunks, embedder)
    chat = FakeChatClient([])  # 호출되면 안 됨
    rag = RuleMasterRAG(idx, embedder, chat_client=chat, min_dense_score=0.5)
    ans = rag.ask("모노폴리 호텔 가격은 얼마야?")

    assert ans.abstained is True
    assert ans.citations == []
    assert len(chat.calls) == 0


def test_rag_qa_abstains_when_llm_marks_abstained_or_errors():
    chunks = [
        RuleChunk("rb:1", "rulebook", "Rules of Play", 12, "Line of Sight", "시야선 규칙 설명"),
    ]
    embedder = FakeEmbedder()
    idx = LocalVectorIndex.build(chunks, embedder)

    chat_abstain = FakeChatClient(
        [
            OllamaResponse(
                content=json.dumps(
                    {"abstained": True, "answer": "", "used_chunk_ids": []},
                    ensure_ascii=False,
                ),
                latency_ms=80,
            )
        ]
    )
    rag1 = RuleMasterRAG(idx, embedder, chat_client=chat_abstain, min_dense_score=0.5)
    ans1 = rag1.ask("시야선 관련 없는 질문")
    assert ans1.abstained is True

    chat_err = FakeChatClient([TimeoutError("timeout")])
    rag2 = RuleMasterRAG(idx, embedder, chat_client=chat_err, min_dense_score=0.5)
    ans2 = rag2.ask("시야선")
    assert ans2.abstained is True
    assert "오류" in (ans2.abstain_reason or "")
