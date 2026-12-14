# Digital Twin 엔진

순수 파이썬 로직(I/O·난수·시간 없음). WebSocket 계층이 `Engine.apply` 를 호출합니다.

```python
from app.engine import Engine, RectGrid, load_static, replay
engine = Engine(load_static(), grid)                  # grid: GridMap (실제 지도가 오면 교체)
state, events = engine.new_game(heroes, monsters, mauler="ettin_1", search_tokens=[...])
state, events = engine.apply(state, {"type": "start_turn", "hero": "grisban_the_thirsty"})
assert replay(all_events).to_dict() == state.to_dict()     # 상태 = 이벤트의 합
```

- 오류는 `RuleError`(한국어 메시지), 입력 state 는 바뀌지 않습니다.
- 주사위·시험 결과는 모두 행동의 입력입니다. 좌표는 `[x, y]`.
- 규칙 수치는 `backend/data/static/*.json` 에서 읽습니다. 카드 효과는 [effects 스키마](../../../docs/effects-schema.md).
- 테스트: `cd backend && pytest` (pytest 필요, 엔진 자체는 표준 라이브러리만 사용).

## 파일

| 파일 | 역할 |
| --- | --- |
| state.py | GameState/Hero/Monster, 이벤트 리듀서, replay |
| engine.py | Engine: new_game, apply, surge_options, 승패 |
| effects.py | effects 레지스트리·검증·해석 |
| grid.py | GridMap 인터페이스, RectGrid(임시 사각형 지도, 시야선 포함) |
| static.py / quest.py | 정적 JSON 로더, 퀘스트 규칙 |

## 행동 (action)

영웅 턴 (`phase = hero_turn`)
| type | 입력 | 설명 |
| --- | --- | --- |
| start_turn | hero, tests? | 턴 시작(행동 2회). 질병·중독이면 `tests: {"poisoned": true/false}` 시험 결과 필요. 쓰러진 영웅은 일어서기만 |
| move | actor, path, new_action?, exit_map?, from_cell?, place?, rotate? | 이동 행동(속도만큼 이동 점수, 물 2). 이동 점수가 남아 있으면 다른 행동 뒤 이어서 이동. **거대 몬스터**는 from_cell(점유 칸 중 세기 시작할 칸)과 place(이동 후 몸통 좌상단 칸)가 필요 |
| play_overlord_card | card, target?, test?, attribute?, reshuffle? | 오버로드 카드(손에서) 단독 플레이. 창: 오버로드 턴 시작(첫 몬스터 활성화 전: 고통의 말·어두운 매력), 몬스터 활성화 중(질주·광분, target = 활성 몬스터). 같은 이름 카드는 같은 대상·같은 계기에 한 번만 (u1.txt L1706-1708) |
| use_search_card | hero, card, target?, condition? | 영웅이 가진 수색 카드 사용(생명력 포션·체력 포션·저주 인형). [행동] 카드는 행동 1회 소모, 체력 포션은 자기 턴 중 행동 없이. 쓴 카드는 뒤집어 보관 (u1.txt L1010-1012) |
| attribute_test | actor, attribute, dice | 능력치 시험: 회색+검정 주사위 1개씩, 방패 합 ≤ 능력치면 통과 (u1.txt L1652-1661; ko L904-915). 부하·두목 몬스터는 자동 실패 (L1671-1675) |
| equip / unequip | hero, item, unequip? | 장비 장착·해제 — 턴을 시작한 직후 행동 전(아이템 장착 단계)에만 (u1 L669-673, ko L330-333). 제한: 손 합계 2(한 손 1·양손 2), 갑옷 1, 기타 2 (u1 L1229-1237·L1249, ko L654-658) + 카드 글(투구 1개, 사슬갑옷의 룬 금지). 위반은 한국어 RuleError. 장착 장비는 `Hero.equipment`(직업 시작 장비 = id, 상점 카드 = 인스턴스 id `crossbow#1`). 수치는 기본값(`base_*`)에서 다시 계산해 이벤트에 담음 |
| gain_movement | actor, fatigue | [피로] N을 받고 이동 점수 +N (기력 한도, 행동 소모 없음) |
| attack | actor, target, weapon?, dice, defense, surges?, defense_use?, skill_id?, line_of_sight?, target_cell?, blast_defense? | 공격. target_cell = 거대 몬스터의 공격 대상 칸 선언, blast_defense = 폭발 피해자별 방어 주사위. 주사위는 `{damage, range, surge}` 또는 `{miss: true}` |
| rest / search / use_skill | hero, ... | 휴식(턴 끝 [피로] 회복), 수색 토큰 공개, [행동] 기술([피로]만 처리, 효과는 수동) |
| stand_up / revive | hero, dice, position? | 일어서기(턴 종료), 영웅 일으키기. 빨간 파워 주사위 2개 결과 `{damage, surge}` |
| discard_condition | actor | 기절을 [행동]으로 버림 |
| end_turn | hero | 턴 종료(휴식 회복, 이동불가 해제). 모든 영웅이 끝나면 오버로드 턴 |

