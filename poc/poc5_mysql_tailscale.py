#!/usr/bin/env python3
"""PoC-5: Tailscale 너머 Docker MySQL(boardgame_assist) 접속·지연 시간 측정.

- .env(프로젝트 루트, gitignore됨)에서 접속 정보를 읽는다. 비밀번호는 출력·저장하지 않는다.
- 테스트 행은 모두 poc5_test_ 접두사를 달아 넣고, 끝에서 반드시 삭제한다.
사용: .venv/bin/python poc/poc5_mysql_tailscale.py
"""
import importlib.metadata
import json
import os
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

import pymysql

ROOT = Path(__file__).resolve().parent.parent
EXPECTED_TABLES = {
    "game_sessions", "session_heroes", "session_monsters", "game_events",
    "rule_chunks", "overlord_logs", "notion_sync",
}


def load_env(path):
    env = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()
    return env


def stats(samples_ms):
    s = sorted(samples_ms)
    p95_idx = max(0, min(len(s) - 1, int(round(0.95 * len(s))) - 1))
    return {
        "n": len(s),
        "min_ms": round(s[0], 3),
        "median_ms": round(statistics.median(s), 3),
        "p95_ms": round(s[p95_idx], 3),
        "max_ms": round(s[-1], 3),
        "mean_ms": round(statistics.fmean(s), 3),
    }


def timed(fn):
    t0 = time.perf_counter()
    r = fn()
    return (time.perf_counter() - t0) * 1000.0, r


