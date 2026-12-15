#!/usr/bin/env python3
"""PoC-6: 엔진 기반 오버로드 LoRA 합성 데이터 생성기 + 자동 검증.

First Blood 87칸 실제 지도에서 다양한 시드·국면을 엔진으로 생성하고,
각 몬스터 활성화 시점의 합법 후보(압축 텍스트 프롬프트)와
휴리스틱 최적 선택 + 자연스러운 한국어 대사/이유 쌍을 만든다.

v2 변경 (이유와 판정 기준은 finetune/EXPERIMENT_LOG.md 참조):
- train 1,200 / valid 200 / test 200건으로 확대
- 선택 종류별 목표 비율(KIND_QUOTAS)을 정하고, 부족한 종류가 정답이 되는
  국면(출구 질주/접근/포위)을 의도적으로 생성해 분포를 맞춤
- 한 상태에서 모든 몬스터 활성화를 샘플링해 에틴(마울러) 샘플도 포함
- 대사 풀 종류당 10개 이상, 이유 표현 다양화 (암기·반복 루프 방지)
- 출력 필드 순서 candidate_id -> dialogue -> reason
  (이유 생성이 무너져도 대사는 먼저 확정되게)

- train / valid / test 는 서로 다른 시드 범위에서 생성해 상태 중복이 없다.
- 모든 샘플은 엔진 dry-run 및 JSON/대사 품질(숫자·한자·메타 용어 금지) 자동 검증을 통과한 것만 저장한다.

사용:
    python3 finetune/generate/make_dataset.py [--train 1200] [--valid 200] [--test 200]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.engine import Engine, QuestMap, RuleError, load_static  # noqa: E402
from app.overlord import (  # noqa: E402
    build_system_prompt,
    compact_decision_prompt,
    execute_candidate,
    generate_candidates,
    heuristic_choice,
    next_monster_to_activate,
)

HERO_POOL = [
    ("grisban_the_thirsty", "berserker"),
    ("jain_fairwood", "wildlander"),
    ("avric_albright", "disciple"),
    ("leoric_of_the_book", "runemaster"),
    ("syndrael", "knight"),
    ("tomble_burrowell", "thief"),
    ("widow_tarha", "necromancer"),
    ("ashrian", "spiritspeaker"),
]

# 대사 금지 패턴: 아라비아 숫자, 한자(CJK), 게임 메타 용어
_DIGIT_RE = re.compile(r"[0-9]")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_BANNED_META = ("토큰", "좌표", "게임", "주사위", "라운드", "턴", "칸", "마우스")

DIALOGUES = {
    "escape_matchpoint": [
        "이제 끝이다! 마지막 부하가 출구를 넘어 어둠의 승리를 완성한다!",
        "막아보려 해도 이미 늦었다. 승리는 나의 것이다!",
        "너희의 발버둥도 여기까지다. 어둠의 계획이 마침내 이루어졌다!",
    ],
    "escape": [
        "멍청한 영웅들아, 내 부하가 빠져나가는 꼴을 그저 지켜보아라!",
        "출구는 열려 있다. 한 걸음씩 어둠의 승리가 가까워지는구나.",
        "너희가 허둥대는 사이 내 고블린은 이미 어둠 속으로 사라졌다!",
        "어리석기는! 한 놈도 막지 못하면서 무슨 영웅 행세냐!",
    ],
    "attack_low_hp": [
        "비틀거리는 꼴이 참으로 가련하구나. 지금 끝장을 내주마!",
        "숨이 턱끝까지 차올랐군. 마지막 일격을 받아라!",
        "약해진 먹잇감을 놓칠 내가 아니다. 무릎을 꿇어라!",
        "그 상처로 얼마나 더 버틸 수 있을까? 어둠 속으로 쓰러져라!",
    ],
    "attack_mauler": [
        "마울러의 거대한 철퇴 앞에서 산산조각이 나거라!",
        "내 가장 강력한 괴물이 너희를 짓밟아 줄 것이다!",
        "감히 마울러 앞에 서다니, 그 대가를 피로 치르거라!",
    ],
    "attack_ranged": [
        "어둠 속에서 날아드는 화살을 피할 수 있을 것 같으냐!",
        "멀리서 숨어 봐야 소용없다. 고블린의 화살이 네 심장을 겨눈다!",
        "화살비를 내려주마. 도망칠 곳은 어디에도 없다!",
        "내 궁수들의 시야에 들어온 순간 이미 늦었다!",
    ],
    "move_exit": [
        "서둘러라! 영웅들이 정신 차리기 전에 출구로 달려가라!",
        "막을 테면 막아 보아라. 내 부하들은 멈추지 않고 출구로 향한다!",
        "길은 열려 있다. 어둠의 전령이여, 출구를 향해 나아가라!",
        "한 걸음만 더 나아가면 너희의 패배가 굳어질 것이다!",
    ],
    "move_hero_mauler": [
        "마울러여, 저 오만한 영웅들을 향해 진격하라!",
        "도망쳐 봐야 소용없다. 거대한 그림자가 너희를 덮칠 것이다!",
        "땅이 울리는 소리가 들리느냐? 마울러가 너희를 쫓아간다!",
    ],
    "move_hero": [
        "사냥감을 포위하라! 숨 쉴 틈도 주지 마라!",
        "거리를 좁혀라. 곧 어둠의 칼날이 너희를 덮칠 것이다!",
        "어디로 숨든 찾아내어 끝장내 주겠다!",
    ],
    "discard_stun": [
        "고작 이런 방해로 내 부하를 묶어둘 수 있을 줄 알았느냐!",
        "정신을 차려라! 다시 일어나 저 영웅들에게 복수하라!",
        "잠시의 혼란은 끝났다. 이제 반격할 차례다!",
    ],
    "wait": [
        "서두를 필요는 없다. 어둠은 언제나 인내하는 자의 편이니.",
        "잠시 숨을 고르며 너희의 다음 실수를 기다려 주마.",
        "움직이지 않아도 너희의 파멸은 이미 정해져 있다.",
    ],
}


# v2: 대사 풀 확장 (종류당 총 10개 이상). 같은 문장 반복 암기를 막기 위함.
_EXTRA_DIALOGUES = {
    "escape_matchpoint": [
        "마지막 한 걸음이 너희의 운명을 결정짓는구나. 이미 늦었다!",
        "어둠의 계획이 완성되는 순간이다. 무릎 꿇고 지켜보아라!",
        "너희가 흘린 피와 땀이 모두 헛수고가 되었구나!",
        "승리의 문이 열렸다. 그 너머는 오직 나의 세상이다!",
        "끝이다, 영웅들아. 이 땅은 이제 어둠의 것이다!",
        "발버둥 칠수록 깊이 빠질 뿐이다. 패배를 받아들여라!",
        "내 부하의 마지막 발걸음이 너희의 희망을 짓밟았다!",
    ],
    "escape": [
        "붙잡을 수 있을 것 같으냐? 내 부하는 이미 그림자 속이다!",
        "허둥대는 모습이 우습구나. 출구는 너희 편이 아니다!",
        "한 놈이 빠져나갈 때마다 너희의 패배는 가까워진다!",
        "막아서려거든 몸으로 막아 보아라. 그럴 용기가 있다면!",
        "어둠은 언제나 빠져나갈 길을 알고 있지.",
        "너희의 눈앞에서 사라지는 기분이 어떠냐, 영웅들아!",
    ],
    "attack_low_hp": [
        "피 흘리는 모습이 참으로 아름답구나. 조금만 더 버텨 보아라!",
        "다리가 떨리는구나. 쓰러질 자리는 내가 정해 주마!",
        "약한 자부터 무너지는 법이지. 네 차례가 왔다!",
        "그 상처로 검을 들 수나 있겠느냐!",
        "숨소리가 거칠어졌군. 끝이 가까워졌다는 뜻이다!",
        "가련한 영웅이여, 어둠이 너를 거두어 가리라!",
    ],
    "attack_mauler": [
        "거대한 주먹 아래에서 너희의 용기도 부서질 것이다!",
        "마울러의 분노를 온몸으로 받아 보아라!",
        "뼈가 으스러지는 소리를 들려주마!",
        "감히 내 괴물에게 맞서다니, 어리석음의 대가를 치러라!",
        "땅이 갈라지는 일격 앞에서 누가 서 있을 수 있겠느냐!",
        "짓밟아라, 마울러여! 저 오만함을 땅에 묻어 버려라!",
        "너희의 방패도 저 힘 앞에서는 종잇장에 불과하다!",
    ],
    "attack_ranged": [
        "화살이 바람을 가르는 소리가 들리느냐!",
        "숨을 곳은 없다. 내 궁수들은 어둠 속에서도 명중한다!",
        "멀리 있을수록 안전할 줄 알았느냐, 어리석은 영웅아!",
        "궁수들이여, 저 오만한 자의 심장을 노려라!",
        "한 발 한 발이 너희의 희망을 꿰뚫을 것이다!",
        "도망치는 등짝만큼 맞히기 쉬운 표적도 없지!",
    ],
    "move_exit": [
        "출구를 향해 달려라! 영웅들의 손이 닿기 전에!",
        "멈추지 마라. 어둠의 승리가 저 문 너머에 있다!",
        "쫓아올 테면 쫓아와 보아라. 이미 늦었을 것이다!",
        "내 부하들의 발걸음은 너희의 패배를 향해 간다!",
        "길을 비켜라, 영웅들아. 막을 힘도 없으면서!",
        "한 걸음, 또 한 걸음. 출구가 점점 가까워지는구나!",
    ],
    "move_hero_mauler": [
        "거대한 그림자가 너희를 향해 다가간다. 느껴지느냐!",
        "마울러의 발소리가 너희의 심장을 울릴 것이다!",
        "도망칠 곳은 없다. 저 거구가 길을 막아설 테니!",
        "진격하라, 마울러여! 영웅들의 대열을 무너뜨려라!",
        "너희가 물러설수록 마울러는 더 가까이 다가간다!",
        "공포에 질린 얼굴이 참으로 보기 좋구나!",
        "저 거대한 몸집 앞에서 용기란 얼마나 하찮은 것인가!",
    ],
    "move_hero": [
        "사냥이 시작됐다. 내 부하들이 너희를 에워쌀 것이다!",
        "거리를 좁혀라! 영웅들에게 숨 쉴 틈을 주지 마라!",
        "어디로 달아나든 내 부하들의 눈을 피할 수 없다!",
        "포위망이 좁혀지는 소리가 들리느냐, 영웅들아!",
        "가까이, 더 가까이. 칼날이 닿을 거리까지 다가가라!",
        "너희의 뒤를 밟는 그림자를 보았느냐!",
        "물러설 곳 없는 사냥감이 가장 맛있는 법이지!",
    ],
    "discard_stun": [
        "고작 그런 수작으로 내 부하를 멈출 수 있을 줄 알았느냐!",
        "흔들린 정신을 가다듬어라. 복수는 이제부터다!",
        "잠시의 어지러움이 너희에게 준 마지막 기회였다!",
        "일어나라! 어둠의 병사는 쉽게 쓰러지지 않는다!",
        "너희의 방해 공작은 여기까지다. 이제 내 차례다!",
        "정신을 차린 부하의 분노가 너희를 향할 것이다!",
        "묶어둘 수 없는 것을 묶으려 하다니, 어리석구나!",
    ],
    "wait": [
        "어둠은 서두르지 않는다. 너희가 실수할 때까지 기다리마.",
        "지금은 숨을 고를 때다. 다음 일격은 더 무거울 테니.",
        "움직이지 않는 것도 전략이다. 너희는 모르겠지만.",
        "고요함 속에서 너희의 불안이 자라는 소리가 들린다.",
        "기다림 끝에 오는 패배가 가장 쓰린 법이지.",
        "내 부하는 자리를 지킨다. 너희가 먼저 무너질 테니.",
        "서두르는 자가 먼저 지치는 법이다, 영웅들아.",
    ],
}
for _key, _extra in _EXTRA_DIALOGUES.items():
    DIALOGUES[_key].extend(_extra)

# 선택 종류별 목표 비율. 합은 1.0.
# v1 분포(공격·이동 후 공격·탈출 편중)를 바로잡기 위한 목표치다.
KIND_QUOTAS = {
    "escape": 0.20,
    "attack": 0.25,
    "move_attack": 0.30,
    "move_exit": 0.05,
    "move_hero": 0.08,
    "discard_stun": 0.05,
    "wait": 0.02,
}

# 이유 표현 다양화: 같은 템플릿 반복이 반복 루프의 원인이었다.
# {name}=몬스터 이름, {target}=영웅 이름, {verb}=제자리에서/유리한 위치로 이동해
REASON_TEMPLATES = {
    "escape_matchpoint": [
        "{name}이(가) 출구로 탈출해 마지막 피로 토큰을 얻어 즉시 승리한다.",
        "탈출하면 피로 토큰이 다섯 개가 되어 오버로드가 바로 승리하므로 {name}을(를) 내보낸다.",
        "승리가 확정되는 탈출이라 다른 행동보다 우선한다.",
    ],
    "escape": [
        "{name}이(가) 출구로 탈출해 오버로드 피로 토큰을 확보한다.",
        "탈출로 피로 토큰을 쌓는 것이 승리 조건에 가장 직접 닿는다.",
        "{name}을(를) 내보내 토큰을 얻고 남은 몬스터로 압박을 이어간다.",
        "영웅이 막기 전에 탈출해 토큰 우위를 굳힌다.",
    ],
    "attack_low_hp": [
        "남은 체력이 적은 {target}을(를) {verb} 집중 공격해 쓰러뜨린다.",
        "체력이 얼마 남지 않은 {target}을(를) 노리면 쓰러뜨릴 가능성이 가장 높다.",
        "약해진 {target}부터 제거해 영웅 쪽 행동 수를 줄인다.",
        "{target}의 남은 체력이 적어 이번 공격으로 마무리할 수 있다.",
    ],
    "attack_mauler": [
        "마울러가 {verb} {target}에게 강력한 근접 압박을 가한다.",
        "마울러의 높은 공격력으로 {target}에게 큰 피해를 노린다.",
        "마울러를 {target}에게 붙여 영웅이 물러설 수밖에 없게 만든다.",
    ],
    "attack_ranged": [
        "{name}이(가) {verb} {target}을(를) 원거리 공격해 압박한다.",
        "사거리 안의 {target}을(를) 공격해 체력을 깎는 것이 가장 이득이다.",
        "{name}의 원거리 공격으로 {target}을(를) 견제하며 탈출로를 지킨다.",
        "안전한 거리에서 {target}을(를) 공격할 수 있어 무리할 필요가 없다.",
    ],
    "move_exit": [
        "{name}이(가) 다음 탈출을 위해 출구 방향으로 최대한 전진한다.",
        "지금은 탈출할 수 없으니 출구에 최대한 가까이 붙어 다음 기회를 노린다.",
        "영웅이 막기 전에 출구 쪽으로 거리를 줄여 둔다.",
        "공격보다 출구 접근이 승리 조건에 더 가깝다.",
    ],
    "move_hero_mauler": [
        "마울러가 {target} 쪽으로 접근해 다음 턴 근접 공격 거리를 확보한다.",
        "마울러를 {target} 가까이 보내 영웅의 이동을 압박한다.",
        "지금은 닿지 않으니 마울러를 전진시켜 다음 공격을 준비한다.",
    ],
    "move_hero": [
        "{name}이(가) {target} 쪽으로 이동해 공격 각을 만든다.",
        "사거리가 닿지 않아 {target} 쪽으로 거리를 좁힌다.",
        "{target}을(를) 압박할 위치로 이동해 다음 행동을 준비한다.",
        "영웅 쪽으로 붙어 탈출로를 지키는 동시에 공격 기회를 노린다.",
    ],
    "discard_stun": [
        "기절 상태인 {name}이(가) 먼저 기절을 해제해 다음 행동을 준비한다.",
        "기절을 풀지 않으면 다음 활성화도 버리므로 지금 해제한다.",
        "다른 이득 행동이 없어 기절 해제부터 한다.",
    ],
    "wait": [
        "유리한 행동이 없어 {name}의 활성화를 마친다.",
        "이동해도 공격해도 이득이 없어 자리를 지킨다.",
        "무리하게 움직이면 더 나빠지므로 이번 활성화는 넘긴다.",
    ],
}


def _dialogue_key(state, monster, cand, target_hp: int) -> str:
    """선택 종류와 국면으로 대사/이유 풀 키를 정한다."""
    kind = cand.kind
    if kind == "escape":
        return "escape_matchpoint" if state.overlord_fatigue_tokens >= 4 else "escape"
    if kind in ("attack", "move_attack"):
        if target_hp <= 4:
            return "attack_low_hp"
        return "attack_mauler" if monster.is_mauler else "attack_ranged"
    if kind == "move_hero":
        return "move_hero_mauler" if monster.is_mauler else "move_hero"
    return kind  # move_exit / discard_stun / wait


def _make_reason_and_dialogue(state, monster_id: str, cand, rng: random.Random) -> tuple[str, str]:
    monster = state.monsters[monster_id]
    target = state.heroes.get(cand.target_id) if cand.target_id else None
    target_name = target.name if target else "영웅"
    target_hp = (target.max_health - target.damage) if target else 99
    verb = "제자리에서" if cand.kind == "attack" else "유리한 위치로 이동해"

    key = _dialogue_key(state, monster, cand, target_hp)
    dialogue = rng.choice(DIALOGUES[key])
    reason = rng.choice(REASON_TEMPLATES[key]).format(
        name=monster.name, target=target_name, verb=verb
    )
    return reason, dialogue


def _validate_dialogue(dialogue: str) -> None:
    if not dialogue.strip():
        raise ValueError("빈 대사")
    if _DIGIT_RE.search(dialogue):
        raise ValueError(f"대사에 숫자 포함: {dialogue}")
    if _CJK_RE.search(dialogue):
        raise ValueError(f"대사에 한자 포함: {dialogue}")
    for word in _BANNED_META:
        if word in dialogue:
            raise ValueError(f"대사에 메타 용어 '{word}' 포함: {dialogue}")


def _cheb(a, b) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def _bfs_distances(qmap: QuestMap, sources) -> dict:
    """passable 칸 기준 최단 거리 (대각선 이동 포함, 비용 1 가정)."""
    from collections import deque

    dist = {tuple(s): 0 for s in sources}
    queue = deque(dist)
    while queue:
        cur = queue.popleft()
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx == dy == 0:
                    continue
                nxt = (cur[0] + dx, cur[1] + dy)
                if nxt in dist or not qmap.passable(nxt):
                    continue
                dist[nxt] = dist[cur] + 1
                queue.append(nxt)
    return dist


def _apply_targeted_mode(state, qmap: QuestMap, rng: random.Random, mode: str) -> None:
    """부족한 선택 종류가 휴리스틱 정답이 되는 국면을 의도적으로 만든다.

    거리 판단은 직선 거리가 아니라 지도 BFS 거리로 한다.
    고블린 속도는 5, 활성화당 이동 행동 2회라 탈출 가능 거리는 약 10이다.

    - exit_run: 영웅은 출구 근처, 고블린은 출구에서 멀고 영웅과도 멀다
      -> 탈출·공격 후보가 없어 move_exit가 정답이 된다.
    - approach: 몬스터가 영웅과 멀리 떨어짐
      -> move_hero(특히 마울러 접근)가 정답이 된다.
    - boxed: 두목 고블린을 구석에 두고 이웃 칸을 쓰러진 영웅으로 막음
      (영웅 칸은 통과 불가, 쓰러진 영웅은 공격 대상이 아님) -> wait가 정답이 된다.
    - boxed_stun: 두목 고블린 기절 -> discard_stun이 정답이 된다.
    """
    entrance = sorted(qmap.region("entrance"))
    all_cells = sorted(c for c in qmap.cells if qmap.passable(c))
    exits = sorted(qmap.exit_cells)
    exit_dist = _bfs_distances(qmap, exits)
    heroes = list(state.heroes.values())
    goblins = [m for m in state.monsters.values() if m.group == "goblin_archer"]
    master = next((m for m in goblins if m.rank == "master"), goblins[0])
    ettin = state.monsters["ettin_1"]

    def set_heroes(cells):
        cells = list(cells)
        rng.shuffle(cells)
        for i, h in enumerate(heroes):
            h.position = cells[i % len(cells)]
            h.knocked_out = False
        return [h.position for h in heroes]

    def place(monsters, pool, occupied):
        pool = [c for c in pool if c not in occupied]
        rng.shuffle(pool)
        for m in monsters:
            if not pool:
                break
            pos = pool.pop()
            m.position = pos
            m.cells = [pos]
            occupied.add(pos)
        return occupied

    if mode == "exit_run":
        hero_cells = set_heroes([c for c in all_cells if exit_dist.get(c, 99) <= 5])
        hero_dist = _bfs_distances(qmap, hero_cells)
        occupied = set(hero_cells) | set(ettin.cells)
        pool = [
            c for c in all_cells
            if exit_dist.get(c, 0) >= 13 and hero_dist.get(c, 0) >= 9
        ]
        place(goblins, pool or all_cells, occupied)
    elif mode == "approach":
        hero_cells = set_heroes(entrance)
        hero_dist = _bfs_distances(qmap, hero_cells)
        valid_2x2 = [
            (x, y) for (x, y) in all_cells
            if all(qmap.passable((x + dx, y + dy)) for dx in (0, 1) for dy in (0, 1))
            and min(hero_dist.get((x + dx, y + dy), 0) for dx in (0, 1) for dy in (0, 1)) >= 7
        ]
        if valid_2x2:
            e_pos = rng.choice(valid_2x2)
            ettin.position = e_pos
            ettin.cells = [(e_pos[0] + dx, e_pos[1] + dy) for dy in (0, 1) for dx in (0, 1)]
        occupied = set(hero_cells) | set(ettin.cells)
        pool = [
            c for c in all_cells
            if hero_dist.get(c, 0) >= 9 and exit_dist.get(c, 0) >= 13
        ]
        place(goblins, pool or all_cells, occupied)
    elif mode == "boxed_stun":
        hero_cells = set_heroes(entrance)
        if "stunned" not in master.conditions:
            master.conditions.append("stunned")
        occupied = set(hero_cells) | set(ettin.cells)
        place([m for m in goblins if m is not master], all_cells, occupied)
    else:  # boxed
        def neighbors(c):
            return [
                (c[0] + dx, c[1] + dy)
                for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                if (dx or dy) and qmap.passable((c[0] + dx, c[1] + dy))
            ]

        entrance_dist = _bfs_distances(qmap, entrance)
        corners = [
            c for c in all_cells
            if 1 <= len(neighbors(c)) <= len(heroes)
            and entrance_dist.get(c, 0) >= 6
            and c not in ettin.cells
        ]
        if not corners:
            set_heroes(entrance)
            return
        corner = rng.choice(corners)
        master.position = corner
        master.cells = [corner]
        # 이웃 칸을 쓰러진 영웅으로 막는다
        for h, cell in zip(heroes, neighbors(corner)):
            h.position = cell
            h.knocked_out = True
            h.damage = h.max_health
        for h in heroes[len(neighbors(corner)):]:
            h.position = entrance[0]
            h.knocked_out = False
        occupied = {corner} | set(ettin.cells) | {h.position for h in heroes}
        place([m for m in goblins if m is not master], all_cells, occupied)



def _make_random_overlord_state(rng: random.Random, static, qmap: QuestMap, mode: str | None = None):
    """엔진으로 합법 초기 게임을 만든 뒤, 다양한 중반 국면(위치·체력·토큰·기절)을 구성한다."""
    eng = Engine(static, qmap)
    n_heroes = 3
    chosen_heroes = rng.sample(HERO_POOL, n_heroes)
    entrance = sorted(qmap.region("entrance"))
    heroes = [
        {"hero_id": h, "class_id": c, "position": entrance[i]}
        for i, (h, c) in enumerate(chosen_heroes)
    ]

    wg = sorted(qmap.region("wild_garden"))
    fp = sorted(qmap.region("fire_pit"))
    mn_g, ms_g = static.group_limit("goblin_archer", n_heroes)
    gob_positions = rng.sample(wg, mn_g + ms_g)
    monsters = [
        {"group": "goblin_archer", "rank": "minion", "position": gob_positions[i]}
        for i in range(mn_g)
    ] + [
        {"group": "goblin_archer", "rank": "master", "position": gob_positions[mn_g + i]}
        for i in range(ms_g)
    ]
    monsters.append({"group": "ettin", "rank": "master", "position": (5, 0)})

    state, _ = eng.new_game(heroes, monsters, mauler="ettin_1")
    for hid, _ in chosen_heroes:
        state, _ = eng.apply(state, {"type": "start_turn", "hero": hid})
        state, _ = eng.apply(state, {"type": "end_turn", "hero": hid})

    if mode in ("exit_run", "approach", "boxed", "boxed_stun"):
        _apply_targeted_mode(state, qmap, rng, mode)
        state.overlord_fatigue_tokens = rng.randint(0, 4)
        state.round = rng.randint(1, 5)
        return eng, state

    # 다양한 국면 변형 (합법 칸에만 배치)
    all_cells = sorted(c for c in qmap.cells if qmap.passable(c))
    occupied_cells = set()

    # 에틴 위치(2x2): 50% 확률로 불구덩이~중앙 복도 이동
    if rng.random() < 0.55:
        valid_2x2 = [
            (x, y)
            for (x, y) in all_cells
            if all(qmap.passable((x + dx, y + dy)) for dx in (0, 1) for dy in (0, 1))
        ]
        e_pos = rng.choice(valid_2x2)
        ettin = state.monsters["ettin_1"]
        ettin.position = e_pos
        ettin.cells = [(e_pos[0] + dx, e_pos[1] + dy) for dy in (0, 1) for dx in (0, 1)]
        occupied_cells.update(ettin.cells)
    else:
        occupied_cells.update(state.monsters["ettin_1"].cells)

    # 영웅 재배치 및 체력·피로 변동
    free_cells = [c for c in all_cells if c not in occupied_cells]
    scenario_mode = rng.choice(["opening", "skirmish", "escape_race", "ettin_melee", "wounded"])
    for h in state.heroes.values():
        if scenario_mode == "ettin_melee":
            near_ettin = [
                c
                for c in free_cells
                if min(max(abs(c[0] - ec[0]), abs(c[1] - ec[1])) for ec in state.monsters["ettin_1"].cells)
                <= rng.choice([1, 2, 3])
            ]
            pos = rng.choice(near_ettin) if near_ettin else rng.choice(free_cells)
        elif scenario_mode != "opening":
            pos = rng.choice(free_cells)
        else:
            pos = h.position if h.position not in occupied_cells else rng.choice(free_cells)
        h.position = pos
        occupied_cells.add(pos)
        free_cells.remove(pos)
        if scenario_mode in ("wounded", "skirmish", "ettin_melee"):
            h.damage = rng.randint(0, max(0, h.max_health - 1))
            h.fatigue = rng.randint(0, h.stamina)

    # 고블린 재배치 (일부는 출구 근처/출구 위)
    exits = sorted(qmap.exit_cells)
    for m in list(state.monsters.values()):
        if m.group != "goblin_archer":
            continue
        if scenario_mode == "escape_race" and rng.random() < 0.45:
            cand_cells = [
                c for c in free_cells
                if min(max(abs(c[0] - e[0]), abs(c[1] - e[1])) for e in exits) <= 3
            ]
            pos = rng.choice(cand_cells) if cand_cells else rng.choice(free_cells)
        elif scenario_mode != "opening" and rng.random() < 0.65:
            pos = rng.choice(free_cells)
        else:
            pos = m.position if m.position not in occupied_cells else rng.choice(free_cells)
        m.position = pos
        m.cells = [pos]
        occupied_cells.add(pos)
        if pos in free_cells:
            free_cells.remove(pos)

    state.overlord_fatigue_tokens = rng.randint(0, 4)
    state.round = rng.randint(1, 5)

    # 12% 확률로 몬스터 1마리 기절 상태
    if rng.random() < 0.12:
        stun_target = rng.choice(list(state.monsters.values()))
        stun_target.conditions.append("stunned")

    return eng, state


def _quota_targets(target_count: int) -> dict[str, int]:
    targets = {k: int(round(target_count * r)) for k, r in KIND_QUOTAS.items()}
    # 반올림 오차는 가장 큰 종류에서 조정
    diff = target_count - sum(targets.values())
    targets["move_attack"] += diff
    return targets


def _pick_mode(rng: random.Random, remaining: Counter) -> str | None:
    """아직 부족한 종류를 만들 수 있는 국면 모드를 고른다."""
    total = sum(remaining.values())
    if total <= 0:
        return None
    # 부족 비율이 큰 종류를 우선 노린다
    kind = max(remaining, key=lambda k: remaining[k] / max(1, total) + rng.random() * 0.2)
    if kind == "move_exit":
        return "exit_run"
    if kind == "move_hero":
        return "approach"
    if kind == "wait":
        return "boxed"
    if kind == "discard_stun":
        return "boxed_stun"
    return None  # escape/attack/move_attack는 일반 국면에서 잘 나온다


def _generate_split(
    target_count: int,
    seed_start: int,
    static,
    qmap: QuestMap,
    seen_hashes: set[str],
) -> list[dict]:
    samples: list[dict] = []
    targets = _quota_targets(target_count)
    counts: Counter = Counter()
    seed = seed_start
    fixed_dice = lambda colors: [{"die": c, "face": 4} for c in colors]
    # 종류 목표를 못 채우는 경우를 대비한 시도 상한.
    # 일정 시도 후에는 남은 자리는 종류 무관하게 채우고 미달 종류를 출력해 알린다.
    # (마지막 몇 건의 희귀 종류를 쫓느라 생성이 몇 배로 느려지는 것을 막는다)
    max_attempts = target_count * 4
    fill_any_after = max(30, target_count // 2)
    attempts = 0

    while len(samples) < target_count and attempts < max_attempts:
        attempts += 1
        rng = random.Random(seed)
        seed += 1
        remaining = Counter({k: targets[k] - counts[k] for k in targets if counts[k] < targets[k]})
        mode = _pick_mode(rng, remaining) if attempts <= fill_any_after else None
        eng, state = _make_random_overlord_state(rng, static, qmap, mode=mode)
        system_prompt = build_system_prompt(eng)

        # 한 상태에서 모든 몬스터 활성화를 순서대로 샘플링한다 (에틴 포함).
        while len(samples) < target_count and state.phase == "overlord_turn":
            mid = next_monster_to_activate(eng, state)
            if mid is None:
                break
            try:
                cands = generate_candidates(eng, state, mid)
                picked = heuristic_choice(cands)
                next_state, _, _ = execute_candidate(eng, state, picked, dice_roller=fixed_dice)
            except RuleError:
                break

            quota_open = counts[picked.kind] < targets.get(picked.kind, 0)
            fill_any = attempts > fill_any_after
            if quota_open or fill_any:
                prompt_text = compact_decision_prompt(state, mid, cands)
                h = hashlib.sha256(prompt_text.encode("utf-8")).hexdigest()
                if h not in seen_hashes:
                    seen_hashes.add(h)
                    reason, dialogue = _make_reason_and_dialogue(state, mid, picked, rng)
                    _validate_dialogue(dialogue)
                    # 필드 순서: candidate_id -> dialogue -> reason
                    assistant_obj = {
                        "candidate_id": picked.candidate_id,
                        "dialogue": dialogue,
                        "reason": reason,
                    }
                    assistant_text = json.dumps(assistant_obj, ensure_ascii=False)
                    parsed = json.loads(assistant_text)
                    assert parsed["candidate_id"] in {c.candidate_id for c in cands}
                    samples.append(
                        {
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {
                                    "role": "user",
                                    "content": (
                                        "아래 상태와 합법 후보 중 최선의 하나를 골라 JSON으로 답하라.\n"
                                        f"{prompt_text}"
                                    ),
                                },
                                {"role": "assistant", "content": assistant_text},
                            ],
                            "meta": {
                                "seed": seed - 1,
                                "monster_id": mid,
                                "chosen_kind": picked.kind,
                                "candidate_count": len(cands),
                                "candidate_kinds": {c.candidate_id: c.kind for c in cands},
                                "state_hash": h[:12],
                            },
                        }
                    )
                    counts[picked.kind] += 1
            state = next_state

    if len(samples) < target_count:
        print(f"  [경고] 목표 {target_count}건 중 {len(samples)}건만 생성됨 (시도 상한 도달)")
    unfilled = {k: targets[k] - counts[k] for k in targets if counts[k] < targets[k]}
    if unfilled:
        print(f"  [경고] 종류 목표 미달: {unfilled}")
    return samples


def _write_jsonl(path: Path, rows: list[dict], include_meta: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            obj = r if include_meta else {"messages": r["messages"]}
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="PoC-6 오버로드 LoRA 합성 데이터 생성")
    parser.add_argument("--train", type=int, default=1200)
    parser.add_argument("--valid", type=int, default=200)
    parser.add_argument("--test", type=int, default=200)
    args = parser.parse_args()

    static = load_static()
    qmap = QuestMap.from_quest(static.quests["first_blood"])
    seen: set[str] = set()

    print("[PoC-6] 엔진 기반 합성 데이터 생성 시작...")
    train = _generate_split(args.train, seed_start=1000, static=static, qmap=qmap, seen_hashes=seen)
    valid = _generate_split(args.valid, seed_start=500000, static=static, qmap=qmap, seen_hashes=seen)
    test = _generate_split(args.test, seed_start=900000, static=static, qmap=qmap, seen_hashes=seen)

    out_dir = ROOT / "finetune" / "data"
    _write_jsonl(out_dir / "train.jsonl", train, include_meta=False)
    _write_jsonl(out_dir / "valid.jsonl", valid, include_meta=False)
    _write_jsonl(out_dir / "test.jsonl", test, include_meta=True)

    # 분포 출력
    for name, rows in [("train", train), ("valid", valid), ("test", test)]:
        counts: dict[str, int] = {}
        for r in rows:
            k = r["meta"]["chosen_kind"]
            counts[k] = counts.get(k, 0) + 1
        print(f"  {name:5s}: {len(rows)}건 | kind 분포={dict(sorted(counts.items()))}")

    # 중복 없음 최종 검증
    t_hashes = {r["meta"]["state_hash"] for r in train}
    v_hashes = {r["meta"]["state_hash"] for r in valid}
    e_hashes = {r["meta"]["state_hash"] for r in test}
    assert not (t_hashes & v_hashes)
    assert not (t_hashes & e_hashes)
    assert not (v_hashes & e_hashes)
    print(f"[PoC-6] 자동 검증 통과 (중복 0건). 저장 위치: {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