오버로드 턴 (`overlord_turn`) — 어두운 매력 조종: `control_hero`(hero) → 그 영웅으로 `move`/`attack`(actor) → `end_control`(hero). 조종당하는 영웅은 몬스터처럼 행동 2회·공격 1회, **이동과 장착한 무기로 하는 기본 공격만** 할 수 있음(사용자 결정 2026-12-14). 그 밖의 행동(휴식·수색·기술·수색 카드·장착·[피로] 추가 이동·기절 버리기 등)은 한국어 RuleError. 공격 입력 중 `skill_id`·`item_card`·`search_cards`·`overlord_cards`·`defense_use`·`item_uses` 는 불가, 직업 기술의 [서지]와 `[서지]: [피로] 1 회복` 도 불가. 무기 자신의 [서지] 능력은 공격의 일부로 보고 허용(선택). 장착한 무기가 있으면 `weapon` 필수(맨손은 무기가 없을 때만). 대상 = 영웅(자기 자신 포함). 무작위 선택 도우미 `app/controller.py RandomController(engine, seed)`(`play(state, hero)` → 최종 상태·이벤트·쓴 입력 목록)도 같은 제한을 따름.

오버로드 턴 (`overlord_turn`): `activate_monster`(monster, tests?; 무리 단위로 모두 활성화), `move`/`attack`/`discard_condition`(actor=몬스터, 몬스터는 공격 1회·행동 2회), `end_activation`, `end_overlord_turn`(reinforcement? → 다음 라운드).
부하/두목 몬스터의 질병·중독 시험은 자동 실패, 부관은 시험 결과를 입력합니다.

## 거대 몬스터 (에틴 2x2)

- `monsters.json` 의 `size: "large"`, `footprint: [가로, 세로]`. 에틴만 [2,2] (사용자 확인 2026-12-14). `footprint` 가 null 이면 크기 원문 없음 → 1칸 처리(애매).
- 상태: `Monster.position` = 좌상단 칸, `Monster.cells` = 점유 칸 전부. 시작 배치(`new_game` 의 monsters[].position)와 지원군 position 도 좌상단 칸이며 모든 칸이 지도 안·빈 칸·지정 구역 안이어야 함.
- 이동·물·공격·폭발의 규칙 근거와 구현은 박스 `firstblood_map_check.md` 의 "거대 몬스터" 표 (u1.txt L1743-1754, L1694-1703, L2023-2026, L1263-1270, L1431-1437 / ko_rules L984-990, L926-942, L1103-1105, L672-678).

## 카드 (오버로드 기본 15장 · 수색 12장)

