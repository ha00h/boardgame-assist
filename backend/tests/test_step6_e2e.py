"""STEP 6 E2E: API로 한 판 완주와 셋팅 시간 측정."""
from __future__ import annotations

import time

from fastapi.testclient import TestClient

from app.api.service import GameService
from app.db.repository import InMemorySessionRepository
from app.main import create_app
from app.overlord import HeuristicSelector

HEROES_3 = [
    {"hero_id": "grisban_the_thirsty", "class_id": "berserker"},
    {"hero_id": "jain_fairwood", "class_id": "wildlander"},
    {"hero_id": "avric_albright", "class_id": "disciple"},
]


def make_client() -> TestClient:
    svc = GameService(
        repo=InMemorySessionRepository(),
        overlord_selector=HeuristicSelector(),
    )
    return TestClient(create_app(service=svc))


def test_setup_time_and_session_create():
    """셋팅(세션 생성) 시간이 실용 범위인지 측정한다."""
    client = make_client()
    t0 = time.perf_counter()
    res = client.post("/api/sessions", json={"heroes": HEROES_3, "seed": 42})
    elapsed = time.perf_counter() - t0
    assert res.status_code == 200
    assert elapsed < 5.0, f"셋팅 {elapsed:.2f}초"


def test_full_game_via_api_until_winner():
    """영웅 턴과 오버로드 턴을 번갈아 진행해 승패까지 완주한다.

    영웅은 이동 없이 턴만 넘기므로 오버로드 탈출 승리를 기대한다.
    """
    client = make_client()
    sid = client.post("/api/sessions", json={"heroes": HEROES_3, "seed": 42}).json()["session_id"]

    winner = None
    rounds = 0
    for _ in range(30):
        state = client.get(f"/api/sessions/{sid}").json()["state"]
        if state.get("winner"):
            winner = state["winner"]
            break
        rounds = state["round"]
        if state["phase"] == "hero_turn":
            for h in HEROES_3:
                hid = h["hero_id"]
                st = client.get(f"/api/sessions/{sid}").json()["state"]
                if st.get("winner") or st["phase"] != "hero_turn":
                    break
                hero_state = st["heroes"].get(hid, {})
                if hero_state.get("activated"):
                    continue
                r1 = client.post(
                    f"/api/sessions/{sid}/actions",
                    json={"action": {"type": "start_turn", "hero": hid}},
                )
                if r1.status_code != 200:
                    continue
                r2 = client.post(
                    f"/api/sessions/{sid}/actions",
                    json={"action": {"type": "end_turn", "hero": hid}},
                )
                assert r2.status_code == 200
        elif state["phase"] == "overlord_turn":
            ov = client.post(
                f"/api/sessions/{sid}/overlord-turn",
                json={"seed": 42, "mode": "heuristic"},
            )
            assert ov.status_code == 200
            winner = ov.json()["state"].get("winner")
            if winner:
                break
        else:
            break

    final = client.get(f"/api/sessions/{sid}").json()["state"]
    assert final.get("winner") in ("heroes", "overlord"), (
        f"30라운드 안에 승패가 나지 않음: phase={final['phase']} round={final['round']}"
    )
