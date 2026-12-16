# PROGRESS.md

진행 · 결정 · 다음 할 일을 기록합니다.

## 2026-12-11
- 프로젝트 폴더 구조 초안(STEP 4 문서 3절) 생성
- DB 스키마 초안 정리: `docker/mysql/init/schema.sql` 을 7개 테이블(game_sessions, session_heroes, session_monsters, game_events, rule_chunks, overlord_logs, notion_sync)로 작성. 고정 게임 데이터(영웅·몬스터·타일·카드 수치·좌표)는 `backend/data/static` JSON에 두고, DB에는 변하는 상태와 로그만 저장. DB 접속은 백엔드만 하고 LLM은 DB에 직접 접근하지 않음, MCP는 개발용 선택
- `.env.example` 에 `MYSQL_BIND_ADDRESS` 추가
- PoC-2 Qwen3.5-4B 구동 확인: Ollama 0.40.21(기존 설치) + qwen3.5:4b(MLX nvfp4, 4.0 GB, 기존에 받아져 있음). 스크립트 poc/poc2_ollama_qwen.py, 결과 poc/results/poc2_summary.md
  - thinking off: JSON 스키마 format 10/10 파싱·스키마 유효, format 없이 5/5 파싱·스키마 유효. 한국어 대사는 형식은 되지만 문장이 어색한 경우가 많음
  - thinking on: 대사 응답이 약 58초(2048토큰 상한)에서 본문 없이 끝남, 상한을 8192로 올려도 1/2만 완료(약 103초). 생성 속도는 약 35 tok/s로 off와 비슷 → 오버로드 호출은 think: false 권장
  - 메모리: 로드 시 Ollama footprint 약 4.0~4.8GB, 로드 상태 top 미사용 273M → 67M, 생성 중 memory_pressure 여유 최저 18%. 2차 Cam 판단은 1차 MVP 전체 구동 상태에서 재측정 필요
- (이전 메모) 다음 할 일: 개발 환경 세팅, Tailscale Docker MySQL 접속 확인 → PoC-5로 완료
- PoC-5 Docker MySQL over Tailscale: Windows PC에 mysql:8.4 컨테이너(boardgame-assist-mysql) 실행, init/schema.sql로 테이블 7개 생성 확인. Tailscale IP의 3307 포트에만 바인딩(3306은 기존 game-db 컨테이너가 사용 중이라 MYSQL_PORT=3307). Mac에서 접속·삽입/조회/삭제·한국어 FULLTEXT 모두 통과. 쿼리 지연 중앙값: SELECT 1 약 8 ms, INSERT+SELECT 한 쌍 약 34 ms, 접속 약 59 ms. 방화벽 변경 없음. 스크립트 poc/poc5_mysql_tailscale.py, 결과 poc/results/poc5_summary.md
  - SSH 세션에서 docker pull이 자격 증명 저장소 오류로 실패해, 프로젝트 폴더 안 임시 DOCKER_CONFIG로 mysql:8.4를 받음 (자세한 내용은 poc5_summary.md)
- 다음 할 일: PoC-1 엔진 JSON, PoC-3 RAG


