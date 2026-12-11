# PoC-5 결과 — Windows PC Docker MySQL 8.4 (Tailscale)

- 측정일: 2026-12-11 (Asia/Seoul) 22:40 경
- 원본 데이터: `poc/results/poc5_20261211_224038.json` / 테스트 스크립트: `poc/poc5_mysql_tailscale.py`
- 구성: Windows PC(`desktop-tqlte9r`)에서 Docker 컨테이너 `boardgame-assist-mysql` (이미지 `mysql:8.4`, 서버 8.4.13) 실행 → Mac에서 Tailscale IP로 접속

## 결과 요약
| 항목 | 결과 |
|---|---|
| Docker / Compose (Windows) | Docker 29.9.3 / Compose v5.7.0 |
| 컨테이너 | `boardgame-assist-mysql` 실행 중. 로그에 `ready for connections` 확인. compose 파일에 healthcheck가 없어서 "healthy" 상태 표시는 없음 |
| 포트 바인딩 | Windows Tailscale IP의 `3307` → 컨테이너 3306 (Tailscale 주소에만 바인딩, 0.0.0.0 아님) |
| 초기 스키마 | `schema.sql` 자동 실행, 테이블 7개 모두 생성 확인 (game_sessions, session_heroes, session_monsters, game_events, rule_chunks, overlord_logs, notion_sync) |
| 문자셋 | 서버 utf8mb4 / utf8mb4_unicode_ci |
| Mac → TCP 접속 | `nc -vz` 성공 |
| 방화벽 | 변경 없이 접속됨 (Windows 방화벽 규칙을 추가하지 않음) |
| 앱 계정 접속 / 삽입·조회·삭제 | game_sessions, game_events 모두 성공, 테스트 행 삭제 후 잔여 0건 |
| 한국어 FULLTEXT (ngram) | "이동", "공격", "이동력", "몬스터" 검색 모두 임시 행 검색됨(자연어·불리언 모드), 없는 단어("드래곤비행")는 검색 안 됨 |

## 네트워크 지연 (Mac → Windows PC)
- `tailscale ping`: 10 ms (직접 연결, 응답 1회 기록)
- `ping` 10회: 최소 5.4 / 평균 7.3 / 최대 10.1 ms, 손실 0%

## 쿼리 지연 (ms, PyMySQL, 자동 커밋)
| 측정 | 횟수 | 최소 | 중앙값 | p95 | 최대 |
|---|---|---|---|---|---|
| 접속(TCP + 인증) | 5 | 57.4 | 59.1 | 65.9 | 65.9 |
| SELECT 1 | 50 | 6.2 | 8.0 | 10.7 | 19.5 |
| INSERT + SELECT 한 쌍 | 20 | 28.2 | 34.2 | 56.7 | 57.4 |
| 그중 INSERT만 | 20 | 21.5 | 26.0 | 41.3 | 46.1 |
| 그중 SELECT만 | 20 | 6.7 | 8.6 | 10.7 | 16.0 |

- p95는 표본이 5~50개라 거친 값임. 접속 시간은 매번 새로 연결할 때의 값이라, 앱에서는 연결 풀을 쓰면 첫 연결 때만 발생.
- 한 번 측정한 값이며 시간대·네트워크 상태에 따라 달라질 수 있음.

## 판단
- 게임 진행 중 상태 저장·행동 로그 기록 수준(수 ms ~ 수십 ms)은 이 구성으로 충분해 보임. LLM 응답이 약 1.4~2초(PoC-2)이므로 DB 지연은 체감에 거의 영향이 없을 것으로 판단.
- 이벤트마다 INSERT가 중앙값 약 26 ms이므로, 한 턴에 로그가 많이 쌓이면 묶어서 넣는 방식(배치)을 고려.

## 설정 중 확인한 사항
1. **3306 포트 충돌**: Windows PC에는 다른 컨테이너 `game-db` 가 이미 `0.0.0.0:3306` 을 쓰고 있어서, 이 프로젝트는 `MYSQL_PORT=3307` 로 띄움. 기존 컨테이너는 건드리지 않음. compose 파일은 수정 없이 `MYSQL_PORT` 변수로 해결.
2. **SSH에서 docker pull 실패**: SSH 세션에서는 Docker Desktop 자격 증명 저장소 오류("A specified logon session does not exist")로 이미지 받기가 실패. 이 프로젝트 폴더 안의 임시 Docker 설정(`.dockercfg`, 익명 pull용)으로 `DOCKER_CONFIG` 를 지정해 `mysql:8.4` 를 받음. 기존 Docker 설정 파일은 수정하지 않음. 이미지를 받은 뒤의 `docker compose up -d` 도 같은 방식으로 실행함.
3. **Docker 컨테이너 재시작 정책**: compose의 `restart: unless-stopped` 에 따라 Docker Desktop이 켜져 있으면 재부팅 후 자동 시작됨(재부팅 시험은 하지 않음).

## 파일 위치
- Windows: `C:\Users\hayoung\boardgame-assist-db\` (`docker-compose.yml`, `init\schema.sql`, `.env`, `.dockercfg\`)
- Mac: `/Users/hayoung/Desktop/ToyProject/boardgame-assist/.env` (gitignore, 커밋 안 함)
