"""세션·이벤트·오버로드 로그 저장소 (Tailscale MySQL 8.4 + 인메모리 폴백)."""
from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any, Protocol

from ..engine.state import GameState

try:
    import pymysql
    import pymysql.cursors
except ImportError:  # pragma: no cover
    pymysql = None  # type: ignore[assignment]


class SessionRepository(Protocol):
    backend_name: str

    def create_session(self, quest_id: str, state: GameState, events: list[dict[str, Any]]) -> int: ...
    def append_events(
        self,
        session_id: int,
        state: GameState,
        new_events: list[dict[str, Any]],
        start_seq: int,
    ) -> None: ...
    def log_overlord_decisions(self, session_id: int, decisions: list[dict[str, Any]]) -> None: ...
    def load_events(self, session_id: int) -> list[dict[str, Any]] | None: ...
    def list_sessions(self, limit: int = 20) -> list[dict[str, Any]]: ...


def _session_status(state: GameState) -> str:
    if state.phase == "ended":
        return "heroes_won" if state.winner == "heroes" else "overlord_won"
    return "in_progress"


def _active_side(state: GameState) -> str:
    return "overlord" if state.phase == "overlord_turn" else "heroes"


class InMemorySessionRepository:
    """테스트 및 DB 미연결 환경용 인메모리 저장소."""

    backend_name = "memory"

    def __init__(self) -> None:
        self._next_id = 1
        self._sessions: dict[int, dict[str, Any]] = {}
        self._events: dict[int, list[dict[str, Any]]] = {}
        self._overlord_logs: dict[int, list[dict[str, Any]]] = {}

    def create_session(self, quest_id: str, state: GameState, events: list[dict[str, Any]]) -> int:
        sid = self._next_id
        self._next_id += 1
        now = datetime.now().isoformat(timespec="seconds")
        self._sessions[sid] = {
            "id": sid,
            "quest_id": quest_id,
            "status": _session_status(state),
            "current_round": state.round,
            "active_side": _active_side(state),
            "created_at": now,
            "updated_at": now,
        }
        self._events[sid] = list(events)
        self._overlord_logs[sid] = []
        return sid

    def append_events(
        self,
        session_id: int,
        state: GameState,
        new_events: list[dict[str, Any]],
        start_seq: int,
    ) -> None:
        if session_id not in self._sessions:
            raise KeyError(f"세션을 찾을 수 없습니다: {session_id}")
        self._events[session_id].extend(new_events)
        self._sessions[session_id].update(
            {
                "status": _session_status(state),
                "current_round": state.round,
                "active_side": _active_side(state),
                "updated_at": datetime.now().isoformat(timespec="seconds"),
            }
        )

    def log_overlord_decisions(self, session_id: int, decisions: list[dict[str, Any]]) -> None:
        self._overlord_logs.setdefault(session_id, []).extend(decisions)

    def load_events(self, session_id: int) -> list[dict[str, Any]] | None:
        ev = self._events.get(session_id)
        return list(ev) if ev is not None else None

    def list_sessions(self, limit: int = 20) -> list[dict[str, Any]]:
        rows = sorted(self._sessions.values(), key=lambda r: r["id"], reverse=True)
        return rows[:limit]