## 2026-12-14
- `backend/data/static/heroes.json` 추가: 영웅 8명 고정 데이터. 출처는 실물 캐릭터 시트 사진(2026-12-14), 한글 용어는 실물 룰북 기준(PDF 번역본 용어는 별칭으로 기록)
- `backend/data/static/monsters.json` 추가: 1막 몬스터 3종(에틴, 고블린 궁수, 동굴 거미)과 부관 스프릭 고정 데이터, 퀘스트별 사용(첫 피, 뚱뚱한 고블린 접전 1·2). 출처는 실물 몬스터 카드 사진(2026-12-14). 자율 무리는 MVP 범위 밖으로 표시, 몬스터 특성 아이콘은 미확인이라 null
- `heroes.json`·`monsters.json` 용어를 프로젝트 용어집(2026-12-14 사용자 확정)으로 변경: 궁수, 힘·지력·정신력·감지력, 부관, 몬스터 무리, 무리 구성, 자율 무리, 직업, 기력, 피로, 방어, 영웅 필살기 등. 기존 번역 표기는 출처 줄 번호와 함께 aliases로 보존, 몬스터 능력 카드 원문은 text_ko_card에 보존
- `conditions.json`(상태 카드 4종: 질병, 중독, 이동불가, 기절/스턴)과 `classes.json`(8개 클래스 시작 장비·기술 완료: 전사 광전사·기사, 궁수 도적·와일드랜더, 치유사 디사이플·스피릿스피커, 마법사 강령술사·룬마스터) 추가. 화살표 아이콘 토큰을 [기술 사용]에서 [행동]으로 변경(사용자 결정 2026-12-14), 기절 aliases에 스턴 추가. 출처는 실물 카드 사진(2026-12-14)
- 첫 피(First Blood) 퀘스트 데이터 `backend/data/static/quests/first_blood.json` 초안 추가: 몬스터 무리(고블린 궁수·에틴), 배치 구역(야생 정원·불구덩이), 마울러(에틴 중 하나, 영웅당 체력 +2), 탈출 규칙(출구로 나가면 오버로드 피로 토큰 +1), 지원군(오버로드 턴 끝, 야생 정원), 승리 조건(마울러 패배 / 오버로드 피로 토큰 5개). 퀘스트북 줄 번호와 대조한 확인표는 박스의 `/workspace/heroes-static/firstblood_check.md`. **칸 격자(좌표)·지형·입구/출구 칸은 원문 텍스트에 없어 null** — 지도 사진 필요. 지도조각 코드·배치는 퀘스트북 그림을 육안으로 읽은 값이라 '애매'로 표시
- 카드 효과를 구조화하는 `effects` 필드 추가(`classes.json`, `monsters.json`): `{trigger, cost, condition, apply:[{type, params}]}`. 카드 글(text_ko, text_ko_card)은 그대로. 뜻이 분명한 것만 구조화하고 나머지는 `custom`(원문 보존) 또는 `null`+`effects_note`. 스키마·새 종류 추가 방법은 `docs/effects-schema.md`
- 엔진 뼈대 `backend/app/engine/` 추가(순수 로직, 난수 없음): GameState·이벤트 기반 재생(`replay`), 영웅 턴·오버로드 턴, 이동(속도·추가 이동·지형), 입력 주사위 기반 공격(사거리·시야선·[서지] 선택·관통·방어·상태 부여), 쓰러짐·일어서기·일으키기, 질병·중독·이동불가·기절, 첫 피 승패·지원군. 지도는 `GridMap` 으로 분리(임시 `RectGrid`). pytest 통과(`cd backend && pytest`). TODO 목록은 `backend/app/engine/README.md`
- 다음 할 일: 지도 사진으로 칸 격자 확인 → `GridMap` 구현, WebSocket 계층에서 `Engine.apply` 호출, 던지기·밀치기·속성 시험 효과 타입 추가
- `backend/data/static/dice.json` 추가: 주사위 6종(빨강·파랑·노랑·갈색·회색·검정) 눈 6개씩, 사용자 입력·확인 2026-12-14. 엔진은 공격·방어·일어서기/일으키기 주사위 입력을 눈 선택(`{"die": "blue", "face": 3}`)으로 받고 dice.json 으로 해석하며, 주사위 구성이 무기/몬스터/대상의 주사위와 다르면 한국어 오류를 냄. 값 직접 입력(`{damage, range, surge}` 등)도 계속 받음. 파랑 1번 눈 X 는 공격 전체 빗나감(u1.txt L1205-1206, L1311-1312). 검증기 `/workspace/heroes-static/validate_dice.py`, pytest 59개 통과
- 첫 피 지도 격자(87칸)를 `quests/first_blood.json` 의 `map` 에 넣음: 칸별 지도조각, 물 8칸, 출구 가장자리 칸, 입구 칸, 수색 마커 4개(min_heroes), 구역. 출처는 퀘스트북 지도 이미지·실물 지도 사진 판독(사용자 확인 전). 확인표는 박스 `/workspace/heroes-static/firstblood_map_check.md`. 엔진에 실제 지도 `QuestMap`(물 이동 점수 2, 지도 밖 칸은 시야 차단) 추가. 애매: 불구덩이/야생 정원에 끝조각 E1/E3 포함 여부, 화로·마차 그림
- 첫 피 지도 좌표 전체 사용자 확인(2026-12-14). 불구덩이 = 8A + E1(18칸), 야생 정원 = 26A + E3(12칸)로 구역을 합침(수색 토큰도 그 칸 위). 고블린 배치·지원군은 야생 정원, 에틴 배치는 불구덩이 구역을 씀
- 에틴은 2x2 거대 몬스터(사용자 확인 2026-12-14): `monsters.json` 에 `size: "large"`, `footprint: [2,2]` 추가. 고블린 궁수·동굴 거미·스프릭은 원문·카드에 크기 언급이 없어 null(엔진은 1칸 처리, 애매). 엔진에 거대 몬스터 추가: 점유 칸 전부 기록(`Monster.cells`), 배치 검증(모든 칸이 지도 안·빈 칸·구역 안), 이동은 점유 칸 하나(from_cell)를 한 칸짜리처럼 세고 끝(또는 잠시 멈춘) 칸을 포함하도록 place 로 몸통을 다시 놓음(방향 변경 가능, 지도 밖·장애물·다른 말과 겹치면 불가), 물은 지나간 칸만 이동 점수 2·놓는 칸은 점수 없음, 공격은 공격자·대상의 어느 점유 칸에서든 인접·거리·시야 계산하고 대상 칸 선언(target_cell), 폭발(blast) 효과는 한 말을 한 번만 맞힘. 근거 줄 번호(u1.txt L1743-1754, L1694-1703, L2023-2026, L1263-1270, L1431-1437 / ko_rules L984-990, L926-942, L1103-1105, L672-678)는 박스 `/workspace/heroes-static/firstblood_map_check.md`. 애매(원문 없음): 큰 몬스터의 사거리 기준 칸, 폭발에서 공격자 자신, 거대 몬스터 출구 탈출, 구덩이·용암(지도에 없음). pytest 91개 통과
- 오버로드 기본 카드 15장(10종)·수색 카드 12장(8종) 데이터 `overlord_cards.json`·`search_cards.json` 추가: 확인표를 사용자가 전부 확인(2026-12-14, 아이콘 판독 포함). 카드 글은 text_ko 에 아이콘 토큰 그대로, 효과는 `effects` 로 구조화(새 효과 종류 17개). 스턴 = 기절 상태(용어 `terms`)
- 엔진에 카드 기능 추가: 오버로드 덱(준비 때 영웅 수만큼, 턴 시작 1장, 영웅 쓰러질 때 1장 — u1 L526-529·L815-822·L1565-1566 / ko L226-237·L872·L937-941), 손 제한 없음·덱이 비면 버림 더미 재섞기 입력(u1 L1763-1765), 카드 플레이 시점·같은 이름 제한(u1 L1706-1709, ko L943-946), 함정 카드(올가미·구덩이·독 화살), 질주·광분(추가 행동), 어두운 행운·힘·치명적인 타격, 고통의 말, 어두운 매력; 수색(u1 L735-736·L1003-1012, ko L532-541)과 수색 카드(포션·화염병·액막이 부적·저주 인형); 능력치 시험 행동(회색+검정, 방패 ≤ 능력치, u1 L1652-1675, ko L904-915). 덱 순서·재섞기·주사위는 모두 입력이라 재생 결정적(섞기는 `app/decks.py` seed). 검증기 `validate_overlord_cards.py`·`validate_search_cards.py`, pytest 120개 통과
- 카드 애매/TODO: 어두운 매력 영웅 조종 미구현, 문 열기 미구현(독 화살은 수색만), 파워 포션의 방어 주사위 재굴림, 광분이 공격 1회 제한을 넘는지, 영웅 쓰러질 때 뽑기 필수(ko)/선택(u1), 수색 카드 교환·장비 칸, 수색 덱 소진, 오버로드 덱·버림 더미 모두 빔, 영어 카드 이름(name_en null)
- 1막 상점 카드 `shop_cards_act1.json` 추가(18종·20장, 사용자 사진 확인 2026-12-14 + 정정): 칸 이름 한 손·양손·갑옷·장신구('기타' = 장신구), 무거운 망토는 갑옷 칸(서지 1 취소), 가죽 갑옷 2장 75골드(방어 [갈색], 최대 [체력] +1), 사슬갑옷 150골드(방어 [회색], 룬 장착 불가, 속도 4 제한), 힘의 반지 150골드(장신구, 최대 [피로](stamina) +1 — 한글 카드 글은 '체력', 영문은 Stamina라 메모 보존). 영문 카드명은 null. 새 효과 종류: stat_bonus, speed_cap, forbid_equip, equip_limit, cancel_surge, one_of, 트리거 after_attack_roll. 근거: u1 L1208-1212·L1220-1249 / ko L636-658
- 수색 카드 보물 상자 연결: `new_game(shop_deck=...)` (20장 부분 집합, 입력 순서) → 상자를 뽑으면 버리고 상점 덱 맨 위 카드를 영웅이 가짐(`Hero.shop_cards`), 무작위는 입력/seed(`app/decks.py shop_deck`)라 재생 결정적. 상점 카드 장착·사용·보너스 적용은 엔진 TODO(애매: 구입 규칙, 덱이 빌 때, 장착 중복 슬롯 검사). 검증기 `validate_shop_cards_act1.py`(검증기 9개), pytest 128개 통과
- 장비 장착·해제 엔진: `equip`/`unequip` 행동(턴 시작 직후 행동 전 — u1 L669-673, ko L330-333). 제한 손 합계 2(한 손 1·양손 2)·갑옷 1·장신구 2(u1 L1229-1237·L1249, ko L654-658)와 카드 글 제한(투구 1개, 사슬갑옷 룬 금지)을 어기면 한국어 RuleError. 최대 [체력]/[피로] 보너스, 갑옷 방어 주사위, 사슬갑옷 속도 4 제한은 기본값(`Hero.base_*`)에서 다시 계산해 이벤트에 기록. 상점 무기로 공격(주사위·뻗기·관통·[서지]), 전갈 투구, 마나 운용·강철 브로드소드(`item_uses`), 철제 방패·무거운 망토(`defense_use`) 적용. 데이터만: 행운의 부적, 느릅나무 대궁 시야, 석궁 이동, 마법 지팡이 범위 피해
- 어두운 매력 실패 시 영웅 조종(사용자 결정 2026-12-14): `control_hero` → 그 영웅으로 `move`/`attack` → `end_control`. 몬스터처럼 행동 2회·공격 1회, 자기 자신도 공격 가능, [피로]·기술·포션·방어 장비 능력 사용 불가. 무작위 조종기 `app/controller.py` `RandomController(engine, seed)`: 가능한 이동/공격을 seed 로 고르고(엔진 dry-run 으로 합법 확인) 입력 목록을 돌려줌
- 영웅이 쓰러질 때 오버로드 카드 뽑기를 선택으로 변경(영어 룰북 'may' u1 L1565-1566, 한글 ko L872 필수 기본값 폐기): 행동 입력 `ko_draw` > 엔진 훅 `ko_draw_policy`(`app/policy.py`, 자리표시 휴리스틱 = 손 5장 미만·덱 있음이면 뽑음, 규칙 근거 없는 임시값) > 없으면 안 뽑음. `skip_ko_draw` 입력은 없어짐
- 광분: 공격 행동 1회 제한과 별개로 정확히 1회 추가(사용자 결정) — 한 활성화에 공격 최대 2회. 파워 포션 재굴림 범위 확인: 공격 주사위만(u1 L1324-1329, ko L712-717; 방어 주사위 재굴림은 방어 주사위를 가리키는 카드만, 철제 방패 구현 때 같은 규칙 적용). pytest 155개 통과
- 장비 칸 이름 변경(사용자 결정 2026-12-14): 이전 '장신구'(trinket) → '기타'(other, label_ko 기타). 제한은 최대 2개 그대로. 카드 종류 표기 '장신구'(행운의 부적)는 그대로 둠
- 조종당하는 영웅(어두운 매력 실패)은 이동과 장착한 무기로 하는 기본 공격만(사용자 결정 2026-12-14). 나머지 행동은 한국어 RuleError. 무기 자신의 [서지] 능력은 공격의 일부로 허용. RandomController 도 같은 제한
- 데이터로만 있던 장비 효과 4개 구현: 행운의 부적(입력 lucky_charm, 눕히고 자질시험 다시 굴림, 새 결과 필수), 느릅나무 대궁(공격자에게 인접한 말은 시야를 막지 않음), 석궁 [서지](push_to 로 대상을 인접한 빈 칸으로 1칸), 마법 지팡이 [서지](splash_target: 대상의 3칸 이내 다른 몬스터에게 1[체력], 시야 불필요 u1 L1379-1380·ko L749-750, 방어 주사위 없음 u1 L1427-1429·ko L798-800)
- 결정(2026-12-14): 엔진은 동결하고 First Blood 완주를 막는 버그만 고친다. 화면 통합보다 PoC 완성을 먼저 하며, 순서는 PoC-4 Overlord 의사결정 → PoC-3 RAG → PoC-6 Fine-tuning이다. LLM은 좌표를 만들지 않고 엔진이 만든 합법 행동 후보 중 하나를 고른다. 계획은 `docs/poc-completion-plan.md`. 완주 시나리오 테스트 `backend/tests/test_first_blood_playthrough.py` 추가: 실제 87칸 지도에서 합법 행동만으로 영웅 승리(2라운드)와 오버로드 승리(4라운드, 피로 토큰 5개)를 각각 진행하고 replay 일치를 확인하는 동결 게이트. 주사위 고정·한쪽 무공격 조건이라 밸런스 검증은 아님


