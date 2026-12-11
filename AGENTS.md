# AGENTS.md

규칙 · 스택 · 실행법을 정리할 파일입니다. 구현을 시작하면서 채웁니다.

## 확정 스택 (요약)
- 로컬 LLM: Qwen3.5-4B (Ollama 또는 MLX, PoC에서 선택) · Fine-tuning: mlx-lm LoRA/QLoRA
- 백엔드: Python FastAPI + WebSocket
- 프론트엔드: React(Vite)
- DB: Docker MySQL 8.x (Tailscale 별도 PC)
- RAG: 한국어 로컬 임베딩 + 로컬 벡터 저장소
- TTS: Web Speech API → MeloTTS/edge-tts
- 플레이 일지: Notion API

## 규칙
- \`.env\`는 커밋하지 않습니다. 키 이름은 \`.env.example\`을 참고합니다.
- \`main\`은 항상 실행 가능한 상태를 유지합니다.