- 데이터: `overlord_cards.json`(10종·15장), `search_cards.json`(8종·12장). 사용자 사진 확인 2026-12-14. 카드 인스턴스 id = `<card_id>#<번호>`.
- 덱 순서는 **입력**: `new_game(..., overlord_deck=[...], search_deck=[...])` (맨 위가 첫 장, 전체 순열이어야 함. None 이면 그 기능 꺼짐). 섞기는 `app/decks.py`(seed)에서 하고 엔진은 난수 없음. 덱이 비면 `reshuffle`(버림 더미 전체의 순서) 입력 필요 (u1.txt L1763-1765).
- 준비: 기본 15장을 섞고 영웅 수만큼 뽑음 (u1 L526-529, ko L226-237). 오버로드 턴 시작에 1장 (u1 L815-822, ko L937-941). **영웅이 쓰러질 때 뽑기는 선택**(영어 룰북 'may' u1 L1565-1566를 따름; 한글 ko L872 는 필수처럼 읽히나 쓰지 않음): 행동 입력 `ko_draw`(true/false) > `Engine(ko_draw_policy=훅)` > 둘 다 없으면 안 뽑음. 결정은 `overlord_ko_draw_decided` 이벤트로 남아 재생이 같음. 훅 모양과 자리표시 휴리스틱(손 5장 미만이고 덱에 카드가 있으면 뽑음 — 임시, 규칙 근거 없음)은 `app/policy.py`. 손 제한 없음 (u1 L1763, ko L959).
- 카드 창은 새 trigger: overlord_start_of_turn, overlord_activate_monster, overlord_after_roll, overlord_after_attack_roll, hero_enters_empty_space, hero_opens_door_or_searches / 수색: own_turn, after_attack, after_defense_roll, on_draw. 공격 중 창은 attack 입력의 `overlord_cards`·`search_cards`·`item_card`, 이동은 `move.traps`, 수색은 `search.trap` 으로 받음.
- 수색: 토큰 인접 또는 같은 칸에서 `search` → 수색 덱 맨 위 카드를 영웅이 가짐 (u1 L1003-1012, ko L532-541). 고유(unique) 토큰은 카드 없음. 아무것도 없다·보물 상자는 뽑으면 바로 버림.
- 상점(1막) 카드: `shop_cards_act1.json`(18종·20장, 사용자 사진 확인 2026-12-14). 장비 칸 이름은 한 손·양손·갑옷·기타(사용자 결정 2026-12-14: 이전 이름 '장신구' 폐기 — 이 칸 카드가 모두 장신구는 아님. 카드 종류 표기 '장신구'는 그대로). `new_game(..., shop_deck=[...])` 은 20장 중 중복 없는 부분 집합(맨 앞이 맨 위). 수색 카드 보물 상자는 뽑으면 바로 버리고 상점 덱 맨 위 카드를 영웅의 `shop_cards` 에 둠(무작위 = 입력 덱 순서; `app/decks.py` `shop_deck(static, seed)`). 상점 덱을 안 주면 `shop_card_unsupported`, 덱이 비면 `shop_deck_empty` 이벤트(규칙 원문 없음, 애매).
- **장비 적용 범위**: 구현 = 장착 제한·장착 단계, 최대 [체력]/[피로] 보너스(가죽 갑옷·힘의 반지), 갑옷 방어 주사위([갈색]/[회색]), 사슬갑옷 속도 4 제한·룬 금지, 투구 1개 제한, 무기 주사위·사거리·뻗기·관통·[서지] 능력(공격 시 `weapon` = 장비 id), 전갈 투구 원거리 +1 사거리, 마나 운용(`attack.item_uses`)·강철 브로드소드 재굴림(`item_uses`), 철제 방패(`defense_use`)·무거운 망토 [서지] 취소(`defense_use`), 행운의 부적(자질시험 다시 굴림), 느릅나무 대궁 시야, 석궁 [서지] 대상 이동, 마법 지팡이 [서지] 범위 피해. **아직 없는 것**: 장비 구입·교환·골드.
- **행운의 부적**: 입력 `lucky_charm`. `attribute_test` 행동과 오버로드 카드 시험(`play_overlord_card`)은 `lucky_charm: {item, dice}`, 턴 시작 상태 시험(`start_turn`)은 `lucky_charm: {condition, item, dice}`, 이동 중 함정 시험은 `traps[].lucky_charm`, 수색 함정(독 화살)은 `trap.lucky_charm`. 처음 결과도 주사위(회색+검정)로 넣어야 하고, 새 결과 `dice` 2개를 반드시 따름. 부적은 눕혀지고(`item_exhausted`) 장착돼 있어야 함. 영웅만.
- **느릅나무 대궁**: 이 무기로 공격할 때 공격자 칸에 인접한 말이 있는 칸은 시야를 막지 않음. '인접'의 기준(공격자/대상)이 카드 글에 없어 공격자로 봄 — 애매. 입력 `line_of_sight` 를 주면 그 값을 그대로 씀.
- **석궁 [서지]** (`+1[체력] 그리고 대상을 1 칸 움직인다`): 공격 입력 `push_to: [x, y]` — 대상에 인접한 빈 칸(지도 안, 장애물 아님, 다른 말 없음). 누가 고르는지는 카드 글에 없어 공격자가 고르는 것으로 함(애매). 대상이 쓰러지면 옮기지 않음. 거대 몬스터(여러 칸)는 옮기는 규칙이 없어 거부(애매). 이벤트 `figure_pushed`.
- **마법 지팡이 [서지]** (`대상의 3 칸 이내에 있는 다른 몬스터에게 1[체력]`): 공격 입력 `splash_target` = 공격 대상이 아닌 몬스터, 대상과의 거리 3 이하(체비쇼프, 거대 몬스터는 점유 칸 기준 최소 거리). 시야 불필요(칸 수로 정하는 능력, u1 L1379-1380, ko L749-750). 방어 주사위 없음(공격이 아닌 능력 피해, u1 L1427-1429, ko L798-800). 이벤트 `splash_damage`. 원래 대상이 쓰러져도 적용(애매).
- 광분: 몬스터의 공격 행동 1회 제한(u1 L1112-1113)과 별개로 공격 행동을 정확히 1회 더 줌(일반 공격 1 + 추가 1, 사용자 결정). 일반 행동이 남아 있지 않아도 추가 공격은 가능, 세 번째 공격은 불가.
- 파워 포션(재굴림 범위): 공격 주사위(파워 주사위 포함)만. 근거 u1 L1324-1329(모든 공격·방어 주사위를 굴린 뒤 재굴림 능력을 쓰며, 방어 주사위를 가리키는 카드만 방어 주사위에 적용), ko L712-717. 철제 방패의 방어 주사위 재굴림은 공격을 방어할 때만(능력치 시험에는 못 씀).
- 카드 TODO(애매): 문 열기(독 화살은 수색에서만), 수색 카드 교환, 수색 아이템의 장비 칸, 수색 덱 소진, 오버로드 덱·버림 더미 모두 빔(`overlord_draw_failed`), 고통의 말 환산 피해 재발동, 함정이 영웅을 쓰러뜨렸을 때 수색 중단.

