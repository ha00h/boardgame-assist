"""FastAPI REST + WebSocket 백엔드 통합 테스트 (STEP 5 F1/F2/F4/F5)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.service import GameService
from app.db.repository import InMemorySessionRepository
from app.main import create_app
from app.overlord import HeuristicSelector
from app.rag import Citation, RagAnswer

HEROES_3 = [
    {"hero_id": "grisban_the_thirsty", "class_id": "berserker"},
    {"hero_id": "jain_fairwood", "class_id": "wildlander"},
    {"hero_id": "avric_albright", "class_id": "disciple"},
]


class StubRAG:
    def ask(self, question: str) -> RagAnswer:
        if "모노폴리" in question:
            return RagAnswer(
                question=question,
                answer="근거가 없어 답변을 보류합니다.",
                abstained=True,
                abstain_reason="검색 유사도 부족",
            )
        return RagAnswer(
            question=question,
            answer="시야선은 모서리에서 모서리로 직선을 그어 확인합니다.",
            abstained=False,
            citations=[
                Citation(
                    chunk_id="rulebook:015",
                    source_doc="rulebook",
                    source_title="Descent 2e Rules of Play",
                    page_no=12,
                    section="Line of Sight",
                    label="Descent 2e Rules of Play p.12 (Line of Sight)",
                    score=0.72,
                )
            ],
            top_score=0.72,
            top_dense_score=0.70,
            latency_ms=42,
        )


def make_client() -> tuple[TestClient, GameService]:
    repo = InMemorySessionRepository()
    svc = GameService(repo=repo, rag=StubRAG(), overlord_selector=HeuristicSelector())
    app = create_app(service=svc)
    return TestClient(app), svc


def test_health_and_static_catalog():
    client, _ = make_client()
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"
    assert h.json()["db_backend"] == "memory"

    s = client.get("/api/static")
    assert s.status_code == 200
    data = s.json()
    assert len(data["heroes"]) == 8
    assert len(data["classes"]) == 8
    assert len(data["map"]["cells"]) == 87


def test_session_create_list_reload_from_events_and_illegal_action():
    client, svc = make_client()
    res = client.post("/api/sessions", json={"heroes": HEROES_3, "seed": 7})
    assert res.status_code == 200
    body = res.json()
    sid = body["session_id"]
    assert body["state"]["phase"] == "hero_turn"
    assert body["state"]["round"] == 1

    # 목록 조회
    lst = client.get("/api/sessions").json()["sessions"]
    assert len(lst) == 1 and lst[0]["id"] == sid

    # 잘못된 행동 -> HTTP 400 + 한국어 오류 메시지
    bad = client.post(
        f"/api/sessions/{sid}/actions",
        json={"action": {"type": "end_turn", "hero": "grisban_the_thirsty"}},
    )
    assert bad.status_code == 400
    assert bad.json()["detail"]

    # 메모리 캐시를 비워도 저장소 이벤트 replay로 동일 상태 복원 확인
    before = svc.get_session(sid)["state"]
    svc._sessions.clear()
    after = client.get(f"/api/sessions/{sid}").json()["state"]
    assert after == before


def test_full_round_hero_turns_and_overlord_turn():
    client, _ = make_client()
    sid = client.post("/api/sessions", json={"heroes": HEROES_3}).json()["session_id"]

    for h in HEROES_3:
        hid = h["hero_id"]
        r1 = client.post(f"/api/sessions/{sid}/actions", json={"action": {"type": "start_turn", "hero": hid}})
        assert r1.status_code == 200
        r2 = client.post(f"/api/sessions/{sid}/actions", json={"action": {"type": "end_turn", "hero": hid}})
        assert r2.status_code == 200

    st = client.get(f"/api/sessions/{sid}").json()["state"]
    assert st["phase"] == "overlord_turn"

    ov = client.post(f"/api/sessions/{sid}/overlord-turn", json={"seed": 42, "mode": "heuristic"})
    assert ov.status_code == 200
    ov_body = ov.json()
    assert ov_body["state"]["phase"] == "hero_turn"
    assert ov_body["state"]["round"] == 2
    assert len(ov_body["decisions"]) == 5


def test_rule_master_chat_answer_and_abstain():
    client, _ = make_client()
    ok = client.post("/api/chat/rules", json={"question": "시야선 규칙 알려줘"})
    assert ok.status_code == 200
    assert ok.json()["abstained"] is False
    assert ok.json()["citations"][0]["page_no"] == 12

    ab = client.post("/api/chat/rules", json={"question": "모노폴리 호텔 가격"})
    assert ab.status_code == 200
    assert ab.json()["abstained"] is True


def test_websocket_sync_and_broadcast():
    client, _ = make_client()
    sid = client.post("/api/sessions", json={"heroes": HEROES_3}).json()["session_id"]

    with client.websocket_connect(f"/ws/{sid}") as ws:
        sync_msg = ws.receive_json()
        assert sync_msg["type"] == "sync"
        assert sync_msg["session_id"] == sid

        r = client.post(
            f"/api/sessions/{sid}/actions",
            json={"action": {"type": "start_turn", "hero": "grisban_the_thirsty"}},
        )
        assert r.status_code == 200
        pushed = ws.receive_json()
        assert pushed["type"] == "state_updated"
        assert pushed["state"]["active"] == "grisban_the_thirsty"