def main():
    env = load_env(ROOT / ".env")
    cfg = dict(
        host=env["MYSQL_HOST"], port=int(env.get("MYSQL_PORT", "3306")),
        user=env["MYSQL_USER"], password=env["MYSQL_PASSWORD"],
        database=env.get("MYSQL_DATABASE", "boardgame_assist"),
        charset="utf8mb4", autocommit=True, connect_timeout=10,
    )
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    tag = "poc5_test_" + stamp
    result = {
        "poc": "PoC-5", "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "host_var": "MYSQL_HOST", "port": cfg["port"], "database": cfg["database"],
        "user": cfg["user"], "client": "PyMySQL " + importlib.metadata.version("PyMySQL"),
        "python": sys.version.split()[0], "checks": {}, "latency": {},
    }
    ok_all = True

    # 접속 시간 (TCP + 인증)
    conn_times = []
    for _ in range(5):
        ms, c = timed(lambda: pymysql.connect(**cfg))
        conn_times.append(ms)
        c.close()
    result["latency"]["connect_5x"] = stats(conn_times)

    conn = pymysql.connect(**cfg)
    cur = conn.cursor()
    cur.execute("SELECT VERSION(), @@character_set_server, @@collation_server, @@character_set_database")
    ver, cs, coll, csdb = cur.fetchone()
    result["server"] = {"version": ver, "character_set_server": cs, "collation_server": coll, "character_set_database": csdb}

    cur.execute("SHOW TABLES")
    tables = sorted(r[0] for r in cur.fetchall())
    result["tables"] = tables
    result["checks"]["tables_7_exist"] = EXPECTED_TABLES.issubset(set(tables))
    result["checks"]["missing_tables"] = sorted(EXPECTED_TABLES - set(tables))
    ok_all &= result["checks"]["tables_7_exist"]

    session_id = None
    try:
        # 1) game_sessions / game_events 삽입·조회·삭제
        cur.execute("INSERT INTO game_sessions (quest_id, act, status) VALUES (%s, 1, 'setup')", (tag,))
        session_id = cur.lastrowid
        cur.execute("SELECT quest_id, status FROM game_sessions WHERE id=%s", (session_id,))
        row = cur.fetchone()
        result["checks"]["game_sessions_insert_select"] = (row == (tag, "setup"))
        payload = json.dumps({"dice": ["blue", "red"], "memo": "한글 payload 테스트"}, ensure_ascii=False)
        cur.execute(
            "INSERT INTO game_events (session_id, seq, round_no, turn_no, actor_type, actor_key, event_type, payload)"
            " VALUES (%s, 1, 1, 1, 'system', %s, 'poc5', %s)", (session_id, "한글키", payload))
        eid = cur.lastrowid
        cur.execute("SELECT actor_key, event_type, payload FROM game_events WHERE id=%s", (eid,))
        r = cur.fetchone()
        pj = r[2] if isinstance(r[2], dict) else json.loads(r[2])
        result["checks"]["game_events_insert_select"] = (r[0] == "한글키" and r[1] == "poc5" and pj.get("memo") == "한글 payload 테스트")
        ok_all &= result["checks"]["game_sessions_insert_select"] and result["checks"]["game_events_insert_select"]

        # 2) SELECT 1 x 50
        lat = []
        for _ in range(50):
            ms, _r = timed(lambda: (cur.execute("SELECT 1"), cur.fetchone()))
            lat.append(ms)
        result["latency"]["select1_50x"] = stats(lat)

        # 3) INSERT+SELECT x 20 (한 쌍 = INSERT 1회 + 방금 넣은 행 SELECT 1회)
        pair, ins_only, sel_only = [], [], []
        for i in range(20):
            def _pair(i=i):
                t0 = time.perf_counter()
                cur.execute(
                    "INSERT INTO game_events (session_id, seq, round_no, turn_no, actor_type, actor_key, event_type, payload)"
                    " VALUES (%s, %s, 1, 1, 'system', 'bench', 'poc5_bench', %s)",
                    (session_id, 100 + i, json.dumps({"i": i})))
                nid = cur.lastrowid
                t1 = time.perf_counter()
                cur.execute("SELECT id, event_type FROM game_events WHERE id=%s", (nid,))
                got = cur.fetchone()
                t2 = time.perf_counter()
                assert got and got[0] == nid
                return (t2 - t0) * 1000.0, (t1 - t0) * 1000.0, (t2 - t1) * 1000.0
            tot, a, b = _pair()
            pair.append(tot); ins_only.append(a); sel_only.append(b)
        result["latency"]["insert_select_pair_20x"] = stats(pair)
        result["latency"]["insert_only_20x"] = stats(ins_only)
        result["latency"]["select_only_20x"] = stats(sel_only)

        # 4) 한국어 FULLTEXT (ngram) - 임시 행
        content = "영웅은 이동 행동으로 이동력만큼 칸을 움직일 수 있다. 공격 행동으로 인접한 몬스터를 공격한다."
        cur.execute(
            "INSERT INTO rule_chunks (source_doc, source_title, page_no, section, chunk_index, content)"
            " VALUES ('other', %s, 1, '테스트', 0, %s)", (tag, content))
        ft = {}
        for term in ["이동", "공격", "이동력", "몬스터"]:
            cur.execute(
                "SELECT source_title FROM rule_chunks WHERE MATCH(content) AGAINST (%s IN NATURAL LANGUAGE MODE)", (term,))
            hits_nl = [r[0] for r in cur.fetchall()]
            cur.execute(
                "SELECT source_title FROM rule_chunks WHERE MATCH(content) AGAINST (%s IN BOOLEAN MODE)", (term,))
            hits_bool = [r[0] for r in cur.fetchall()]
            ft[term] = {"natural_found": tag in hits_nl, "boolean_found": tag in hits_bool}
        # 없는 단어는 안 걸려야 한다
        cur.execute("SELECT source_title FROM rule_chunks WHERE MATCH(content) AGAINST (%s IN NATURAL LANGUAGE MODE)", ("드래곤비행",))
        ft["_negative_드래곤비행"] = {"natural_found": tag in [r[0] for r in cur.fetchall()]}
        result["fulltext"] = ft
        ft_ok = all(ft[t]["natural_found"] and ft[t]["boolean_found"] for t in ["이동", "공격", "이동력", "몬스터"]) \
            and not ft["_negative_드래곤비행"]["natural_found"]
        result["checks"]["korean_fulltext"] = ft_ok
        ok_all &= ft_ok
    finally:
        # 정리: 테스트 행 삭제 (game_events는 CASCADE)
        try:
            cur.execute("DELETE FROM rule_chunks WHERE source_title LIKE 'poc5\\_test\\_%'")
            cur.execute("DELETE FROM game_sessions WHERE quest_id LIKE 'poc5\\_test\\_%'")
            cur.execute("SELECT COUNT(*) FROM game_sessions WHERE quest_id LIKE 'poc5\\_test\\_%'")
            left_s = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM rule_chunks WHERE source_title LIKE 'poc5\\_test\\_%'")
            left_r = cur.fetchone()[0]
            left_e = 0
            if session_id is not None:
                cur.execute("SELECT COUNT(*) FROM game_events WHERE session_id=%s", (session_id,))
                left_e = cur.fetchone()[0]
            result["cleanup"] = {"leftover_sessions": left_s, "leftover_rule_chunks": left_r, "leftover_events": left_e}
            ok_all &= (left_s == 0 and left_r == 0 and left_e == 0)
        finally:
            conn.close()

    result["ok"] = bool(ok_all)
    result["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    out = ROOT / "poc" / "results" / ("poc5_" + stamp + ".json")
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("saved:", out)
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
