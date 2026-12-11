#!/usr/bin/env python3
"""PoC-2: Ollama qwen3.5:4b on Mac (M1 Pro 16GB)
한국어 Overlord 대사, JSON 출력(format 유/무), thinking on/off, 메모리 측정.

사용: python3 poc/poc2_ollama_qwen.py
- 표준 라이브러리만 사용 (urllib)
- Ollama HTTP API: http://localhost:11434
- 결과는 poc/results/poc2_<timestamp>.json 에 저장
"""
import json
import os
import re
import statistics
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime

BASE = "http://localhost:11434"
MODEL = "qwen3.5:4b"
HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
os.makedirs(RESULTS, exist_ok=True)

SYSTEM_SPEECH = (
    "너는 보드게임 'Descent 2판: First Blood'의 오버로드(악역 내레이터)다. "
    "항상 한국어로, 오버로드다운 위협적이고 비웃는 말투로 1~2문장만 짧게 말하라. "
    "주사위 눈, 피해량, 체력, 칸 수 같은 게임 수치는 절대 지어내지 마라. "
    "설명이나 따옴표 없이 대사만 출력하라."
)
SYSTEM_JSON = (
    "너는 보드게임 'Descent 2판: First Blood'의 오버로드다. "
    "주어진 상황과 합법 행동 목록을 보고 오버로드의 행동을 하나 고르고, 한국어 대사를 붙여라. "
    "반드시 아래 형식의 JSON 객체 하나만 출력하라. 다른 텍스트는 쓰지 마라.\n"
    '{"speech": "한국어 대사", "action": {"type": "move|attack|spawn|pass 중 하나", '
    '"monster": "몬스터 이름", "target": "대상 영웅 또는 위치"}, "mood": "분위기"}'
)

KOREAN_PROMPTS = [
    ("monsters_appear", "상황: 영웅들이 문을 열자 어둠 속에서 몬스터 무리가 나타난다. 오버로드의 대사를 하라."),
    ("hero_knocked_out", "상황: 영웅 한 명이 몬스터의 공격을 받고 쓰러졌다(기절). 오버로드의 대사를 하라."),
    ("turn_end", "상황: 영웅들의 턴이 끝나고 오버로드의 턴이 시작된다. 오버로드의 대사를 하라."),
]

JSON_SITUATIONS = [
    "상황: 고블린 궁수가 영웅 그레이스크와 같은 방에 있고 사거리 안에 있다. "
    "합법 행동: [attack goblin_archer -> grisban / move goblin_archer -> 문 앞 / pass]",
    "상황: 영웅들이 복도 끝에 모여 있다. 옆 방에서 몬스터를 새로 불러낼 수 있다. "
    "합법 행동: [spawn ettin -> 옆 방 / move ettin -> 복도 / pass]",
    "상황: 에틴이 영웅 아쉔과 인접해 있다. "
    "합법 행동: [attack ettin -> ashen / move ettin -> 계단 / pass]",
    "상황: 영웅 시르스가 멀리 떨어져 있고, 고블린 궁수는 아직 사거리 밖이다. "
    "합법 행동: [move goblin_archer -> 시르스 쪽 방 / pass]",
    "상황: 모든 몬스터가 영웅에게 닿을 수 없는 위치에 있다. "
    "합법 행동: [pass]",
]

JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "speech": {"type": "string"},
        "action": {
            "type": "object",
            "properties": {
                "type": {"type": "string", "enum": ["move", "attack", "spawn", "pass"]},
                "monster": {"type": "string"},
                "target": {"type": "string"},
            },
            "required": ["type", "monster", "target"],
        },
        "mood": {"type": "string"},
    },
    "required": ["speech", "action", "mood"],
}


def sh(cmd):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=60).stdout
    except Exception as e:  # noqa
        return f"ERR {e}"


def _num(s):
    m = re.match(r"([\d.]+)\s*([KMGT]?)i?B?", s.strip())
    if not m:
        return None
    v = float(m.group(1))
    return v * {"": 1 / 1024 / 1024, "K": 1 / 1024, "M": 1, "G": 1024, "T": 1024 * 1024}[m.group(2)]