## 2026-12-14 (2) — 합법 행동 후보 모듈
- `backend/app/overlord/candidates.py`: 몬스터 활성화 시작 시점의 합법 행동 후보 생성
  (escape / attack / move_attack / move_exit / move_hero / discard_stun / wait).
  모든 후보는 엔진에 시험 적용(dry-run)해 합법성을 검증한 것만 남긴다.
- LLM 입력용 `decision_view`(상태 요약 + 후보 목록, 실행 경로·`score_hint` 제외)와
  휴리스틱 기준선 `heuristic_choice`, 후보 실행 `execute_candidate`
  (공격 주사위는 실행 시점 입력, 서지는 사거리 부족 시 사거리·아니면 피해로 자동 선택).
- 이동 탐색은 실제 경로 비용 기준(벽·물 반영). 거대 몬스터는 이동 행동 1회짜리 배치만 후보로 낸다.
- 오버로드 카드 플레이 후보는 아직 포함하지 않음 (다음 단계에서 결정).
- 보강(2026-12-14): 출구 칸 위에서 시작할 때도 제자리 탈출(`path=[]`, `exit_map=True`) 후보가 나오도록 `escape_actions` 수정, `public_dict`에서 `score_hint` 제외, `move_exit`/`move_hero`가 최단 1개 실패 시 다음 후보까지 `_dry_run` 확인하도록 보강.
- 테스트 `backend/tests/test_overlord_candidates.py` 8개 포함 맥 `pytest` 전체 177개 통과 확인.

