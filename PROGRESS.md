# PROGRESS.md

진행 · 결정 · 다음 할 일을 기록합니다.

## 2026-12-11
- 프로젝트 폴더 구조 초안(STEP 4 문서 3절) 생성
- DB 스키마 초안 정리: `docker/mysql/init/schema.sql` 을 7개 테이블(game_sessions, session_heroes, session_monsters, game_events, rule_chunks, overlord_logs, notion_sync)로 작성. 고정 게임 데이터(영웅·몬스터·타일·카드 수치·좌표)는 `backend/data/static` JSON에 두고, DB에는 변하는 상태와 로그만 저장. DB 접속은 백엔드만 하고 LLM은 DB에 직접 접근하지 않음, MCP는 개발용 선택
- `.env.example` 에 `MYSQL_BIND_ADDRESS` 추가
- 다음 할 일: 개발 환경 세팅, Tailscale Docker MySQL 접속 확인, Qwen3.5-4B 실행 및 메모리 확인 (STEP 4 2절)