def memory_snapshot(label):
    snap = {"label": label, "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    mp = sh("memory_pressure")
    m = re.search(r"free percentage:\s*(\d+)%", mp)
    snap["memory_free_pct"] = int(m.group(1)) if m else None
    vm = sh("vm_stat")
    ps = 16384
    m = re.search(r"page size of (\d+) bytes", vm)
    if m:
        ps = int(m.group(1))
    pages = {}
    for key in ["Pages free", "Pages active", "Pages inactive", "Pages wired down",
                "Pages occupied by compressor", "Pages stored in compressor", "Pages purgeable",
                "File-backed pages", "Anonymous pages", "Swapins", "Swapouts"]:
        m = re.search(re.escape(key) + r":\s+(\d+)", vm)
        if m:
            pages[key] = int(m.group(1))
    snap["vm_stat_pages"] = pages
    mb = ps / 1024 / 1024
    for key, name in [("Pages free", "free_mb"), ("Pages wired down", "wired_mb"),
                      ("Pages occupied by compressor", "compressor_mb"),
                      ("Pages active", "active_mb"), ("Pages inactive", "inactive_mb")]:
        if key in pages:
            snap[name] = round(pages[key] * mb, 1)
    top = sh("top -l 1 -n 0")
    m = re.search(r"PhysMem:\s*(.+)", top)
    snap["top_physmem"] = m.group(1).strip() if m else None
    if m:
        u = re.search(r"([\d.]+[KMGT]) used", m.group(1))
        un = re.search(r"([\d.]+[KMGT]) unused", m.group(1))
        snap["top_used_mb"] = round(_num(u.group(1)), 1) if u else None
        snap["top_unused_mb"] = round(_num(un.group(1)), 1) if un else None
    m = re.search(r"Load Avg:\s*([\d.]+),\s*([\d.]+),\s*([\d.]+)", top)
    snap["load_avg"] = [float(x) for x in m.groups()] if m else None
    m = re.search(r"CPU usage:\s*([\d.]+)% user,\s*([\d.]+)% sys,\s*([\d.]+)% idle", top)
    snap["cpu_pct"] = {"user": float(m.group(1)), "sys": float(m.group(2)), "idle": float(m.group(3))} if m else None
    sw = sh("sysctl vm.swapusage")
    m = re.search(r"total = ([\d.]+)M\s+used = ([\d.]+)M\s+free = ([\d.]+)M", sw)
    if m:
        snap["swap_total_mb"], snap["swap_used_mb"], snap["swap_free_mb"] = (float(x) for x in m.groups())
    ps_out = sh("ollama ps")
    snap["ollama_ps"] = ps_out.strip()
    procs = []
    for line in sh("ps -Ao pid,ppid,rss,command").splitlines():
        if "ollama" in line.lower() and "grep" not in line and "poc2" not in line:
            parts = line.split(None, 3)
            if len(parts) == 4 and parts[0].isdigit():
                p = {"pid": int(parts[0]), "rss_mb": round(int(parts[2]) / 1024, 1), "command": parts[3]}
                fp = sh(f"footprint -p {parts[0]}")
                m = re.search(r"Footprint:\s*([\d.]+\s*[KMGT]?B)", fp)
                p["footprint_mb"] = round(_num(m.group(1)), 1) if m else None
                m = re.search(r"([\d.]+\s*[KMGT]?B)\s+\S+\s+\S+\s+\d+\s+IOAccelerator \(graphics\)", fp)
                p["footprint_graphics_mb"] = round(_num(m.group(1)), 1) if m else None
                procs.append(p)
    snap["ollama_processes"] = procs
    snap["ollama_rss_total_mb"] = round(sum(p["rss_mb"] for p in procs), 1)
    snap["ollama_footprint_total_mb"] = round(sum(p["footprint_mb"] or 0 for p in procs), 1)
    return snap


class Sampler(threading.Thread):
    """생성 중 메모리 샘플링 (약 1초 간격, top 없이 가벼운 항목만)."""

    def __init__(self, label):
        super().__init__(daemon=True)
        self.label = label
        self.samples = []
        self.stop_evt = threading.Event()

    def run(self):
        while not self.stop_evt.is_set():
            s = {"t": round(time.time(), 2)}
            m = re.search(r"free percentage:\s*(\d+)%", sh("memory_pressure"))
            s["memory_free_pct"] = int(m.group(1)) if m else None
            m = re.search(r"used = ([\d.]+)M", sh("sysctl vm.swapusage"))
            s["swap_used_mb"] = float(m.group(1)) if m else None
            vm = sh("vm_stat")
            for key, name in [("Pages wired down", "wired_mb"), ("Pages occupied by compressor", "compressor_mb")]:
                mm = re.search(re.escape(key) + r":\s+(\d+)", vm)
                s[name] = round(int(mm.group(1)) * 16384 / 1024 / 1024, 1) if mm else None
            fps, rss = 0.0, 0.0
            for line in sh("ps -Ao pid,rss,command").splitlines():
                if "ollama" in line.lower() and "grep" not in line and "poc2" not in line:
                    parts = line.split(None, 2)
                    rss += int(parts[1]) / 1024
                    mm = re.search(r"Footprint:\s*([\d.]+\s*[KMGT]?B)", sh(f"footprint -p {parts[0]}"))
                    if mm:
                        fps += _num(mm.group(1))
            s["ollama_rss_total_mb"] = round(rss, 1)
            s["ollama_footprint_total_mb"] = round(fps, 1)
            self.samples.append(s)
            self.stop_evt.wait(1.0)

    def summary(self):
        out = {"label": self.label, "n_samples": len(self.samples), "samples": self.samples}
        for k in ["memory_free_pct", "swap_used_mb", "wired_mb", "compressor_mb",
                  "ollama_rss_total_mb", "ollama_footprint_total_mb"]:
            vals = [s[k] for s in self.samples if s.get(k) is not None]
            if vals:
                out[k] = {"min": min(vals), "max": max(vals), "mean": round(statistics.mean(vals), 1)}
        return out


def chat(messages, think, fmt=None, num_predict=256, keep_alive="30m", temperature=None):
    body = {
        "model": MODEL,
        "messages": messages,
        "stream": True,
        "think": think,
        "keep_alive": keep_alive,
        "options": {"num_predict": num_predict},
    }
    if fmt is not None:
        body["format"] = fmt
    if temperature is not None:
        body["options"]["temperature"] = temperature
    req = urllib.request.Request(BASE + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    first_any = None
    first_content = None
    content, thinking = [], []
    final = {}
    with urllib.request.urlopen(req, timeout=900) as resp:
        for raw in resp:
            if not raw.strip():
                continue
            chunk = json.loads(raw)
            msg = chunk.get("message", {})
            now = time.perf_counter()
            if (msg.get("content") or msg.get("thinking")) and first_any is None:
                first_any = now - t0
            if msg.get("content") and first_content is None:
                first_content = now - t0
            content.append(msg.get("content", ""))
            thinking.append(msg.get("thinking", ""))
            if chunk.get("done"):
                final = chunk
    wall = time.perf_counter() - t0
    ns = 1e9
    rec = {
        "think": think,
        "format": "json_schema" if isinstance(fmt, dict) else fmt,
        "content": "".join(content),
        "thinking": "".join(thinking),
        "done_reason": final.get("done_reason"),
        "wall_s": round(wall, 3),
        "ttft_first_token_s": round(first_any, 3) if first_any is not None else None,
        "ttft_first_content_s": round(first_content, 3) if first_content is not None else None,
        "total_duration_s": round(final.get("total_duration", 0) / ns, 3),
        "load_duration_s": round(final.get("load_duration", 0) / ns, 3),
        "prompt_eval_count": final.get("prompt_eval_count"),
        "prompt_eval_cached_count": final.get("prompt_eval_cached_count"),
        "prompt_eval_duration_s": round(final.get("prompt_eval_duration", 0) / ns, 3),
        "eval_count": final.get("eval_count"),
        "eval_duration_s": round(final.get("eval_duration", 0) / ns, 3),
    }
    if rec["eval_duration_s"]:
        rec["eval_tok_per_s"] = round(rec["eval_count"] / rec["eval_duration_s"], 2)
    if rec["prompt_eval_duration_s"]:
        rec["prompt_tok_per_s"] = round(rec["prompt_eval_count"] / rec["prompt_eval_duration_s"], 2)
    return rec


def try_parse_json(text):
    try:
        return json.loads(text), "strict"
    except Exception:
        pass
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            return json.loads(m.group(0)), "extracted"
        except Exception:
            pass
    return None, None


def schema_check(obj):
    errs = []
    if not isinstance(obj, dict):
        return False, ["not an object"]
    for k in ["speech", "action", "mood"]:
        if k not in obj:
            errs.append(f"missing {k}")
    if "speech" in obj and not isinstance(obj["speech"], str):
        errs.append("speech not str")
    if "mood" in obj and not isinstance(obj["mood"], str):
        errs.append("mood not str")
    a = obj.get("action")
    if "action" in obj:
        if not isinstance(a, dict):
            errs.append("action not object")
        else:
            for k in ["type", "monster", "target"]:
                if k not in a:
                    errs.append(f"missing action.{k}")
                elif not isinstance(a[k], str):
                    errs.append(f"action.{k} not str")
            if isinstance(a.get("type"), str) and a["type"] not in ["move", "attack", "spawn", "pass"]:
                errs.append(f"action.type invalid: {a['type']}")
    return (len(errs) == 0), errs


def legal_check(obj, situation):
    """action이 상황에 제시된 합법 행동 목록에 있는지 (monster + type 기준)."""
    if not isinstance(obj, dict) or not isinstance(obj.get("action"), dict):
        return None
    legal = re.findall(r"(attack|move|spawn|pass)(?:\s+(\w+))?(?:\s*->\s*([^/\]]+))?", situation)
    a = obj["action"]
    for t, mon, tgt in legal:
        if a.get("type") == t and (not mon or a.get("monster", "").strip().lower() == mon.lower()):
            return True
    return False


def stats(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return None
    return {"n": len(vals), "mean": round(statistics.mean(vals), 3), "median": round(statistics.median(vals), 3),
            "min": round(min(vals), 3), "max": round(max(vals), 3)}


def log(*a):
    print(*a, flush=True)


def main():
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = {"poc": "PoC-2", "timestamp": ts, "model": MODEL, "host": sh("sysctl -n machdep.cpu.brand_string").strip(),
           "macos": sh("sw_vers -productVersion").strip(), "ollama_version": sh("ollama --version").strip(),
           "model_info": sh(f"ollama show {MODEL}"), "runs": {}}
    snaps = {}

    # 모델이 내려가 있는 상태에서 시작
    sh(f"ollama stop {MODEL}")
    time.sleep(3)
    snaps["before_load"] = memory_snapshot("before_load (모델 미로드)")
    log("before_load", snaps["before_load"]["memory_free_pct"], snaps["before_load"]["swap_used_mb"])

    # 콜드 로드
    cold = chat([{"role": "user", "content": "안녕"}], think=False, num_predict=8)
    out["cold_load"] = cold
    log("cold load_duration_s", cold["load_duration_s"])
    time.sleep(2)
    snaps["loaded_idle"] = memory_snapshot("loaded_idle (로드 후 대기)")
    log("loaded_idle", snaps["loaded_idle"]["memory_free_pct"], snaps["loaded_idle"]["ollama_footprint_total_mb"])

    sampler = Sampler("during_generation")
    sampler.start()

    # (a) 한국어 대사 3개, think off
    runs = []
    for name, p in KOREAN_PROMPTS:
        r = chat([{"role": "system", "content": SYSTEM_SPEECH}, {"role": "user", "content": p}],
                 think=False, num_predict=200)
        r["name"] = name
        r["prompt"] = p
        r["contains_digits"] = bool(re.search(r"\d", r["content"]))
        r["sentences"] = len([s for s in re.split(r"[.!?。]+", r["content"]) if s.strip()])
        runs.append(r)
        log("korean", name, repr(r["content"]), r["total_duration_s"])
    out["runs"]["korean_think_off"] = runs

    # (b) JSON: format=schema 10회, format 없음 5회 (think off)
    for label, fmt, n in [("json_schema_think_off", JSON_SCHEMA, 10), ("json_noformat_think_off", None, 5)]:
        runs = []
        for i in range(n):
            sit = JSON_SITUATIONS[i % len(JSON_SITUATIONS)]
            r = chat([{"role": "system", "content": SYSTEM_JSON}, {"role": "user", "content": sit}],
                     think=False, fmt=fmt, num_predict=300)
            r["i"] = i
            r["situation"] = sit
            obj, how = try_parse_json(r["content"])
            r["parse_strict"] = how == "strict"
            r["parse_any"] = obj is not None
            r["parse_mode"] = how
            ok, errs = schema_check(obj) if obj is not None else (False, ["parse failed"])
            r["schema_valid"] = ok
            r["schema_errors"] = errs
            r["legal_action"] = legal_check(obj, sit)
            r["parsed"] = obj
            runs.append(r)
            log(label, i, r["parse_strict"], r["schema_valid"], r["legal_action"], r["total_duration_s"],
                repr(r["content"][:160]))
        out["runs"][label] = runs

    # (c) thinking off vs on: 같은 한국어 프롬프트 3개씩, JSON 스키마 2개씩
    for think in [False, True]:
        runs = []
        for name, p in KOREAN_PROMPTS:
            r = chat([{"role": "system", "content": SYSTEM_SPEECH}, {"role": "user", "content": p}],
                     think=think, num_predict=2048 if think else 200)
            r["name"] = name
            runs.append(r)
            log("think", think, name, r["total_duration_s"], r["eval_count"], repr(r["content"][:120]),
                "thinking_chars", len(r["thinking"]))
        out["runs"][f"thinking_{'on' if think else 'off'}_speech"] = runs
        runs = []
        for i in range(2):
            sit = JSON_SITUATIONS[i]
            r = chat([{"role": "system", "content": SYSTEM_JSON}, {"role": "user", "content": sit}],
                     think=think, fmt=JSON_SCHEMA, num_predict=2048 if think else 300)
            r["i"] = i
            obj, how = try_parse_json(r["content"])
            r["parse_strict"] = how == "strict"
            r["schema_valid"] = schema_check(obj)[0] if obj is not None else False
            runs.append(r)
            log("think-json", think, i, r["total_duration_s"], r["eval_count"], r["schema_valid"],
                "thinking_chars", len(r["thinking"]), repr(r["content"][:160]))
        out["runs"][f"thinking_{'on' if think else 'off'}_json"] = runs

    sampler.stop_evt.set()
    sampler.join(timeout=10)
    out["memory_during_generation"] = sampler.summary()
    time.sleep(2)
    snaps["loaded_idle_after"] = memory_snapshot("loaded_idle_after (생성 종료 후 로드 상태)")

    sh(f"ollama stop {MODEL}")
    time.sleep(5)
    snaps["after_unload"] = memory_snapshot("after_unload (ollama stop 이후)")
    log("after_unload", snaps["after_unload"]["memory_free_pct"], snaps["after_unload"]["swap_used_mb"])
    out["memory_snapshots"] = snaps

    # 요약 통계
    summ = {}
    for label, runs in out["runs"].items():
        s = {
            "n": len(runs),
            "total_duration_s": stats([r["total_duration_s"] for r in runs]),
            "ttft_first_token_s": stats([r["ttft_first_token_s"] for r in runs]),
            "ttft_first_content_s": stats([r["ttft_first_content_s"] for r in runs]),
            "eval_tok_per_s": stats([r.get("eval_tok_per_s") for r in runs]),
            "prompt_tok_per_s": stats([r.get("prompt_tok_per_s") for r in runs]),
            "eval_count": stats([r["eval_count"] for r in runs]),
        }
        if "json" in label:
            s["parse_strict_rate"] = f"{sum(r['parse_strict'] for r in runs)}/{len(runs)}"
            s["schema_valid_rate"] = f"{sum(r['schema_valid'] for r in runs)}/{len(runs)}"
            if "legal_action" in runs[0]:
                s["legal_action_rate"] = f"{sum(1 for r in runs if r['legal_action'])}/{len(runs)}"
        summ[label] = s
    out["summary"] = summ

    path = os.path.join(RESULTS, f"poc2_{ts}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    log("saved", path)
    log(json.dumps(summ, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