## 2026-12-14 (3) — PoC-4 Overlord 의사결정 완료
- `backend/app/overlord/turn.py`: 오버로드 턴 전체 진행기(`run_overlord_turn`), 무리 순서 활성화(`next_monster_to_activate`), 지원군 자동 배치(`choose_reinforcement`), 휴리스틱 기준선(`HeuristicSelector`), 잘못된 ID·실행 실패 시 자동 fallback 보장.
- `backend/app/overlord/llm.py`: Ollama `qwen3.5:4b` 선택기(`OllamaOverlordSelector`, `think: false`, JSON Schema + `candidate_id` enum 제약, 파싱/검증 실패 시 재시도, 최종 실패·타임아웃 시 `heuristic_choice` 자동 fallback).
- 테스트 `backend/tests/test_overlord_turn.py` 8개 추가(휴리스틱 턴 완주·지원군·replay, 모의 Ollama 정상/재시도/잘못된 ID/타임아웃 fallback). 맥 `pytest` 전체 185개 통과.
- 라이브 평가 `poc/poc4_overlord_eval.py` (20개 시나리오 + 라이브 오버로드 1턴 완주), 결과 `poc/results/poc4_summary.md` · `poc/results/poc4_20261214_145645.json`:
  - JSON 파싱 성공률 20/20(100%), 존재하는 `candidate_id` 선택률 20/20(100%), 엔진 검증 통과율 20/20(100%), fallback 0/20, 재시도 0/20
  - 휴리스틱 대비 행동 종류(`kind`) 일치 18/20(90%), `candidate_id` 완전 일치 13/20(65%)
  - 응답 시간: 평균 6,139 ms / 중앙값 5,892 ms / 최대 11,969 ms (콜드 로드 포함)
  - 라이브 오버로드 1턴 완주: 5마리 전원 LLM 선택(fallback 0), `phase=hero_turn`, `round=2`, `replay` 일치 확인
  - 정성 한계(PoC-6 LoRA 목표): 저체력 영웅 타깃 우선순위 착오(완전 일치 65%), 대사에 중국어 혼입(`仅剩`)·오탈자(`마우스`, `피로 톰`)·아군 마울러 오인·게임 메타 용어("피로 토큰") 노출.
- 리팩터링(2026-12-14): `llm.py`에서 First Blood 하드코딩 프롬프트를 제거하고, `build_system_prompt(engine)`이 `engine.static.quests[quest_id]`에서 시나리오명·승리 조건·특별 규칙(`summary_ko`)을 동적 주입하도록 변경(시나리오 추가 시 코드 수정 불필요). 단위 테스트 포함 `pytest` 186개 통과.