class MySQLSessionRepository:
    """Tailscale 별도 PC Docker MySQL 8.4 저장소 (docker/mysql/init/schema.sql)."""

    backend_name = "mysql"

    def __init__(
        self,
        host: str,
        port: int,
        database: str,
        user: str,
        password: str,
        connect_timeout: int = 5,
    ) -> None:
        if pymysql is None:
            raise RuntimeError("PyMySQL이 설치되어 있지 않습니다.")
        self._conn_kwargs = {
            "host": host,
            "port": port,
            "database": database,
            "user": user,
            "password": password,
            "charset": "utf8mb4",
            "connect_timeout": connect_timeout,
            "cursorclass": pymysql.cursors.DictCursor,
            "autocommit": False,
        }

    def _connect(self):
        return pymysql.connect(**self._conn_kwargs)

    def ping(self) -> bool:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                return True

    def _sync_figures(self, cur, session_id: int, state: GameState) -> None:
        cur.execute("DELETE FROM session_heroes WHERE session_id = %s", (session_id,))
        for h in state.heroes.values():
            pos = h.position or (None, None)
            cur.execute(
                """
                INSERT INTO session_heroes
                  (session_id, hero_key, class_key, player_name, health, fatigue,
                   conditions, pos_x, pos_y, items, knocked_out)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    session_id,
                    h.id,
                    h.class_id,
                    h.name,
                    max(0, h.max_health - h.damage),
                    h.fatigue,
                    json.dumps(list(h.conditions), ensure_ascii=False),
                    pos[0],
                    pos[1],
                    json.dumps(list(h.equipment), ensure_ascii=False),
                    bool(h.knocked_out),
                ),
            )

        cur.execute("DELETE FROM session_monsters WHERE session_id = %s", (session_id,))
        for m in state.monsters.values():
            pos = m.position
            cur.execute(
                """
                INSERT INTO session_monsters
                  (session_id, monster_key, group_no, rank_type, health,
                   conditions, pos_x, pos_y, defeated)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    session_id,
                    m.id,
                    1,
                    m.rank if m.rank in ("minion", "master") else "minion",
                    max(0, m.max_health - m.damage),
                    json.dumps(list(m.conditions), ensure_ascii=False),
                    pos[0],
                    pos[1],
                    False,
                ),
            )

    def _insert_events(
        self,
        cur,
        session_id: int,
        round_no: int,
        events: list[dict[str, Any]],
        start_seq: int,
    ) -> None:
        for offset, ev in enumerate(events):
            seq = start_seq + offset
            ev_type = str(ev.get("type", "event"))[:32]
            data = ev.get("data") or {}
            actor_key = data.get("actor") or data.get("hero") or data.get("monster")
            if data.get("hero") or (isinstance(actor_key, str) and not actor_key.startswith(("goblin", "ettin", "cave", "splig"))):
                actor_type = "hero" if actor_key else "system"
            elif data.get("monster"):
                actor_type = "monster"
            else:
                actor_type = "system"
            cur.execute(
                """
                INSERT INTO game_events
                  (session_id, seq, round_no, turn_no, actor_type, actor_key, event_type, payload)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    session_id,
                    seq,
                    round_no,
                    seq,
                    actor_type,
                    str(actor_key)[:64] if actor_key else None,
                    ev_type,
                    json.dumps(ev, ensure_ascii=False),
                ),
            )

    def create_session(self, quest_id: str, state: GameState, events: list[dict[str, Any]]) -> int:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO game_sessions
                      (quest_id, act, status, current_round, current_turn, active_side, started_at)
                    VALUES (%s, 1, %s, %s, 1, %s, NOW())
                    """,
                    (quest_id, _session_status(state), state.round, _active_side(state)),
                )
                session_id = int(cur.lastrowid)
                self._sync_figures(cur, session_id, state)
                self._insert_events(cur, session_id, state.round, events, start_seq=1)
            conn.commit()
            return session_id

    def append_events(
        self,
        session_id: int,
        state: GameState,
        new_events: list[dict[str, Any]],
        start_seq: int,
    ) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE game_sessions
                    SET status = %s, current_round = %s, active_side = %s,
                        ended_at = CASE WHEN %s IN ('heroes_won','overlord_won') THEN NOW() ELSE ended_at END
                    WHERE id = %s
                    """,
                    (
                        _session_status(state),
                        state.round,
                        _active_side(state),
                        _session_status(state),
                        session_id,
                    ),
                )
                self._sync_figures(cur, session_id, state)
                self._insert_events(cur, session_id, state.round, new_events, start_seq=start_seq)
            conn.commit()

    def log_overlord_decisions(self, session_id: int, decisions: list[dict[str, Any]]) -> None:
        if not decisions:
            return
        with self._connect() as conn:
            with conn.cursor() as cur:
                for d in decisions:
                    cur.execute(
                        """
                        INSERT INTO overlord_logs
                          (session_id, model_name, adapter, prompt_summary, raw_output,
                           parsed_json, json_valid, rule_ok, latency_ms, prompt_tokens, completion_tokens)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            session_id,
                            (d.get("model_name") or d.get("source") or "heuristic")[:128],
                            "lora" if d.get("adapter") == "lora" else "base",
                            (d.get("prompt_summary") or d.get("reason") or "")[:500],
                            d.get("raw_output"),
                            json.dumps(d.get("parsed_json"), ensure_ascii=False)
                            if d.get("parsed_json") is not None
                            else None,
                            bool(d.get("json_valid")) if d.get("json_valid") is not None else True,
                            bool(d.get("engine_ok")) if d.get("engine_ok") is not None else None,
                            int(d.get("latency_ms") or 0),
                            d.get("prompt_tokens"),
                            d.get("completion_tokens"),
                        ),
                    )
            conn.commit()

    def load_events(self, session_id: int) -> list[dict[str, Any]] | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM game_sessions WHERE id = %s", (session_id,))
                if not cur.fetchone():
                    return None
                cur.execute(
                    "SELECT payload FROM game_events WHERE session_id = %s ORDER BY seq ASC",
                    (session_id,),
                )
                rows = cur.fetchall()
                out = []
                for row in rows:
                    p = row["payload"]
                    out.append(json.loads(p) if isinstance(p, str) else p)
                return out

    def list_sessions(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, quest_id, status, current_round, active_side,
                           created_at, updated_at
                    FROM game_sessions
                    ORDER BY id DESC
                    LIMIT %s
                    """,
                    (limit,),
                )
                rows = cur.fetchall()
                for r in rows:
                    for k in ("created_at", "updated_at"):
                        if hasattr(r[k], "isoformat"):
                            r[k] = r[k].isoformat(timespec="seconds")
                return list(rows)


def create_repository_from_env() -> SessionRepository:
    """환경변수에 MySQL 접속 정보가 있고 연결되면 MySQL을, 아니면 인메모리 저장소를 반환한다."""
    host = os.environ.get("MYSQL_HOST", "").strip()
    user = os.environ.get("MYSQL_USER", "").strip()
    password = os.environ.get("MYSQL_PASSWORD", "")
    database = os.environ.get("MYSQL_DATABASE", "boardgame_assist").strip()
    port = int(os.environ.get("MYSQL_PORT", "3306"))

    if host and user and host != "your-tailscale-host-or-100.x.x.x":
        try:
            repo = MySQLSessionRepository(
                host=host,
                port=port,
                database=database,
                user=user,
                password=password,
            )
            repo.ping()
            return repo
        except Exception:
            pass
    return InMemorySessionRepository()
