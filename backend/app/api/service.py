"""FastAPI 백엔드 핵심 서비스: 엔진 세션 관리, AI 오버로드 실행, Rule Master RAG."""
from __future__ import annotations

import os
import random
import socket
from pathlib import Path
from typing import Any

from ..db.repository import SessionRepository, create_repository_from_env
from ..decks import overlord_deck, search_deck, shop_deck
from ..engine import Engine, GameState, QuestMap, RuleError, load_static, replay
from ..overlord import (
    HeuristicSelector,
    OllamaOverlordSelector,
    make_overlord_selector,
    run_overlord_turn,
)
from ..rag import LocalVectorIndex, OllamaEmbedder, RuleMasterRAG

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
DEFAULT_INDEX_PATH = ROOT_DIR / "rag_data" / "index" / "rule_master_index.json"


def detect_lan_ip() -> str:
    """로컬망 QR 접속용 호스트 IP 감지."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except Exception:
        return "127.0.0.1"


class GameService:
    """엔진 + DB 저장소 + Overlord LLM + Rule Master RAG 통합 서비스."""

    def __init__(
        self,
        repo: SessionRepository | None = None,
        rag: RuleMasterRAG | None = None,
        overlord_selector=None,
    ) -> None:
        self.static = load_static()
        self.quest_data = self.static.quests["first_blood"]
        self.qmap = QuestMap.from_quest(self.quest_data)
        self.engine = Engine(self.static, self.qmap)
        self.repo: SessionRepository = repo or create_repository_from_env()
        self._sessions: dict[int, tuple[GameState, list[dict[str, Any]]]] = {}
        self._rag = rag
        self._overlord_selector = overlord_selector

    # ------------------------------------------------------------ 정적 카탈로그
    def static_catalog(self) -> dict[str, Any]:
        """프론트엔드 세팅·보드 렌더링용 정적 데이터."""
        fb = self.quest_data
        width = max(x for x, _ in self.qmap.cells) + 1
        height = max(y for _, y in self.qmap.cells) + 1
        return {
            "quest": fb["quest"],
            "victory": fb["victory"],
            "heroes": list(self.static.heroes.values()),
            "classes": list(self.static.classes.values()),
            "dice": self.static.dice,
            "conditions": self.static.conditions,
            "map": {
                "width": width,
                "height": height,
                "cells": [
                    {
                        "x": x,
                        "y": y,
                        "water": (x, y) in self.qmap.water,
                        "exit": (x, y) in self.qmap.exit_cells,
                        "entrance": (x, y) in self.qmap.region("entrance"),
                        "wild_garden": (x, y) in self.qmap.region("wild_garden"),
                        "fire_pit": (x, y) in self.qmap.region("fire_pit"),
                    }
                    for (x, y) in sorted(self.qmap.cells)
                ],
            },
        }

    # ------------------------------------------------------------ 세션 생성/조회
    def create_session(
        self,
        heroes_input: list[dict[str, Any]],
        quest_id: str = "first_blood",
        seed: int = 42,
    ) -> dict[str, Any]:
        if quest_id != "first_blood":
            raise RuleError(f"현재 MVP는 first_blood 퀘스트만 지원합니다: {quest_id}")
        if not (2 <= len(heroes_input) <= 4):
            raise RuleError("영웅은 2~4명 선택해야 합니다.")

        entrance = sorted(self.qmap.region("entrance"))
        heroes = []
        for idx, h in enumerate(heroes_input):
            pos = tuple(h["position"]) if h.get("position") else entrance[idx]
            heroes.append(
                {
                    "hero_id": h["hero_id"],
                    "class_id": h["class_id"],
                    "position": pos,
                }
            )

        n = len(heroes)
        mn_g, ms_g = self.static.group_limit("goblin_archer", n)
        # 튜토리얼 난이도: 고블린을 입구·출구에서 먼 구석부터 배치해 오버로드가 불리하게 시작
        exit_cells = sorted(self.qmap.region("exit"))
        def _far(cell):
            pts = entrance + exit_cells
            return -min(abs(cell[0]-x)+abs(cell[1]-y) for x, y in pts) if pts else 0
        wg = sorted(self.qmap.region("wild_garden"), key=_far)
        monsters = [
            {"group": "goblin_archer", "rank": "minion", "position": wg[i]}
            for i in range(mn_g)
        ] + [
            {"group": "goblin_archer", "rank": "master", "position": wg[mn_g + i]}
            for i in range(ms_g)
        ]

        mn_e, ms_e = self.static.group_limit("ettin", n)
        ettin_slots = [(5, 0), (7, 0)]
        for i in range(mn_e):
            monsters.append({"group": "ettin", "rank": "minion", "position": ettin_slots[i]})
        for i in range(ms_e):
            monsters.append({"group": "ettin", "rank": "master", "position": ettin_slots[mn_e + i]})

        markers = [
            m
            for m in self.quest_data["map"]["search_markers"]["markers"]
            if m["min_heroes"] <= n
        ]
        state, events = self.engine.new_game(
            heroes,
            monsters,
            mauler="ettin_1",
            search_tokens=[{"pos": tuple(m["pos"])} for m in markers],
            overlord_deck=overlord_deck(self.static, seed=seed),
            search_deck=search_deck(self.static, seed=seed + 1),
            shop_deck=shop_deck(self.static, seed=seed + 2),
        )
        session_id = self.repo.create_session(quest_id, state, events)
        self._sessions[session_id] = (state, list(events))
        return self._format_session(session_id, state, events)

    def _load(self, session_id: int) -> tuple[GameState, list[dict[str, Any]]]:
        cached = self._sessions.get(session_id)
        if cached is not None:
            return cached
        events = self.repo.load_events(session_id)
        if events is None:
            raise KeyError(f"세션을 찾을 수 없습니다: {session_id}")
        state = replay(events)
        self._sessions[session_id] = (state, events)
        return state, events

    def get_session(self, session_id: int) -> dict[str, Any]:
        state, events = self._load(session_id)
        return self._format_session(session_id, state, events)

    def list_sessions(self, limit: int = 20) -> list[dict[str, Any]]:
        return self.repo.list_sessions(limit=limit)

    def _format_session(
        self,
        session_id: int,
        state: GameState,
        events: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return {
            "session_id": session_id,
            "state": state.to_dict(),
            "event_count": len(events),
            "recent_events": events[-30:],
        }

    # ------------------------------------------------------------ 행동 적용
    def apply_action(self, session_id: int, action: dict[str, Any]) -> dict[str, Any]:
        state, events = self._load(session_id)
        if action.get("type") == "defense_roll" and getattr(state, "defense_pending", None):
            pending = state.defense_pending
            attack = {"type": "attack", "actor": pending["attacker"], "target": pending["target"],
                      "dice": pending["attack_dice"], "defense": action.get("dice") or []}
            state.defense_pending = None
            next_state, new_events = self.engine.apply(state, attack)
            # 활성화 종료 후 남은 몬스터까지 오버로드 턴 재개
            if next_state.phase == "overlord_turn" and next_state.active:
                next_state, ev = self.engine.apply(next_state, {"type": "end_activation", "monster": next_state.active})
                new_events = new_events + ev
            start_seq = len(events) + 1
            events.extend(new_events)
            self._sessions[session_id] = (next_state, events)
            self.repo.append_events(session_id, next_state, new_events, start_seq=start_seq)
            if next_state.phase == "overlord_turn":
                return self.run_overlord_turn(session_id)
            return {**self._format_session(session_id, next_state, events), "new_events": new_events}
        next_state, new_events = self.engine.apply(state, action)
        start_seq = len(events) + 1
        events.extend(new_events)
        self._sessions[session_id] = (next_state, events)
        self.repo.append_events(session_id, next_state, new_events, start_seq=start_seq)
        return {
            **self._format_session(session_id, next_state, events),
            "new_events": new_events,
        }

    # ------------------------------------------------------------ AI 오버로드 턴
    def _get_overlord_selector(self, mode: str | None = None):
        if (
            self._overlord_selector is not None
            and mode is None
            and not os.environ.get("OVERLORD_MODE")
            and not os.environ.get("OVERLORD_LLM_BACKEND")
        ):
            return self._overlord_selector
        chosen_mode = (
            mode
            or os.environ.get("OVERLORD_MODE")
            or os.environ.get("OVERLORD_LLM_BACKEND", "ollama")
        ).lower()
        if chosen_mode == "heuristic":
            return HeuristicSelector(
                personality_name=os.environ.get("OVERLORD_PERSONALITY"),
                temperature=float(os.environ["OVERLORD_TEMPERATURE"])
                if os.environ.get("OVERLORD_TEMPERATURE") else None,
                seed=int(os.environ["OVERLORD_SEED"])
                if os.environ.get("OVERLORD_SEED") else None,
            )
        if chosen_mode == "kapitsa":
            return make_overlord_selector(backend="kapitsa")
        # 기본: Ollama qwen3.5:4b + candidate_id enum 제약 (JSON 100%, Fallback 보장)
        model = os.environ.get("OLLAMA_MODEL", os.environ.get("LLM_MODEL", "qwen3.5:4b"))
        if model == "Qwen3.5-4B":
            model = "qwen3.5:4b"
        base_url = os.environ.get("OLLAMA_BASE_URL", os.environ.get("LLM_BASE_URL", "http://localhost:11434"))
        return OllamaOverlordSelector(
            model=model,
            base_url=base_url,
            max_retries=1,
            timeout_s=45.0,
            think=False,
            constrain_candidate_enum=True,
        )

    def run_overlord_turn(
        self,
        session_id: int,
        seed: int | None = None,
        mode: str | None = None,
    ) -> dict[str, Any]:
        state, events = self._load(session_id)
        rng = random.Random(seed) if seed is not None else random.Random()

        def roll(colors: list[str]) -> list[dict[str, Any]]:
            return [{"die": c, "face": rng.randint(1, 6)} for c in colors]

        selector = self._get_overlord_selector(mode=mode)
        result = run_overlord_turn(
            self.engine,
            state,
            selector=selector,
            dice_roller=roll,
            end_turn=True,
        )
        start_seq = len(events) + 1
        events.extend(result.events)
        self._sessions[session_id] = (result.state, events)
        self.repo.append_events(session_id, result.state, result.events, start_seq=start_seq)
        decision_dicts = [d.to_dict() for d in result.decisions]
        self.repo.log_overlord_decisions(session_id, decision_dicts)

        return {
            **self._format_session(session_id, result.state, events),
            "new_events": result.events,
            "decisions": decision_dicts,
        }

    # ------------------------------------------------------------ Rule Master RAG
    def _get_rag(self) -> RuleMasterRAG:
        if self._rag is not None:
            return self._rag
        index_path = Path(os.environ.get("RAG_INDEX_PATH", str(DEFAULT_INDEX_PATH)))
        if not index_path.exists():
            raise RuntimeError(
                f"RAG 인덱스 파일이 없습니다({index_path}). 먼저 python3 poc/poc3_rag_eval.py 를 실행하세요."
            )
        base_url = os.environ.get("OLLAMA_BASE_URL", os.environ.get("LLM_BASE_URL", "http://localhost:11434"))
        embed_model = os.environ.get("OLLAMA_EMBED_MODEL", "bge-m3")
        llm_model = os.environ.get("OLLAMA_MODEL", "qwen3.5:4b")
        index = LocalVectorIndex.load(index_path)
        embedder = OllamaEmbedder(model=embed_model, base_url=base_url)
        self._rag = RuleMasterRAG(
            index=index,
            embedder=embedder,
            llm_model=llm_model,
            base_url=base_url,
            top_k=5,
            min_dense_score=0.45,
            think=False,
        )
        return self._rag

    def ask_rule_master(self, question: str) -> dict[str, Any]:
        rag = self._get_rag()
        ans = rag.ask(question)
        return ans.to_dict()
