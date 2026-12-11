# 보드게임 어시스트 - Descent 2nd: First Blood Edition

Descent 2판 First Blood 시나리오를 디지털 트윈 보드로 옮기고, AI 오버로드와 룰 안내(Rule Master)를 제공하는 보드게임 보조 서비스입니다.

KDT AI Product Builder 최종 프로젝트 개인 프로젝트입니다.

## 기술 스택 (확정)

| 영역 | 선택 |
| --- | --- |
| 로컬 LLM / Fine-tuning | Qwen3.5-4B · mlx-lm LoRA/QLoRA |
| 백엔드 | Python FastAPI + WebSocket |
| 프론트엔드 | React(Vite) |
| DB | Docker MySQL 8.x (Tailscale 별도 PC) |
| RAG | 한국어 로컬 임베딩 + 로컬 벡터 저장소 (필요 시 MySQL FULLTEXT) |
| TTS | Web Speech API → MeloTTS/edge-tts (→ 직접 녹음 → 자막) |
| 플레이 일지 | Notion API |

## 폴더 구조

\`\`\`txt
boardgame-assist/
├── AGENTS.md                  # 규칙 · 스택 · 실행법
├── PROGRESS.md                # 진행 · 결정 · 다음 할 일
├── README.md                  # 서비스 소개 · 설치 · 실행 (STEP 7에서 정리)
├── .env.example               # 키 이름만 (실제 값은 .env, 커밋 금지)
├── docker/
│   └── mysql/                 # 별도 PC에서 실행할 compose 파일 · 초기 스키마 SQL
│       ├── docker-compose.yml
│       └── init/schema.sql
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI 앱 · 라우터 등록
│   │   ├── api/               # REST 라우터 (sessions, actions, dice, chat, save/load, play-log, cv)
│   │   ├── ws/                # WebSocket 연결 관리 · 브로드캐스트
│   │   ├── engine/            # Digital Twin 엔진 (상태 · 이동 · 시야선 · 주사위/서지 · 턴 · 승패 · 검증)
│   │   ├── db/                # MySQL 연결 · 모델 · 저장소
│   │   ├── rag/               # Rule Master RAG (청킹 · 임베딩 · 검색 · 답변 · 출처 · 보류)
│   │   ├── overlord/          # Overlord 프롬프트 · JSON 스키마 검증 · 재시도 · Fallback
│   │   ├── tts/               # TTSProvider 인터페이스 · Web Speech / MeloTTS / edge-tts / 녹음
│   │   ├── integrations/      # Notion API 플레이 일지
│   │   └── cv/                # 2차 Cam (옵션)
│   ├── data/static/           # 맵 · 초기 배치 · 영웅/몬스터 스탯 JSON (퀘스트 북·카드 대조)
│   └── tests/                 # 엔진 규칙 단위 테스트 · API 테스트
├── frontend/
│   └── src/
│       ├── pages/             # S1 ~ S8 화면
│       ├── components/        # 맵 · QR · 챗봇 패널 · 주사위 입력 등
│       └── lib/               # API 호출 · WebSocket 클라이언트 · TTS 재생
├── rag_data/                  # 룰북 · 시나리오 · 카드 원문 · 청크 · 벡터 저장소(커밋 제외)
├── finetune/
│   ├── generate/              # 엔진 기반 합성 데이터 생성 · 자동 검증
│   ├── data/                  # train.jsonl / valid.jsonl / test.jsonl
│   ├── configs/               # mlx-lm LoRA/QLoRA 설정
│   └── adapters/              # 학습 결과 (커밋 제외 또는 별도 보관)
├── poc/                       # PoC 실험 코드 · 결과 (GitHub 정리)
└── docs/                      # 설계 · 실험 · 트러블슈팅 메모
\`\`\`

## 개발 일정

- 12/12 ~ 12/17: 구현 (PoC → 1차 웹 MVP)
- 12/21: 마감

## 시작하기

설치 · 실행 방법은 구현하면서 채우고 STEP 7에서 정리합니다. 환경 변수는 \`.env.example\`을 복사해 \`.env\`로 사용합니다.
