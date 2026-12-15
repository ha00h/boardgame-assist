"""보드게임 어시스트 FastAPI 앱 진입점 (STEP 5 MVP)."""
from __future__ import annotations

from pathlib import Path
from typing import Any
import urllib.error

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .api.service import GameService, detect_lan_ip
from .engine import RuleError
from .playlog import build_play_log, finalize_play_log, finalize_play_log_v2, upload_play_log_to_notion
from .tts import DEFAULT_VOICE, OVERLORD_PITCH, OVERLORD_RATE, synthesize_korean_mp3
from .ws.manager import ConnectionManager

# 프로젝트 루트 .env 로드 (커밋 제외)
load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")


class HeroSetupItem(BaseModel):
    hero_id: str
    class_id: str
    position: list[int] | None = None


class CreateSessionRequest(BaseModel):
    quest_id: str = "first_blood"
    heroes: list[HeroSetupItem] = Field(..., min_length=2, max_length=4)
    seed: int = 42


class ActionRequest(BaseModel):
    action: dict[str, Any]


class OverlordTurnRequest(BaseModel):
    seed: int | None = None
    mode: str | None = None  # "ollama" | "heuristic"


class RuleChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)


class TtsRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=400)
    voice: str = DEFAULT_VOICE
    pitch: str = OVERLORD_PITCH
    rate: str = OVERLORD_RATE


def create_app(service: GameService | None = None) -> FastAPI:
    app = FastAPI(
        title="보드게임 어시스트 — Descent 2nd: First Blood",
        version="0.1.0",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    svc = service or GameService()
    ws_manager = ConnectionManager()
    app.state.service = svc
    app.state.ws_manager = ws_manager

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "db_backend": svc.repo.backend_name,
            "lan_ip": detect_lan_ip(),
        }

    @app.get("/api/static")
    def get_static() -> dict[str, Any]:
        return svc.static_catalog()

    @app.get("/api/sessions")
    def list_sessions(limit: int = 20) -> dict[str, Any]:
        return {"sessions": svc.list_sessions(limit=limit)}

    @app.post("/api/sessions")
    def create_session(req: CreateSessionRequest) -> dict[str, Any]:
        try:
            return svc.create_session(
                heroes_input=[h.model_dump() for h in req.heroes],
                quest_id=req.quest_id,
                seed=req.seed,
            )
        except RuleError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err

    @app.get("/api/sessions/{session_id}")
    def get_session(session_id: int) -> dict[str, Any]:
        try:
            return svc.get_session(session_id)
        except KeyError as err:
            raise HTTPException(status_code=404, detail=str(err)) from err

    @app.get("/api/sessions/{session_id}/play-log")
    def get_play_log(session_id: int) -> dict[str, Any]:
        try:
            session = svc.get_session(session_id)
        except KeyError as err:
            raise HTTPException(status_code=404, detail=str(err)) from err
        return build_play_log(session["state"])

    @app.post("/api/sessions/{session_id}/play-log/finalize")
    def finalize_session_play_log(session_id: int) -> dict[str, Any]:
        try:
            session = svc.get_session(session_id)
        except KeyError as err:
            raise HTTPException(status_code=404, detail=str(err)) from err
        # LLM 윤문은 선택 기능이다. 연결이 없으면 템플릿 완성본을 반환한다.
        result = finalize_play_log_v2(session["state"])
        from datetime import date
        title = f"플레이 일지 — First Blood ({date.today().isoformat()})"
        result["notion"] = upload_play_log_to_notion(title, result["markdown"])
        return result

    @app.post("/api/sessions/{session_id}/actions")
    async def post_action(session_id: int, req: ActionRequest) -> dict[str, Any]:
        try:
            result = svc.apply_action(session_id, req.action)
        except KeyError as err:
            raise HTTPException(status_code=404, detail=str(err)) from err
        except RuleError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err

        await ws_manager.broadcast(
            session_id,
            {"type": "state_updated", **result},
        )
        return result

    @app.post("/api/sessions/{session_id}/overlord-turn")
    async def post_overlord_turn(
        session_id: int,
        req: OverlordTurnRequest | None = None,
    ) -> dict[str, Any]:
        body = req or OverlordTurnRequest()
        try:
            result = svc.run_overlord_turn(session_id, seed=body.seed, mode=body.mode)
        except KeyError as err:
            raise HTTPException(status_code=404, detail=str(err)) from err
        except RuleError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err

        await ws_manager.broadcast(
            session_id,
            {"type": "overlord_turn_resolved", **result},
        )
        return result

    @app.post("/api/chat/rules")
    def post_rule_chat(req: RuleChatRequest) -> dict[str, Any]:
        try:
            return svc.ask_rule_master(req.question)
        except (RuntimeError, urllib.error.URLError, TimeoutError, OSError) as err:
            raise HTTPException(
                status_code=503,
                detail=f"Rule Master AI 서버(Ollama)에 연결할 수 없습니다: {err}",
            ) from err

    @app.post("/api/tts")
    async def post_tts(req: TtsRequest) -> Response:
        try:
            mp3 = await synthesize_korean_mp3(
                req.text,
                voice=req.voice,
                pitch=req.pitch,
                rate=req.rate,
            )
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err
        except Exception as err:
            raise HTTPException(
                status_code=503,
                detail=f"음성 합성(edge-tts)에 실패했습니다: {err}",
            ) from err
        return Response(
            content=mp3,
            media_type="audio/mpeg",
            headers={"Cache-Control": "public, max-age=3600"},
        )

    @app.websocket("/ws/{session_id}")
    async def ws_session(websocket: WebSocket, session_id: int) -> None:
        await ws_manager.connect(session_id, websocket)
        try:
            # 접속 직후 현재 상태 즉시 동기화
            try:
                snapshot = svc.get_session(session_id)
                await websocket.send_json({"type": "sync", **snapshot})
            except KeyError:
                await websocket.send_json({"type": "error", "detail": f"세션 {session_id} 없음"})
            while True:
                # 클라이언트 ping/keepalive 수신
                await websocket.receive_text()
        except WebSocketDisconnect:
            ws_manager.disconnect(session_id, websocket)

    return app


app = create_app()
