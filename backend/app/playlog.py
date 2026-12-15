"""플레이 일지 서사 생성.

엔진 이벤트 로그(state.log)를 라운드별 서사로 바꾼다.
이동·공격·수색·위업·오버로드 활동을 소설 같은 문장으로 기록하고,
노션에 그대로 올릴 수 있는 마크다운을 만든다.
LLM 없이 규칙 템플릿으로 동작하므로 항상 같은 결과가 나온다.
"""
from __future__ import annotations

from typing import Any
import json
import os
import re
import urllib.request

HERO_EPITHET = {
    "grisban_the_thirsty": "굶주린 그리스반",
    "jain_fairwood": "바람 같은 제인",
    "avric_albright": "빛의 사제 아브릭",
}


def _name(state: dict, actor_id: str | None) -> str:
    if not actor_id:
        return "누군가"
    hero = state.get("heroes", {}).get(actor_id)
    if hero:
        return HERO_EPITHET.get(actor_id, hero.get("name", actor_id))
    monster = state.get("monsters", {}).get(actor_id)
    if monster:
        return monster.get("name", actor_id)
    if actor_id.startswith("goblin"):
        return "고블린 궁수"
    if actor_id.startswith("ettin"):
        return "에틴"
    return actor_id


NAME_FIX = {
    "Grisban the Thirsty": "굶주린 그리스반",
    "Jain Fairwood": "바람 같은 제인",
    "Avric Albright": "빛의 사제 아브릭",
}


def _fix_names(text: str) -> str:
    for en, ko in NAME_FIX.items():
        text = text.replace(en, ko)
    text = re.sub(r"\((?:goblin_archer|ettin)_\d+\)", "", text)
    text = re.sub(r"(?:goblin_archer|ettin)_\d+", "고블린 궁수", text)
    text = text.replace("몬스터 공격 선언 ", "")
    return text


def _attack_fact(text: str) -> str | None:
    """공격 기록을 숫자 없는 서술로 바꾼다."""
    if not text:
        return None
    # "A이(가) B을(를) 공격(...): ..." 형태에서 공격자와 대상만 뽑는다
    m = re.match(r"(.+?)이\(가\) (.+?)을\(를\) 공격", text)
    if not m:
        return None
    attacker, target = m.group(1), m.group(2)
    if "빗나감" in text:
        return f"{attacker}의 공격이 {target}을(를) 비껴갔다."
    dmg = re.search(r"피해 (\d+)", text)
    if dmg and int(dmg.group(1)) == 0:
        return f"{attacker}이(가) {target}을(를) 공격했지만 상처를 입히지 못했다."
    if dmg and int(dmg.group(1)) >= 4:
        return f"{attacker}의 일격이 {target}에게 깊이 박혔다."
    return f"{attacker}이(가) {target}을(를) 공격해 상처를 입혔다."


def _sentence(state: dict, event: dict) -> str | None:
    t = event.get("type")
    d = event.get("data") or {}
    text = _fix_names(event.get("text", ""))
    if t == "moved":
        who = _name(state, d.get("actor"))
        return f"{who}이(가) 어둠을 헤치고 앞으로 나아갔다."
    if t in ("attack_resolved", "monster_attack_declared"):
        return _attack_fact(text)
    if t == "search_card_drawn":
        who = _name(state, d.get("hero"))
        return f"잠시 멈춘 {who}이(가) 주변을 뒤져 무언가를 찾아냈다."
    if t == "heroic_feat_used":
        who = _name(state, d.get("hero"))
        return f"결정적인 순간, {who}이(가) 위업을 발휘했다!"
    if t == "hero_knocked_out":
        return f"{text}. 쓰러진 동료를 보며 일행의 얼굴이 굳었다."
    if t == "hero_stood_up":
        return f"{text}. 다시 일어선 눈빛에는 꺾이지 않은 의지가 있었다."
    if t == "monster_removed":
        if d.get("reason") == "escaped":
            return "고블린 한 마리가 출구를 빠져나갔다. 오버로드의 웃음소리가 어둠 속에서 울렸다."
        return f"{text}."
    if t == "overlord_card_played":
        return f"오버로드가 카드를 내밀었다. {text}"
    if t == "overlord_tokens_changed":
        return f"피로 토큰이 {d.get('total', '?')}개가 되었다. 시간이 영웅들의 편이 아니었다."
    if t == "skill_used":
        return f"{text}."
    if t == "rest_declared":
        who = _name(state, d.get("hero"))
        return f"{who}이(가) 잠시 숨을 골랐다."
    if t == "game_over":
        return f"**{text}**"
    return None


