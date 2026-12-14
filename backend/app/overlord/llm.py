"""Ollama Qwen3.5-4B 기반 오버로드 후보 선택기 (PoC-4).

엔진이 생성한 합법 후보 목록(decision_view)을 입력으로 받아
candidate_id, 선택 이유(reason), 오버로드 대사(dialogue)를 JSON으로 생성한다.
파싱 실패·없는 후보 ID·시간 초과 시 재시도하고, 그래도 실패하면
heuristic_choice로 자동 fallback해 게임 턴이 멈추지 않게 한다.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

from ..engine import Engine, GameState
from .candidates import Candidate, decision_view, heuristic_choice
from .turn import Decision

DEFAULT_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3.5:4b")

BASE_SYSTEM_PROMPT = (
    "너는 보드게임 'Descent 2판'의 오버로드(악역 지휘관)다.\n"
    "공통 규칙:\n"
    "1. 반드시 제공된 candidates 목록에 있는 candidate_id 중 정확히 하나만 고른다.\n"
    "2. 아래 시나리오의 승리 조건과 특별 규칙을 최우선으로 고려해 전략적으로 선택한다.\n"
    "3. reason은 선택한 전략적 이유를 한국어 1문장으로 간결하게 쓴다.\n"
    "4. dialogue는 오버로드다운 위엄 있고 위협적인 한국어 대사 1~2문장으로 쓴다. "
    "좌표, 주사위 수치, 체력 숫자, 게임 규칙 메타 용어(토큰·턴·게임 등), 비속어는 쓰지 마라.\n"
    "5. 반드시 지정된 JSON 객체 하나만 출력하라."
)


def build_system_prompt(engine: Engine) -> str:
    """현재 엔진에 로드된 퀘스트 JSON에서 시나리오명·승리 조건·특별 규칙을 읽어 시스템 프롬프트를 구성한다."""
    quest_id = engine.quest.quest_id
    quest_data = engine.static.quests.get(quest_id)
    if not quest_data:
        return BASE_SYSTEM_PROMPT

    q_meta = quest_data.get("quest") or {}
    name_ko = q_meta.get("name_ko") or quest_id
    name_en = q_meta.get("name_en")
    title = f"{name_ko} ({name_en})" if name_en else name_ko

    lines = [BASE_SYSTEM_PROMPT, "", f"[현재 시나리오: {title}]"]
    victory = quest_data.get("victory") or {}
    overlord_vic = (victory.get("overlord") or {}).get("summary_ko")
    heroes_vic = (victory.get("heroes") or {}).get("summary_ko")
    if overlord_vic:
        lines.append(f"- 오버로드 승리 조건: {overlord_vic}")
    if heroes_vic:
        lines.append(f"- 영웅 승리 조건(패배 주의): {heroes_vic}")

    for rule in quest_data.get("special_rules") or []:
        summary = rule.get("summary_ko")
        if summary:
            lines.append(f"- 특별 규칙: {summary}")

    return "\n".join(lines)


def build_decision_schema(
    candidate_ids: list[str] | None = None,
    constrain_enum: bool = True,
) -> dict[str, Any]:
    candidate_prop: dict[str, Any] = {"type": "string"}
    if constrain_enum and candidate_ids:
        candidate_prop["enum"] = list(candidate_ids)
    return {
        "type": "object",
        "properties": {
            "candidate_id": candidate_prop,
            "reason": {"type": "string"},
            "dialogue": {"type": "string"},
        },
        "required": ["candidate_id", "reason", "dialogue"],
    }


@dataclass(frozen=True)
class OllamaResponse:
    content: str
    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    done_reason: str | None = None


class ChatClient(Protocol):
    def chat(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        fmt: dict[str, Any] | None,
        think: bool,
        num_predict: int,
        temperature: float,
        timeout_s: float,
        keep_alive: str,
    ) -> OllamaResponse: ...


class OllamaClient:
    """표준 라이브러리 urllib 기반 Ollama /api/chat 클라이언트."""

    def __init__(self, base_url: str = DEFAULT_BASE_URL):
        self.base_url = base_url.rstrip("/")

    def chat(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        fmt: dict[str, Any] | None,
        think: bool = False,
        num_predict: int = 256,
        temperature: float = 0.2,
        timeout_s: float = 30.0,
        keep_alive: str = "30m",
    ) -> OllamaResponse:
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
            "think": think,
            "keep_alive": keep_alive,
            "options": {
                "num_predict": num_predict,
                "temperature": temperature,
            },
        }
        if fmt is not None:
            body["format"] = fmt

        req = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        latency_ms = int((time.perf_counter() - t0) * 1000)

        msg = payload.get("message") or {}
        return OllamaResponse(
            content=str(msg.get("content") or ""),
            latency_ms=latency_ms,
            prompt_tokens=payload.get("prompt_eval_count"),
            completion_tokens=payload.get("eval_count"),
            done_reason=payload.get("done_reason"),
        )


def _strip_code_fence(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        return "\n".join(lines).strip()
    return stripped


def _parse_and_validate(
    raw: str,
    valid_ids: set[str],
) -> tuple[dict[str, Any] | None, bool, bool, str | None]:
    """원본 출력에서 JSON 파싱과 스키마·후보 ID 유효성을 검증한다.

    반환: (parsed_json, json_valid, candidate_valid, error_message)
    """
    cleaned = _strip_code_fence(raw)
    if not cleaned:
        return None, False, False, "빈 응답"
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as err:
        return None, False, False, f"JSON 파싱 실패: {err.msg}"

    if not isinstance(parsed, dict):
        return None, False, False, "JSON 최상위가 객체가 아님"

    cand_id = parsed.get("candidate_id")
    reason = parsed.get("reason")
    dialogue = parsed.get("dialogue")
    if not all(isinstance(v, str) for v in (cand_id, reason, dialogue)):
        return parsed, False, False, "필수 문자열 필드(candidate_id/reason/dialogue) 누락 또는 형식 오류"
    if not cand_id.strip():
        return parsed, False, False, "candidate_id가 비어 있음"

    if cand_id not in valid_ids:
        return parsed, True, False, f"후보 목록에 없는 candidate_id: {cand_id}"

    return parsed, True, True, None


class OllamaOverlordSelector:
    """Ollama Qwen3.5-4B로 합법 후보 중 하나를 고르는 선택기."""

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        *,
        max_retries: int = 1,
        timeout_s: float = 30.0,
        temperature: float = 0.2,
        num_predict: int = 256,
        think: bool = False,
        constrain_candidate_enum: bool = True,
        keep_alive: str = "30m",
        adapter: str = "base",
        client: ChatClient | None = None,
    ):
        self.model = model
        self.base_url = base_url
        self.max_retries = max(0, max_retries)
        self.timeout_s = timeout_s
        self.temperature = temperature
        self.num_predict = num_predict
        self.think = think
        self.constrain_candidate_enum = constrain_candidate_enum
        self.keep_alive = keep_alive
        self.adapter = adapter
        self.client: ChatClient = client or OllamaClient(base_url=base_url)

    def __call__(
        self,
        engine: Engine,
        state: GameState,
        monster_id: str,
        candidates: list[Candidate],
    ) -> Decision:
        view = decision_view(state, monster_id, candidates)
        valid_ids = [c.candidate_id for c in candidates]
        valid_set = set(valid_ids)
        schema = build_decision_schema(
            valid_ids,
            constrain_enum=self.constrain_candidate_enum,
        )
        prompt_summary = (
            f"R{state.round} {monster_id} (후보 {len(candidates)}개, "
            f"토큰 {state.overlord_fatigue_tokens}/5)"
        )
        user_payload = json.dumps(view, ensure_ascii=False)
        system_prompt = build_system_prompt(engine)
        messages: list[dict[str, str]] = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": (
                    "아래 현재 상태와 합법 행동 후보를 보고 최선의 후보 하나를 골라 JSON으로 답하라.\n"
                    f"{user_payload}"
                ),
            },
        ]

        total_latency_ms = 0
        last_raw: str | None = None
        last_parsed: dict[str, Any] | None = None
        last_json_valid = False
        last_cand_valid = False
        last_error = "알 수 없는 오류"
        last_prompt_tokens: int | None = None
        last_completion_tokens: int | None = None

        for attempt in range(self.max_retries + 1):
            t0 = time.perf_counter()
            try:
                resp = self.client.chat(
                    model=self.model,
                    messages=messages,
                    fmt=schema,
                    think=self.think,
                    num_predict=self.num_predict,
                    temperature=self.temperature,
                    timeout_s=self.timeout_s,
                    keep_alive=self.keep_alive,
                )
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as err:
                total_latency_ms += int((time.perf_counter() - t0) * 1000)
                last_error = f"Ollama 호출 오류: {err}"
                continue

            total_latency_ms += resp.latency_ms
            last_raw = resp.content
            last_prompt_tokens = resp.prompt_tokens
            last_completion_tokens = resp.completion_tokens

            parsed, json_ok, cand_ok, err_msg = _parse_and_validate(resp.content, valid_set)
            last_parsed = parsed
            last_json_valid = json_ok
            last_cand_valid = cand_ok

            if json_ok and cand_ok and parsed is not None:
                return Decision(
                    monster_id=monster_id,
                    candidate_id=parsed["candidate_id"],
                    reason=parsed["reason"].strip(),
                    dialogue=parsed["dialogue"].strip(),
                    source="llm",
                    candidate_count=len(candidates),
                    latency_ms=total_latency_ms,
                    retries=attempt,
                    json_valid=True,
                    candidate_valid=True,
                    model_name=self.model,
                    adapter=self.adapter,
                    prompt_summary=prompt_summary,
                    raw_output=last_raw,
                    parsed_json=parsed,
                    prompt_tokens=last_prompt_tokens,
                    completion_tokens=last_completion_tokens,
                )

            last_error = err_msg or "검증 실패"
            if attempt < self.max_retries:
                messages.append({"role": "assistant", "content": resp.content})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"오류: {last_error}. "
                            f"반드시 다음 candidate_id 중 하나만 정확히 골라 JSON으로 다시 답하라: {valid_ids}"
                        ),
                    }
                )

        fallback_cand = heuristic_choice(candidates)
        return Decision(
            monster_id=monster_id,
            candidate_id=fallback_cand.candidate_id,
            reason=f"fallback({fallback_cand.kind}): {fallback_cand.summary_ko}",
            dialogue="어둠은 멈추지 않는다.",
            source="fallback",
            candidate_count=len(candidates),
            latency_ms=total_latency_ms,
            retries=self.max_retries,
            json_valid=last_json_valid,
            candidate_valid=last_cand_valid,
            fallback_reason=last_error,
            model_name=self.model,
            adapter=self.adapter,
            prompt_summary=prompt_summary,
            raw_output=last_raw,
            parsed_json=last_parsed,
            prompt_tokens=last_prompt_tokens,
            completion_tokens=last_completion_tokens,
        )
