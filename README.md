# 보드게임 어시스트 — Descent 2nd: First Blood Edition

**Descent: Journeys in the Dark (2nd Edition) — First Blood** 시나리오를 디지털 트윈 보드로 옮기고, **AI 어둠의 군주(Overlord)** · **Rule Master RAG** · **`edge-tts` 음성 내레이션** · **Notion 서사 플레이 일지**를 결합한 테이블탑 보드게임 보조 서비스입니다.

> KDT AI Product Builder 최종 프로젝트 (개인 프로젝트)

---

## 핵심 기능

| 영역 | 주요 기능 |
| --- | --- |
| **디지털 트윈 엔진** | 87칸 First Blood 지도(물 이동 2 · 코너-투-코너 시야선 LOS · 2×2 거대 몬스터 에틴 마울러), 영웅 8명·직업 8개·주사위 6종·장비/수색/상점/오버로드 카드·영웅 위업·이벤트 기반 `replay` 복원 (`pytest` 206 passed) |
| **AI 어둠의 군주 (Overlord)** | 엔진 합법 후보 필터(`dry-run`) + `Qwen3.5-4B`(Ollama 기본 / `OVERLORD_LLM_BACKEND=kapitsa`로 MLX LoRA 전환 가능) JSON Schema `enum` 제약, 성향 프리셋·튜토리얼 난이도·대사 반복 가드레일·자동 Fallback |
| **Rule Master RAG** | 24쪽 공식 규칙서 + 공식 한국어 ERRATA & FAQ V1.2 + 정적 카드 데이터(97청크), Ollama `bge-m3` 임베딩 + 2단계 보류(환각 방지) + 페이지·카드 출처 인용 |
| **공용 화면 & 플레이어 화면** | **공용 메인 화면(`#/`)**: 2단계 로비(4계열 영웅 선택 · *그림자 룬* 대륙 지도 줌/패닝), 확대 배틀맵, 보드 캐릭터 클릭 이동·사거리·LOS 토글, 전투 주사위 대결 이벤트(`CombatClashModal`), `edge-tts` 중저음 음성(`POST /api/tts`), 세팅/QR/결산 모달<br>**플레이어 화면(`#/play/:sessionId/:heroId`)**: 모바일(390px) & 태블릿(1024px) 반응형, 상단 고정 핀치 줌 지도, 2단 게임 카드↔인벤토리, 2단 커맨드 바, 전황 연동 `룰 질문` 플로팅 대화창, `DefenseRollModal`, 전용 종료 화면(`PlayerGameOverModal`) |
| **Notion 여행기 (Play Log)** | 전투 종료 후 `POST /api/sessions/{id}/play-log/finalize`로 라운드별 서사 여행기를 자동 생성·Notion 업로드하고, 공용 결산 화면에 **QR 코드**로 즉시 공유 |

---

## 기술 스택

| 영역 | 선택 |
| --- | --- |
| **로컬 LLM / Fine-tuning** | `Qwen3.5-4B` (Ollama / Kapitsa MLX 4-bit) · `mlx-lm` LoRA |
| **백엔드** | Python 3.15 · FastAPI · WebSocket · Pydantic |
| **프론트엔드** | React 19 · Vite 6 · TypeScript · Tailwind CSS v4 |
| **DB** | Docker MySQL 8.4 (Tailscale 별도 PC, 미연결 시 In-Memory 폴백) |
| **RAG** | Ollama `bge-m3` + 로컬 코사인 벡터 인덱스 |
| **TTS** | `edge-tts` (`ko-KR-InJoonNeural` 중저음 + LRU 캐시, 오프라인 시 Web Speech API 폴백) |
| **플레이 일지** | Notion REST API + 공용 화면 QR 공유 |

---

## 주요 실험 · 검증 결과

- **백엔드 단위 · 통합 테스트**: `.venv/bin/pytest backend/tests -q` → **206 passed**
- **PoC-4 (Overlord 의사결정, 20개 상태)**: JSON/합법 후보/엔진 검증 **20/20 (100%)**, Fallback 0%
- **PoC-3 (Rule Master RAG)**: 핵심 15문항 정상 답변율 **100%** · 범위 밖 보류 **3/3 (100%)** / 공식 FAQ V1.2 추가 후 정답률 23.1% → **84.6%**
- **PoC-6 (`mlx-lm` LoRA 재학습 + Kapitsa 게이트)**: held-out 200건 JSON **100%** · `kind` 일치 **94.5%** · 깨끗한 대사 **100%** · Kapitsa 게이트 평균 **2,731ms**