## 2026-12-14 (4) — PoC-3 Rule Master RAG 완료
- `backend/app/rag/`: 청커(`chunker.py`: 24쪽 Rules of Play 조항별 + 공식 ERRATA & FAQ V1.2 + 정적 카드·영웅·직업·몬스터·First Blood 퀘스트 → 총 97청크), 임베딩·벡터 저장소(`store.py`: Ollama `bge-m3` + 로컬 JSON 정규화 코사인 인덱스 + 키워드 보너스, 4.2초 구축), 질의응답(`qa.py`: 1차 임베딩 유사도 `min_dense_score=0.45` 보류 + 2차 LLM 근거 부족 보류 + `used_chunk_ids` enum 출처 강제).
- 테스트 `backend/tests/test_rag.py` 6개 추가, 맥 `pytest` 전체 192개 통과.
- **평가 1 — 핵심 룰·카드 15문항** (`poc/poc3_rag_eval.py`, 결과 `poc/results/poc3_summary.md`):
  - 1차(v1) → 2차(v2: JSON 필드 순서 `used_chunk_ids → answer → abstained` 및 영어 근거 번역 지시 개선):
    - 검색 적중률(Hit@5, `bge-m3`): 12/12(100%) 유지
    - 근거 있는 질문 정상 답변율: 8/12(66.7%) → **12/12(100%)**
    - 출처(페이지·카드명) 일치율: 8/12(66.7%) → **11/12(91.7%)**
    - 근거 없는 질문 보류율(환각 방지): **3/3(100%)** (Q13은 1차 유사도 0.385로 52ms 즉시 보류)
    - 응답 시간: 평균 4,335 ms / 중앙값 4,586 ms / 최대 5,902 ms
- **평가 2 — 공식 ERRATA & FAQ V1.2 (2~5쪽) 16문항** (`poc/poc3_faq_eval.py`, 결과 `poc/results/poc3_faq_summary.md`):
  - FAQ 미포함(87청크) → FAQ 추가(97청크) 개선 전후 비교:
    - 코퍼스 내 13문항 답변율: 7/13(53.8%) → **13/13(100%)**, 정성 정답률: 3/13(23.1%) → **11/13(84.6%)** (`F01, F04, F05, F08~F11, F13` 전부 정확한 FAQ 출처와 함께 정답으로 개선)
    - 범위 밖 3문항(다른 퀘스트·확장팩) 보류율: 3/3 → 2/3 (`F16` 용맹 토큰은 룰북 p.15 추론으로 답변)

## 2026-12-14 (5) — PoC-6 Fine-tuning (`mlx-lm` LoRA) 완료
- **합성 데이터 생성·자동 검증**: `finetune/generate/make_dataset.py` — First Blood 87칸 엔진 상태 + `compact_decision_prompt`(평균 688토큰, 기존 JSON 대비 ~2.7배 축소)로 `train.jsonl` 320 / `valid.jsonl` 40 / `test.jsonl` 40 생성(시드 분리, 중복 0건, 엔진 실행·대사 금지어 자동 검증 통과).
- **트러블슈팅(M1 Pro 16GB)**:
  1. Anaconda MPICH와 MLX(Open MPI 요구) 충돌 → 단일 노드 `ring` 백엔드 래퍼 `finetune/run_lora.py`로 해결.
  2. 1,800토큰·8레이어 전체 선형층 역전파 시 Metal OOM → `compact_decision_prompt`(`max_seq_length: 768`) + `mx.set_cache_limit(128MB)` + `4 layers (q/v/o_proj) · rank 4`로 안정화.
- **학습 결과** (`finetune/configs/qwen35_4b_lora.yaml`, `mlx-community/Qwen3.5-4B-MLX-4bit`, 학습 파라미터 0.084M / 0.002%, 80 iters, 10분 6초, OOM 없음):
  - `val_loss`: `2.082` (iter 1) → `0.776` (iter 40) → **`0.560` (iter 80)**, `train_loss`: `0.523`, 어댑터 저장(`finetune/adapters/qwen35_4b_overlord/`, gitignore).
- **Base vs LoRA 정량 비교** (`poc/poc6_base_vs_lora_eval.py`, held-out 40건, 스키마 `enum` 강제 없는 순수 생성, 결과 `poc/results/poc6_summary.md` · `poc6_20261214_165123.json`):
  - 행동 종류(`kind`) 일치율: Base 5/40(12.5%) → **LoRA 28/40(70.0%)** (+57.5%p, 5.6배)
  - 최적 `candidate_id` 완전 일치율: Base 5/40(12.5%) → **LoRA 23/40(57.5%)** (+45.0%p, 4.6배)
  - 깨끗한 한국어 대사 비율: Base 15/40(37.5%) → **LoRA 20/40(50.0%)** (+12.5%p)
  - 순수 생성 JSON 파싱률: Base 39/40(97.5%) → LoRA 30/40(75.0%) (`max_tokens=200` 절단 포함)
  - 응답 시간 중앙값: Base 3,863 ms → **LoRA 3,492 ms**, MLX 피크 메모리: 양쪽 동일 **3.22 GB**.
- **핵심 PoC 전체(PoC-1~6) 완료**.

## 2026-12-14 (6) — STEP 5 Build 시작: 백엔드 API · WebSocket · MySQL 저장소 (F1/F2/F4/F5 백엔드 완료)
- `backend/requirements.txt`: FastAPI, Uvicorn, Pydantic, PyMySQL, python-dotenv, httpx, pytest를 `.venv`에 설치.
- `backend/app/db/repository.py`: Tailscale Docker MySQL 8.4 저장소(`MySQLSessionRepository`: `game_sessions`, `session_heroes`, `session_monsters`, `game_events`, `overlord_logs` 연동 + 이벤트 `replay` 복원) 및 미연결 시 자동 폴백(`InMemorySessionRepository`).
- `backend/app/ws/manager.py`: 세션별 WebSocket 연결 관리 및 상태 변경 브로드캐스트.
- `backend/app/api/service.py` & `backend/app/main.py`: FastAPI REST + WebSocket 엔드포인트 완성
  - `GET /api/health`, `GET /api/static` (87칸 지도·영웅·직업·주사위), `GET/POST /api/sessions`, `GET /api/sessions/{id}`, `POST /api/sessions/{id}/actions`, `POST /api/sessions/{id}/overlord-turn`, `POST /api/chat/rules`, `WS /ws/{session_id}`