## 구현 범위와 TODO

구현: 턴 순서, 이동(대각선, 아군 통과, 물), 추가 이동, 공격(사거리·시야선·[서지] 선택·관통·방어·방패·상태 부여), 쓰러짐·일어서기·일으키기,
질병·중독·이동불가·기절, 몬스터 활성화, 탈출 카운터·지원군·마울러·승패(첫 피).

TODO(마크): 문 열기/닫기, 영웅 필살기·영웅 능력, 사역마(되살아난 자), 카드 쪽 TODO(위 "카드" 절),
구덩이·용암 지형, 부관 능력, 던지기·밀치기·난 아냐!, 영웅 전원 쓰러짐 판정(원문 없음), 가득 찬 구역의 지원군 '가까운 빈 칸' 자동 선택,
거대 몬스터의 출구 탈출·구덩이/용암 지형(지도에 없음), 폭발 피해자의 방어 장비.

## 주사위 입력

- 눈 선택: `{"die": "blue", "face": 3}` (face 1~6). `backend/data/static/dice.json` 에서 값으로 바꿉니다. 고른 주사위 색의 구성(개수 포함)이 무기·몬스터의 공격 주사위, 대상의 방어 주사위, 일어서기/일으키기의 빨강 파워 주사위 2개와 같아야 합니다.
- 값 직접 입력(예비): `{"damage": 2, "range": 3, "surge": 1}`, `{"miss": true}`, 방어는 `{"shield": 1}` 또는 정수.
- 한 목록 안에서 두 방식을 섞을 수 없습니다.
- 파랑 1번 눈(X)은 공격 전체를 빗나가게 합니다 (u1.txt L1205-1206, L1311-1312).