---

## 빠른 시작

### 1. 환경 변수 설정
`.env.example`을 복사해 `.env`를 생성합니다 (`.env`는 커밋하지 않습니다).

```bash
cp .env.example .env
```

### 2. 백엔드 실행 (포트 `8001`)
```bash
.venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8001
```
- 상태 확인: `http://localhost:8001/api/health`
- API 문서: `http://localhost:8001/docs`

### 3. 프론트엔드 실행 (포트 `5173`)
```bash
cd frontend
npm install
npm run dev
```
- **라이브 모드 (공용 메인 화면)**: `http://localhost:5173/#/`
- **오프라인 UI 미리보기 (백엔드 없이 9개 화면 체험)**: `http://localhost:5173/#/preview`

### 4. 테스트 & 빌드
```bash
# 백엔드 테스트 (206 passed)
.venv/bin/pytest backend/tests -q

# 프론트엔드 타입 체크 & 프로덕션 빌드
cd frontend && npm run build
```

---

## 폴더 구조

```txt
boardgame-assist/
├── AGENTS.md                  # 규칙 · 스택 · 실행법
├── PROGRESS.md                # 날짜별 구현 · 의사결정 · 검증 기록
├── README.md                  # 서비스 소개 · 실행법
├── .env.example               # 환경변수 템플릿
├── docker/mysql/              # Tailscale MySQL 8.4 compose · schema.sql
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI REST + WebSocket 진입점
│   │   ├── api/service.py     # 세션 · 행동 · 오버로드 · RAG 오케스트레이션
│   │   ├── engine/            # Digital Twin 룰 엔진 (grid · state · engine · quest)
│   │   ├── overlord/          # 합법 후보 · LLM/Kapitsa 선택기 · 성향 프리셋 · 대사 가드레일
│   │   ├── rag/               # Rule Master RAG 청커 · 벡터 저장소 · QA
│   │   ├── tts/               # edge-tts 음성 합성 + LRU 캐시
│   │   ├── playlog.py         # 서사형 플레이 일지 생성 + Notion 자동 업로드
│   │   ├── db/repository.py   # MySQL / In-Memory 세션 저장소
│   │   └── ws/manager.py      # 세션별 WebSocket 브로드캐스트
│   ├── data/static/           # 영웅 · 직업 · 몬스터 · 주사위 · 카드 · First Blood 맵 JSON
│   └── tests/                 # 엔진 · 후보 · RAG · API · STEP 6 E2E 테스트 (206개)
├── frontend/
│   ├── public/assets/         # 오리지널 배틀맵 · 대륙 지도 · 영웅/마울러 초상화 · TTS 샘플
│   └── src/
│       ├── pages/             # BoardPage(공용) · PlayerPage(모바일/태블릿) · PreviewPage(9뷰)
│       ├── components/        # LobbyView · BoardGrid · PlayerCharacterCard · PlayerCommandBar · CombatClashModal · DefenseRollModal · GameOverModal · PlayerGameOverModal 등
│       └── lib/               # api · ws · tts · gameHelpers(이동/LOS) · mockPreviewData
├── finetune/                  # mlx-lm LoRA 데이터 생성기 · 설정 · 학습 래퍼
├── poc/                       # PoC-2~6 평가 스크립트 · 가상 사용자 시뮬레이션 · 결과
└── docs/                      # 의사결정 기록 · 시연 체크리스트 · 성향 설계 · 발표 개요
```

## 참고 문서
- [진행 기록 (`PROGRESS.md`)](PROGRESS.md)
- [의사결정 기록 (`docs/decision-log.md`)](docs/decision-log.md)
- [시연 체크리스트 (`docs/demo-checklist.md`)](docs/demo-checklist.md)
- [발표 자료 개요 (`docs/presentation-outline.md`)](docs/presentation-outline.md)