def build_play_log(state: dict) -> dict[str, Any]:
    """상태 dict에서 라운드별 서사와 마크다운 일지를 만든다."""
    rounds: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for event in state.get("log", []):
        if event.get("type") == "round_started":
            current = {"round": (event.get("data") or {}).get("round", len(rounds) + 1),
                       "sentences": []}
            rounds.append(current)
            continue
        sentence = _sentence(state, event)
        if sentence and current is not None:
            # 같은 문장 연속 반복은 한 번만
            if not current["sentences"] or current["sentences"][-1] != sentence:
                current["sentences"].append(sentence)

    winner = state.get("winner")
    winner_ko = {"heroes": "영웅 승리", "overlord": "오버로드 승리"}.get(winner, "진행 중")
    lines = [
        "# 플레이 일지 — First Blood",
        "",
        f"- 결과: **{winner_ko}**, {state.get('round', 0)}라운드",
        f"- 피로 토큰: {state.get('overlord_fatigue_tokens', 0)}개",
        "",
    ]
    for r in rounds:
        lines.append(f"## {r['round']}라운드")
        lines.append("")
        if r["sentences"]:
            # 세 문장마다 문단을 나눠 숨고르기를 준다
            paras = [" ".join(r["sentences"][i:i + 3])
                     for i in range(0, len(r["sentences"]), 3)]
            lines.append("\n\n".join(paras))
        else:
            lines.append("조용한 라운드였다. 그러나 폭풍은 가까워지고 있었다.")
        lines.append("")
    return {"rounds": rounds, "winner": winner, "markdown": "\n".join(lines)}


def finalize_play_log(state: dict, llm_client=None) -> dict[str, Any]:
    """종료 시 완성본. LLM 윤문이 가능하면 다듬고, 실패하면 템플릿본을 쓴다.

    라운드별 서사는 이미 쌓여 있으므로 LLM은 전체를 한 번만 윤문한다.
    입력이 라운드 수만큼의 짧은 문단이라 4B 로컬 모델로도 부담이 크지 않다.
    """
    base = build_play_log(state)
    if llm_client is None:
        return {**base, "polished": False}
    prompt = (
        "다음 보드게임 플레이 일지를 소설 같은 여행기로 다듬어라. "
        "사건과 결과는 바꾸지 말고, 라운드 구분은 유지하라.\n\n" + base["markdown"]
    )
    try:
        polished = llm_client(prompt)
    except Exception:
        return {**base, "polished": False}
    if not polished or len(polished) < 50:
        return {**base, "polished": False}
    return {**base, "markdown": polished, "polished": True}


def _markdown_to_blocks(markdown: str) -> list[dict]:
    blocks = []
    for line in markdown.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("## "):
            kind, text = "heading_2", line[3:]
        elif line.startswith("# "):
            kind, text = "heading_1", line[2:]
        elif line.startswith("- "):
            kind, text = "bulleted_list_item", line[2:]
        else:
            kind, text = "paragraph", line
        text = text.replace("**", "")[:1900]
        blocks.append({
            "object": "block", "type": kind,
            kind: {"rich_text": [{"type": "text", "text": {"content": text}}]},
        })
    return blocks[:100]


