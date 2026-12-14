# effects 스키마 (카드·몬스터 능력)

카드 글(`text_ko`, `text_ko_card`)은 그대로 두고, 같은 객체에 `effects` 필드를 나란히 둡니다.
엔진은 `effects` 만 읽어 동작하므로 **새 카드 = 데이터 추가**가 목표입니다.
코드: `backend/app/engine/effects.py` (레지스트리·검증·해석), 검증기는 같은 레지스트리를 씁니다.

## 형식

```json
"effects": {
  "trigger": "on_surge",
  "cost": {"surge": 1, "fatigue": 0, "exhaust": false},
  "condition": null,
  "apply": [ {"type": "damage", "params": {"amount": 1}} ]
}
```

| 키 | 설명 |
| --- | --- |
| trigger | 언제 쓰나. 아래 표 |
| cost | 선택. `surge` 사용할 [서지] 개수(기본 1), `fatigue` 내야 하는 [피로](기력 한도 안에서만), `exhaust` 카드를 눕힘 |
| condition | 선택. 조건 문법(아래). 없으면 항상 |
| apply | 효과 목록. 각 항목은 `{type, params}` |

효과를 못 정한 카드는 `"effects": null` 과 `"effects_note": "이유(TODO)"` 를 함께 적습니다 (검증기가 이유 없는 null 을 막음).
한 객체에 능력이 여러 개면 `abilities[]` 안의 항목마다 `effects` 를 둡니다.

## trigger

| 값 | 엔진 처리 |
| --- | --- |
| on_surge | 공격 굴림의 [서지]를 플레이어가 골라 쓸 때 (`surges` 입력에 능력 id) |
| on_attack | 공격할 때마다 자동 적용 (condition 만족 시) |
| on_defend | 방어 굴림 뒤에 `defense_use` 로 선택, cost.exhaust 면 카드를 눕힘 |
| on_defeat_monster | 이 무기로 몬스터를 쓰러뜨린 뒤 자동 |
| passive | 항상 적용되는 플래그 (예: 뻗기) |
| action | [행동]. cost.fatigue 가 기술의 [피로] 비용과 같아야 함(검증기 확인) |
| overlord_start_of_turn, overlord_activate_monster, overlord_after_roll, overlord_after_attack_roll, hero_enters_empty_space, hero_opens_door_or_searches | 오버로드 카드 플레이 창 (overlord_cards.json). 시점 = 카드 글 |
| after_attack_roll | 영웅이 공격 주사위를 굴린 뒤 장비 사용 (상점 카드: 마나 운용, 강철 브로드소드) |
| own_turn, after_attack, after_defense_roll, on_draw | 수색 카드 사용 창 (search_cards.json). on_draw = 뽑자마자 |
| start_of_turn, end_of_turn | 예약됨(현재 상태 카드는 conditions.json 의 전용 처리로 구현) |

능력 id: 무기 `<장비id>#<번호>`, 기술 `<기술id>`, 몬스터 `<무리>.<등급>#<번호>`, 기본 제공 `recover_fatigue`
(남는 [서지] 1개 = [피로] 1 회복, 영웅만). `Engine.surge_options()` 가 선택지를 돌려줍니다.

## condition 문법

`target_adjacent`(bool), `weapon_type`, `weapon_trait`, `weapon_attack_type` 와 묶음 `{"any": [...]}`, `{"all": [...]}`.
예: 룬 지식 `{"any": [{"weapon_type": "rune"}, {"weapon_trait": "magic"}]}`.

## effect type (레지스트리)

