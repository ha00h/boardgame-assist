"""AI 오버로드: 합법 행동 후보 생성, 턴 진행, LLM 선택기 (PoC-4)."""
from .candidates import (
    Candidate,
    compact_decision_prompt,
    decision_view,
    execute_candidate,
    generate_candidates,
    heuristic_choice,
    state_view,
)
from .llm import (
    BASE_SYSTEM_PROMPT,
    KapitsaClient,
    OllamaClient,
    OllamaOverlordSelector,
    OllamaResponse,
    build_decision_schema,
    build_system_prompt,
    make_overlord_selector,
)
from .turn import (
    CandidateSelector,
    Decision,
    HeuristicSelector,
    TurnResult,
    choose_reinforcement,
    next_monster_to_activate,
    run_overlord_turn,
)

__all__ = [
    "BASE_SYSTEM_PROMPT",
    "Candidate",
    "CandidateSelector",
    "Decision",
    "HeuristicSelector",
    "KapitsaClient",
    "OllamaClient",
    "OllamaOverlordSelector",
    "OllamaResponse",
    "TurnResult",
    "build_decision_schema",
    "build_system_prompt",
    "choose_reinforcement",
    "compact_decision_prompt",
    "decision_view",
    "execute_candidate",
    "generate_candidates",
    "heuristic_choice",
    "make_overlord_selector",
    "next_monster_to_activate",
    "run_overlord_turn",
    "state_view",
]
