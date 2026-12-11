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
- 다음 할 일: 개발 환경 세팅, Tailscale Docker MySQL 접속 확인 (STEP 4 2절), PoC-1 엔진 JSON, PoC-3 RAG
