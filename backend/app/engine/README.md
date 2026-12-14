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
| gain_movement | actor, fatigue | [피로] N을 받고 이동 점수 +N (기력 한도, 행동 소모 없음) |
| attack | actor, target, weapon?, dice, defense, surges?, defense_use?, skill_id?, line_of_sight?, target_cell?, blast_defense? | 공격. target_cell = 거대 몬스터의 공격 대상 칸 선언, blast_defense = 폭발 피해자별 방어 주사위. 주사위는 `{damage, range, surge}` 또는 `{miss: true}` |
| rest / search / use_skill | hero, ... | 휴식(턴 끝 [피로] 회복), 수색 토큰 공개, [행동] 기술([피로]만 처리, 효과는 수동) |
| stand_up / revive | hero, dice, position? | 일어서기(턴 종료), 영웅 일으키기. 빨간 파워 주사위 2개 결과 `{damage, surge}` |
| discard_condition | actor | 기절을 [행동]으로 버림 |
| end_turn | hero | 턴 종료(휴식 회복, 이동불가 해제). 모든 영웅이 끝나면 오버로드 턴 |

오버로드 턴 (`overlord_turn`): `activate_monster`(monster, tests?; 무리 단위로 모두 활성화), `move`/`attack`/`discard_condition`(actor=몬스터, 몬스터는 공격 1회·행동 2회), `end_activation`, `end_overlord_turn`(reinforcement? → 다음 라운드).
부하/두목 몬스터의 질병·중독 시험은 자동 실패, 부관은 시험 결과를 입력합니다.

## 거대 몬스터 (에틴 2x2)

- `monsters.json` 의 `size: "large"`, `footprint: [가로, 세로]`. 에틴만 [2,2] (사용자 확인 2026-12-14). `footprint` 가 null 이면 크기 원문 없음 → 1칸 처리(애매).
- 상태: `Monster.position` = 좌상단 칸, `Monster.cells` = 점유 칸 전부. 시작 배치(`new_game` 의 monsters[].position)와 지원군 position 도 좌상단 칸이며 모든 칸이 지도 안·빈 칸·지정 구역 안이어야 함.
- 이동·물·공격·폭발의 규칙 근거와 구현은 박스 `firstblood_map_check.md` 의 "거대 몬스터" 표 (u1.txt L1743-1754, L1694-1703, L2023-2026, L1263-1270, L1431-1437 / ko_rules L984-990, L926-942, L1103-1105, L672-678).

## 구현 범위와 TODO

구현: 턴 순서, 이동(대각선, 아군 통과, 물), 추가 이동, 공격(사거리·시야선·[서지] 선택·관통·방어·방패·상태 부여), 쓰러짐·일어서기·일으키기,
질병·중독·이동불가·기절, 몬스터 활성화, 탈출 카운터·지원군·마울러·승패(첫 피).

TODO(마크): 문 열기/닫기, 영웅 필살기·영웅 능력, 사역마(되살아난 자), 오버로드 카드(턴 시작·쓰러질 때 뽑기),
수색 카드, 구덩이·용암 지형, 부관 능력, 던지기·밀치기·난 아냐!, 영웅 전원 쓰러짐 판정(원문 없음), 가득 찬 구역의 지원군 '가까운 빈 칸' 자동 선택,
거대 몬스터의 출구 탈출·구덩이/용암 지형(지도에 없음), 폭발 피해자의 방어 장비.

## 주사위 입력

- 눈 선택: `{"die": "blue", "face": 3}` (face 1~6). `backend/data/static/dice.json` 에서 값으로 바꿉니다. 고른 주사위 색의 구성(개수 포함)이 무기·몬스터의 공격 주사위, 대상의 방어 주사위, 일어서기/일으키기의 빨강 파워 주사위 2개와 같아야 합니다.
- 값 직접 입력(예비): `{"damage": 2, "range": 3, "surge": 1}`, `{"miss": true}`, 방어는 `{"shield": 1}` 또는 정수.
- 한 목록 안에서 두 방식을 섞을 수 없습니다.
- 파랑 1번 눈(X)은 공격 전체를 빗나가게 합니다 (u1.txt L1205-1206, L1311-1312).