- 테스트 `backend/tests/test_api.py` 5개 추가 (세션 생성·`replay` 복원·불법 행동 400·전체 라운드+오버로드 턴·RAG 답변/보류·WebSocket 실시간 브로드캐스트), `.venv/bin/pytest` 전체 197개 통과.

## 2026-12-14 (7) — STEP 5 Build: 프론트엔드(React + Vite + TS + Tailwind CSS) 1차 MVP 완료
- `frontend/`: React 19 + Vite 6 + TypeScript + Tailwind CSS v4 + `qrcode.react` + `lucide-react` 구성, `/api`·`/ws` 백엔드 프록시 설정(`vite.config.ts`).
- `frontend/src/lib/`: `types.ts`, `api.ts`, `ws.ts`(WebSocket 자동 재연결), `tts.ts`(Web Speech API `ko-KR` 음성 재생 + 자막 폴백).
- `frontend/src/components/`:
  - `BoardGrid.tsx`: 87칸 First Blood 2D 보드(물·출구·입구·야생 정원·불구덩이·수색 토큰·영웅·고블린·2×2 마울러), 클릭 이동 경로 지정 & 대상 선택
  - `HeroActionPanel.tsx`: 턴 시작/종료, 이동·피로 추가 이동, 공격 & 실물 주사위 눈 선택(파랑/빨강/노랑·갈색/회색/검정), 휴식, 수색, 일어서기
  - `OverlordFeed.tsx`: 피로 토큰 `0~5` 게이지, AI 오버로드(`Qwen3.5-4B` / `휴리스틱`) 턴 실행, 한국어 대사 자막 + TTS 자동 재생/다시 듣기
  - `RuleMasterPanel.tsx`: Rule Master RAG 질문, 출처 페이지/카드명 배지, 근거 부족 보류 표시
  - `QrJoinModal.tsx`: 로컬망 IP 기반 플레이어 QR 접속 및 영웅별 바로가기 링크
- `frontend/src/pages/`: `BoardPage.tsx`(공용 보드·로비·세션 불러오기) + `PlayerPage.tsx`(모바일 QR 플레이어 뷰, `#/play/:sessionId/:heroId`).
- 검증: `cd frontend && npm run build` (`tsc -b && vite build`) 통과.
- 다음 할 일: 로컬에서 백엔드(8000) + 프론트엔드(5173) 동시 실행해 E2E 1라운드 실플레이 시연 및 STEP 5 기능 구현 기록 정리.

## 2026-12-14 (8) — STEP 5 Build 마무리: UX 고도화 · 다크 판타지 RPG 테마 · 저작권 안전 배틀맵
- **UX 고도화 & S1/S2/S6 정합성** (`b3ad75f`, `d2cda31`):
  - Dijkstra 최단 경로 1클릭 이동 가능 칸 하이라이트·이동 비용 배지(`gameHelpers.ts`), 영웅 8명·몬스터·상태·무기 완전 한글화(`HERO_KO_MAP`), HP/피로도 시각 바.
  - 랜덤 주사위 굴리기·합계 미리보기·서지 체크박스 선택, 오버로드 상단 대사·요약 배너 + TTS 다시 듣기.
  - S1 영웅별 3-QR 모달(`QrJoinModal`), S2 First Blood 세팅 체크리스트(`SetupGuideModal`), S6 게임 종료 요약(`GameOverModal`).
  - 로컬 8000 포트 충돌 회피를 위해 백엔드를 **8001 포트**로 분리하고 `vite.config.ts` 프록시를 `127.0.0.1:8001`로 변경.
- **다크 판타지 RPG 테마 & 저작권 안전 오리지널 배틀맵** (`b18afe8`, `cd66b80`, `ec7eaab`, `4d120ff`, `0e594bc`, `e405e2c`):
  - 실물 보드 사진 오버레이 검증 후 저작권 문제를 근본 제거하기 위해 Google Flow로 생성한 100% 오리지널 회화풍 배틀맵(`frontend/public/assets/first_blood_battlemap.jpg`) 적용.
  - `FantasyBattlemap.tsx`: 87칸 정밀 `clipPath` + 바깥 숲 안개(Fog of War) + 엔진 기준 물(이동 2) 8칸 수면 텍스처 정렬 및 푸른 수면 테두리.
  - 어두운 가죽·양피지·금박 테두리·명조 서체(`Gowun Batang`/`Cinzel`)·횃불 헤더·퀘스트 긴장감 HUD(`마울러 HP`, `탈출 0/5`) + 원형 엔틱 메달리온 & 2×2 통합 마울러 토큰.