| type | params | 설명 |
| --- | --- | --- |
| damage | amount | +N[체력] |
| range | amount | +N 사거리 |
| pierce | amount | 관통 N (방어 결과 N개 무시, 여러 개는 합산) |
| apply_condition | condition, [target] | 기절·중독 등 부여. 방어 후 피해가 1 이상일 때만 |
| heal | amount, [target] | [체력] N 회복 (대상 self) |
| suffer_fatigue | amount, [target] | [피로] N 받음 (기력 초과분은 피해) |
| recover_fatigue | amount, [target] | [피로] N 회복 |
| defense_bonus | amount | 방어 결과에 N[방어] 추가 (나무 방패) |
| reach | - | 뻗기: 근접이 2칸까지 |
| blast | - | 폭발: 대상 칸에 인접한 모든 말(아군 포함)이 같은 공격 결과를 받고 방어는 따로 굴림, 한 말은 한 번만 (u1.txt L1431-1437). 입력 blast_defense. 공격자 자신은 제외(애매) |
| attack | weapon_attack_type, [bonus_damage] | [행동]으로 해당 무기 공격 (분노) |
| extra_action | kind(move/attack) | 이번 활성화에 추가 행동 1회 (질주·광분) |
| reroll | count, pool, [chosen_by] | 주사위 다시 굴림 (입력으로 새 결과) |
| add_surge / grant_surge | amount / effects, cost | 굴림 결과에 [서지] 더함 / 카드가 [서지] 능력을 부여 |
| attribute_test | attributes, chosen_by, on_pass[], on_fail[] | 능력치 시험 (회색+검정, 방패 ≤ 능력치 통과) 뒤 분기 |
| draw_overlord_card | count | 오버로드 카드 뽑기 |
| suffer_damage / lose_movement / end_move_action / fatigue_on_damage / control_hero | 각 카드 전용 | 구덩이·올가미 함정, 고통의 말, 어두운 매력 |
| recover_all_health / recover_all_fatigue / remove_condition | target, count | 생명력 포션·체력 포션·저주 인형 |
| item_attack | attack_type, dice, surge_effects | 화염병: 아이템으로 하는 공격 |
| discard / draw_shop_card | supported | 카드 버림 / 상점 카드 뽑기 |
| stat_bonus | stat(max_health/stamina), amount | 장착 중 최대 [체력]/[피로] +N (가죽 갑옷, 힘의 반지) — 엔진 구현(장착 시 수치 재계산) |
| speed_cap / forbid_equip / equip_limit / cancel_surge | value / type / trait,max / amount | 사슬갑옷 속도 4·룬 금지, 투구 1개 제한, 무거운 망토 서지 취소 — 엔진 구현(장착 제한·방어 시) |
| one_of | options: [[효과...], [효과...]] | 선택지 중 하나 (철제 방패: 다시 굴림 또는 +1[방어]) — defense_use 의 choice 로 고름 |
| reroll_attribute_test | — | 자질시험 다시 굴림 (행운의 부적, trigger after_attribute_test, cost.exhaust) |
| ignore_adjacent_los_block | — | 공격자에게 인접한 말은 이 무기 공격의 시야를 막지 않음 (느릅나무 대궁) |
| move_target | spaces | 공격 대상을 N칸 옮김, 칸은 입력 push_to (석궁 [서지]) |
| damage_near_target | amount, within, who? | 대상의 within 칸 이내 다른 몬스터에게 피해, 대상은 입력 splash_target (마법 지팡이 [서지]) |
| custom | todo, text_ko | 아직 자동 처리 안 함. 원문 보존, 공격 기록의 `manual` 로 남음 |

## 새 효과 종류 추가

```python
from app.engine import effect_type

@effect_type("modify_defense_dice", ("amount",), doc="방어 주사위 추가")
def _(ctx, params):          # ctx: AttackCtx
    ctx.defense_bonus += params["amount"]
```

등록하면 JSON 검증기가 바로 이 type 을 인정합니다. 공격 결과에 필요한 새 값은 `AttackCtx` 에 필드를 추가하세요.

## 아직 없는 것 (TODO)

`relocate`(에틴 던지기·스프릭 밀치기 같은 강제 이동), 사역마 소환, 반응형 트리거(on_attacked 등).
현재는 `custom` 으로 원문을 보존하고 `null` 인 곳엔 `effects_note` 가 있습니다.
퀘스트 규칙(지원군, 탈출 카운터, 마울러 체력, 승리 조건)은 `quests/first_blood.json` 의 전용 필드이며 `QuestRules` 가 읽습니다.

비용 키 `flip` (bool): 수색 카드를 사용하며 뒤집어 보관 (u1.txt L1010-1012).