def upload_play_log_to_notion(title: str, markdown: str) -> dict[str, Any]:
    """완성본 일지를 노션 플레이 일지 페이지 아래 하위 페이지로 올린다.

    NOTION_TOKEN과 NOTION_PLAYLOG_PAGE_ID가 없으면 올리지 않고 이유를 반환한다.
    """
    token = os.environ.get("NOTION_TOKEN")
    parent_id = os.environ.get("NOTION_PLAYLOG_PAGE_ID")
    if not token or not parent_id:
        return {"uploaded": False, "reason": "NOTION_TOKEN 또는 NOTION_PLAYLOG_PAGE_ID 없음"}
    body = {
        "parent": {"page_id": parent_id},
        "properties": {"title": {"title": [{"text": {"content": title}}]}},
        "children": _markdown_to_blocks(markdown),
    }
    req = urllib.request.Request(
        "https://api.notion.com/v1/pages",
        data=json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Notion-Version": "2022-06-28",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            data = json.loads(res.read())
        return {"uploaded": True, "url": data.get("url"), "page_id": data.get("id")}
    except Exception as err:
        return {"uploaded": False, "reason": str(err)}


def ollama_polish(markdown: str) -> str:
    """Ollama qwen3.5:4b로 일지를 소설처럼 윤문한다."""
    base = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    prompt = (
        "다음 보드게임 플레이 일지를 소설 같은 여행기로 다듬어라. "
        "사건, 결과, 라운드 구분은 바꾸지 마라. 등장인물 이름은 원문 그대로 써라. "
        "숫자 기록은 문장으로 풀어 쓰고, 영웅들의 행동에 생동감을 더하라. "
        "마크다운 형식은 유지하라.\n\n" + markdown
    )
    body = {"model": "qwen3.5:4b", "prompt": prompt, "stream": False,
            "think": False, "options": {"temperature": 0.7}}
    req = urllib.request.Request(
        base + "/api/generate", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=180) as res:
        return json.loads(res.read()).get("response", "").strip()


def round_facts(state: dict) -> list[dict[str, Any]]:
    """라운드별 사실 목록. LLM이 여행기로 새로 쓸 재료다."""
    rounds: list[dict[str, Any]] = []
    current = None
    for event in state.get("log", []):
        if event.get("type") == "round_started":
            current = {"round": (event.get("data") or {}).get("round", len(rounds) + 1),
                       "facts": []}
            rounds.append(current)
            continue
        sentence = _sentence(state, event)
        if sentence and current is not None and sentence not in current["facts"]:
            current["facts"].append(sentence)
    return rounds


def ollama_write_round(round_no: int, facts: list[str]) -> str:
    """한 라운드의 사실 목록을 여행기 문단으로 쓴다."""
    base = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    prompt = (
        f"보드게임 {round_no}라운드의 사실 목록이다. 소설 같은 여행기 문단으로 써라.\n"
        "규칙: 등장인물은 굶주린 그리스반, 바람 같은 제인, 빛의 사제 아브릭, "
        "고블린 궁수, 에틴뿐이다. 다른 이름을 만들지 않는다. 없는 사건을 만들지 않는다. "
        "2~4문장으로 쓰고, 행동 사이에는 자연스러운 연결을 넣는다.\n\n"
        + "\n".join(f"- {f}" for f in facts)
    )
    body = {"model": "qwen3.5:4b", "prompt": prompt, "stream": False,
            "think": False, "options": {"temperature": 0.7}}
    req = urllib.request.Request(
        base + "/api/generate", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as res:
        return json.loads(res.read()).get("response", "").strip()


def finalize_play_log_v2(state: dict) -> dict[str, Any]:
    """라운드별 사실 목록으로 LLM이 여행기를 새로 쓴다. 실패한 라운드는 템플릿으로."""
    base = build_play_log(state)
    lines = base["markdown"].split("## ")[0].rstrip().splitlines()
    polished_any = False
    for r in round_facts(state):
        lines.append(f"## {r['round']}라운드")
        lines.append("")
        try:
            text = ollama_write_round(r["round"], r["facts"]) if r["facts"] else ""
        except Exception:
            text = ""
        if text and len(text) > 30:
            lines.append(text)
            polished_any = True
        elif r["facts"]:
            lines.append(" ".join(r["facts"]))
        else:
            lines.append("조용한 라운드였다. 그러나 폭풍은 가까워지고 있었다.")
        lines.append("")
    return {**base, "markdown": "\n".join(lines), "polished": polished_any}