- **검증**: `cd frontend && npm run build` 통과, 브라우저 E2E(Tailscale MySQL 실연동 세션 #7, `1280×900` 2단 레이아웃, 물 8칸 일치, 콘솔 오류 0건) 완료.
- **Notion 정리(2026-12-15)**: `STEP 5 Build` 기능 #3·#4 기록, `AI 활용 기록` 추가, `작업 · 산출물` DB STEP 5 항목(`#22~#28`) 전체 `완료` 처리.
- **다음 할 일**: STEP 6 Evaluate(AI 평가 데이터셋 20+ · 예외 테스트 · 실패 사례/개선 전후 비교) → STEP 7 Deploy(외부 시연 환경 · README/운영 가이드) → STEP 8 Improve & 최종 제출물(발표자료·시연 영상·포트폴리오). (추가 UI 개선은 여유 시간 진행)


## 2026-12-15 — UI 1차안 완성 (9개 뷰) · 공용/모바일/태블릿 역할 분리 · 보드 LOS · 전투 주사위 대결 · edge-tts
- **로비 2단계 & 오리지널 아트** (`07fac13`): 아케이드 판타지 4계열 영웅 선택 + 영웅 8명·마울러 오리지널 초상화(Google Flow) + *그림자 룬* 대륙 지도 줌/패닝(`ResizeObserver` 기반 `viewBox`), 개발자 용어 전면 제거, 오프라인 미리보기(`#/preview` 9개 뷰).
- **공용/모바일/태블릿 역할 분리 & 보드 LOS & `edge-tts`** (`78df7a9`, `e74129d`, `5d6a4da`, `d6e3ddc`, `e279561`):
  - 공용 화면(`BoardPage` + `PartyOverviewPanel`): 지도 확대(`360px` 사이드바), 관전·현황 + 군주 자동 턴 전환 + 상단 TTS 토글 + 직접 조작 토글.
  - 보드 캐릭터(영웅·부하·두목·마울러) 클릭 선택/해제 토글, 이동 숫자, 공격 사정권, Descent 2nd 코너-투-코너 시야선(LOS) SVG 오버레이.
  - 백엔드 `POST /api/tts`(`edge-tts` `ko-KR-InJoonNeural` 중저음 + LRU 캐시) 및 오프라인 샘플 MP3 폴백.
  - 게임 종료 결산(`GameOverModal`: 골드·경험치·보유 장비/전리품·Notion 일지 복사·결말 TTS) 및 세팅/QR 모달 RPG 테마 통일.
  - 전투 주사위 대결 이벤트 1단계(`CombatClashModal`: 영웅 공격 주사위 vs AI 방어 자동 굴림).
- **원격 백엔드 통합** (`12ad2d6`): 오버로드 성향 프리셋·튜토리얼 난이도·대사 반복 가드레일·서사형 플레이 일지 Notion 업로드·영웅 위업 반영 (`pytest` 206 passed).
- **Notion 업데이트**: `STEP 5 Build`에 기능 #5 및 대표 UI 스크린샷 7장 업로드, `AI 활용 기록`에 2026-12-15 기록 추가.

## 2026-12-16 — 플레이어 화면(모바일·태블릿) 게임 카드 & 2단 커맨드 바 개편
- **`PlayerCharacterCard.tsx` 신설**: 상단 탭 바 없이 카드 내부 **`인벤토리 보기 →` / `← 캐릭터 정보`** 버튼으로 제자리 전환.
  - 캐릭터 정보(2단): 좌(초상화·이동력·생명력·피로도·방어 주사위·`+1 이동(피로 ⚡1)`) / 우(4대 스탯 힘·지력·정신력·탐지력 2×2 + 클릭 발동 가능한 **위업** + 클래스 **스킬** + 인벤토리 전환 버튼).
  - 인벤토리(2단): 좌(**착용 아이템** · `해제`) / 우(**소지 아이템** · 장비는 슬롯 조건 자동 교체/추가 **`착용`**, 수색 카드는 **`사용`** 버튼 연동).
- **`PlayerCommandBar.tsx` 신설**: 하단 2단 커맨드 바 — 1행(`[ ] 수동 입력` 1칸 + **`⚔️ 공격`** 2칸, `휴식+턴 종료` 폭 일치) / 2행(`수색`·`휴식`·`턴 종료` 동일 3등분). 수동 입력 체크 시 실물 주사위 눈 입력 모달 제공, `state.actions_left` 기반 `액션 완료` / `수색 가능!` 배지 반영.
- **`MobilePlayerView.tsx` 정리**: 상단 헤더에 `남은 액션: ●● | ⚡ 피로도` 표시, 방어 대기(`defense_pending`) 배너 톤 정리, 하단 왼쪽 `📖 룰 질문` 플로팅 버튼 유지(겹침 없음).
- **검증**: `cd frontend && npm run build` 통과, `http://localhost:5173/#/preview` → `8. 모바일 뷰 (390px)` 및 `9. 태블릿 뷰 (1024px)` 브라우저 검증 완료.
- **공격 버튼 & 시야선(LOS) 정교화**:
  - `PlayerCommandBar.tsx`: 대상 미선택 시 `(몬스터명)` 숨김 + 비활성화, 선택 대상이 사거리 밖·시야 차단인 경우 사유 표기(`사거리 밖` / `시야 차단`) 및 버튼 비활성화.
  - `gameHelpers.ts` · `BoardGrid.tsx`: 백엔드 엔진(`grid.py`)과 동일한 Liang-Barsky 코너-투-코너 시야 판정을 이식하고, 시야선은 항상 중심→중심 직선으로 그리되 **완전 시야(붉은 점선 `거리 N`) / 모서리 시야(호박색 점선 `모서리 · N`) / 시야 차단(회색 점선)** 3단계로 구분.
- **캐릭터 시트 ↔ 인벤토리 크기 통일 & 위업/스킬 버튼화**:
  - `PlayerCharacterCard.tsx` · `MobilePlayerView.tsx`: 캐릭터 정보창과 인벤토리 카드 높이를 `h-[248px]`로 동일 고정(전환 시 0px 레이아웃 점프), `위업(use_heroic_feat)`과 `스킬(use_skill)`을 터치하기 편한 전용 RPG 액션 버튼으로 확대.
- **방어 주사위 대결 팝업 통일 (`DefenseRollModal.tsx`)**:
  - 기존 상단 배너를 공격용 `CombatClashModal`과 동일한 2단 `공격자(몬스터) VS 방어자(내 영웅)` 팝업으로 통일.
  - **`🎲 랜덤으로 하기`**(0.55초 굴림 연출) 및 **`🛡️ 수동 입력`**(6면 눈 선택) 2가지 방어 방식 지원 + 결과 판정 화면(`최종 피해 / 완전 방어 / 빗나감`)이 닫히지 않고 유지되다가 **`확인`** 클릭 시 적용되도록 개선.
  - `#/preview` → `8. 모바일 뷰`에 **`🛡️ 방어 팝업 테스트`** 버튼 추가.
- **공용 화면 전투 팝업 누락 버그 수정 (`CombatClashModal.tsx`, `BoardPage.tsx`)**:
  - 고블린 궁수처럼 일격에 처치된 몬스터는 공격 직후 WebSocket `msg.state.monsters`에서 이미 삭제되어 `buildCombatClashFromAction`이 `null`을 반환하던 문제를 수정(`prevStateRef` 직전 상태 조회 + ID 한글명 추론 폴백 + `msg.new_events`만 필터링).
- **플레이어 전용 승/패 종료 팝업(`PlayerGameOverModal.tsx`) & 원정대 이름 연동**:
  - 공용 보드 결산서(`GameOverModal`)와 분리해 플레이어 폰/태블릿에서는 내 영웅 최종 결과만 깔끔하게 보여주고 **`닫기`** 클릭 시 탭 종료(`window.close()` + 차단 시 종료 안내 화면) 처리.
  - `getPartyName(sessionId)` 헬퍼를 추가해 로비에서 설정한 **원정대 이름**이 공용 결산(`GameOverModal`)과 플레이어 종료 팝업(`PlayerGameOverModal`) 모두에 **`{원정대 이름} 승리!`**로 표시되도록 연동 (`#/preview` 8번에 `🏆 승리 팝업` / `💀 패배 팝업` 테스트 버튼 추가).
- **공용 화면 Notion 여행기 QR 연동 · 콘솔 경고 제거 · README 최신화 & 라이브 스모크 테스트**:
  - `api.ts` · `GameOverModal.tsx` · `PreviewPage.tsx`: 공용 보드 종료 모달에 `POST /api/sessions/{id}/play-log/finalize`를 호출하는 **`Notion 여행기 QR`** 버튼 및 QR 카드(`QRCodeSVG` + `"Notion 여행기 열기"` 링크, 프리뷰는 `플레이 일지` 페이지 연결) 추가.
  - `LobbyView.tsx`: `"새 모험 시작하기"` 카드 래퍼를 `<div role="button">`으로 변경해 `<button>` 중첩 React 콘솔 경고 제거.
  - `README.md`: MVP 최종 구조·실행법·`pytest 206 passed`·PoC-3/4/6 결과·폴더 트리로 전면 갱신.
  - 브라우저 E2E 스모크 테스트: 프리뷰(`#/preview`) 콘솔 에러·경고 0건, 라이브(`#/` + `8001` 백엔드) 세션 `#30` 생성 → 공용 보드 WebSocket `동기화` 정상 확인.
- **한글·영문·원시 ID 혼재 일괄 정리 (시스템·정적 `name_en` 무변경)**:
  - `itemName.ts` · `gameHelpers.ts`: 시작 장비 10종·수색 카드 8종(`ward_charm` 포함)·1막 상점 18종·군주 카드 10종·주사위·상태이상·몬스터·퀘스트·액션 한글 사전을 단일화하고 `localizeEventText` 유틸 추가.
  - 프론트엔드 15개 파일: `PlayerCommandBar.tsx` 수동 주사위 영문(`blue/red`) 버그 수정, 중복/가짜 아이템 사전 제거, `BoardPage.tsx` `JSON.stringify` 차단, 영문 라벨(`ON/OFF`, `HP`, `XP`, `New Adventure` 등)·용어(`행동`, `체력`, `감지력`, `어둠의 군주`)·존댓말 통일.
  - 백엔드 출력 문구 정리(`engine.py`, `candidates.py`, `turn.py`, `llm.py`, `service.py`): `_name()` 및 방어 대기·판단 사유에서 원시 몬스터 ID·`first_blood`·`fallback(kind)` 노출 제거 (`npm run build` 통과, `pytest` **206 passed**).
- **실전 E2E 검증 & RPG UI 애니메이션 7종 적용**:
  - 재시작된 `8001` 백엔드(`OVERLORD_DEFENSE_PENDING=1` + MySQL)에서 라이브 세션 `#33`(1~4라운드 완주, 원본 이벤트 원시 ID 누수 0건) 및 2인 세션 `#34`(이동·피로 이동·수색·인벤토리·시야선·랜덤 공격 `CombatClashModal`·군주 턴·랜덤 방어 `DefenseRollModal`) 브라우저 E2E 검증 완료.
  - `index.css` 공용 RPG 키프레임 12종(`prefers-reduced-motion` 포함) 추가 및 전투/방어 팝업(등장·주사위 텀블링·판정 팝·피격 진동), 전장 보드(시야선 흐르기·수색 토큰 부유·체력바 전환), 군주 배너, 인벤토리/로비 전환, 승/패 메달리온, 턴 전환 배지에 적용 (`npm run build` 통과).
- **다크 판타지 RPG 상황별 배경음악(BGM) & TTS 자동 볼륨 조절(Ducking)**:
  - `bgm.ts`: Web Audio API 기반 5종 상황별 BGM(`lobby` · `hero_turn` · `overlord_turn` · `victory` · `defeat`) 구현(외부 음원·저작권 이슈 0, 오프라인 즉시 재생).
  - `tts.ts` · `BgmToggleButton.tsx` · `LobbyView.tsx` · `BoardPage.tsx` · `PreviewPage.tsx`: 어둠의 군주 TTS 낭독 중 BGM 자동 볼륨 낮춤(30%) 연동, 로비·공용 보드·프리뷰 헤더에 `음악 켜짐/꺼짐` 토글 및 씬 자동 전환 적용 (`npm run build` 통과).
