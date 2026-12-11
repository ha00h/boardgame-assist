-- =====================================================================
-- boardgame-assist · MySQL 초기 스키마 (초안, 2026-12-11)
-- 대상: Docker MySQL 8.4 (Tailscale 별도 PC, Windows PC)
-- 적용: 컨테이너 최초 실행 시 /docker-entrypoint-initdb.d/schema.sql 로 자동 실행
--
-- 설계 원칙
--  1) 영웅·몬스터·타일·카드의 수치와 좌표 같은 "바뀌지 않는 게임 데이터"는
--     backend/data/static 의 JSON 파일에 두고, DB에는 저장하지 않습니다.
--     DB에는 게임이 진행되며 바뀌는 상태와 로그만 둡니다.
--     따라서 영웅·몬스터·퀘스트 키(hero_key, monster_key, quest_id)는
--     FK가 아니라 JSON 파일의 키를 가리키는 문자열입니다.
--  2) DB에는 FastAPI 백엔드만 MySQL 드라이버(SQLAlchemy / aiomysql 등)로 접속합니다.
--     LLM(Overlord, Rule Master)은 DB에 직접 접근하지 않고, 백엔드가 DB에서 꺼낸
--     상태·룰 조각을 프롬프트에 넣어 주며, LLM 출력도 백엔드가 저장합니다.
--  3) MCP는 실행 시점에 사용하지 않습니다. 개발 중 DB를 들여다보는 용도로만 선택적으로 붙입니다.
--  4) MySQL 컨테이너 1개 · 데이터베이스 1개(boardgame_assist) · 여러 테이블 구조입니다.
-- =====================================================================

SET NAMES utf8mb4;

-- 컨테이너 초기화가 아닌 경로로 실행할 때를 대비해 DB를 만들고 선택합니다.
-- (compose의 MYSQL_DATABASE 기본값 boardgame_assist 와 동일)
CREATE DATABASE IF NOT EXISTS boardgame_assist
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE boardgame_assist;

-- ---------------------------------------------------------------------
-- 1. game_sessions : 게임 한 판
--    퀘스트, 막(Act), 진행 상태, 현재 라운드·턴, 행동 중인 진영, 시작·종료 시각을 기록합니다.
--    quest_id 는 backend/data/static 의 퀘스트 JSON 키입니다.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS game_sessions (
  id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '세션 PK',
  quest_id      VARCHAR(64)     NOT NULL COMMENT '퀘스트 JSON 키 (예: first_blood)',
  act           TINYINT UNSIGNED NOT NULL DEFAULT 1 COMMENT '퀘스트 막 (Act I=1, Act II=2)',
  status        ENUM('setup','in_progress','paused','heroes_won','overlord_won','abandoned')
                                NOT NULL DEFAULT 'setup' COMMENT '진행 상태',
  current_round SMALLINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '현재 라운드 (0=세팅 중)',
  current_turn  SMALLINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '현재 턴 번호',
  active_side   ENUM('heroes','overlord') NOT NULL DEFAULT 'heroes' COMMENT '현재 행동 중인 진영',
  started_at    DATETIME        NULL COMMENT '게임 시작 시각',
  ended_at      DATETIME        NULL COMMENT '게임 종료 시각',
  created_at    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_game_sessions_status (status),
  KEY idx_game_sessions_quest (quest_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='게임 한 판의 정보';

-- ---------------------------------------------------------------------
-- 2. session_heroes : 한 판에 참가한 영웅
--    영웅 JSON 키, 직업, 플레이어 이름, 체력·피로, 상태이상, 위치, 장비,
--    쓰러짐(knocked out) 여부를 기록합니다.
--    최대 체력·피로 같은 고정 스탯은 JSON에서 읽으므로 저장하지 않습니다.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS session_heroes (
  id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT 'PK',
  session_id    BIGINT UNSIGNED NOT NULL COMMENT 'game_sessions.id',
  hero_key      VARCHAR(64)     NOT NULL COMMENT '영웅 JSON 키',
  class_key     VARCHAR(64)     NULL COMMENT '직업(클래스) JSON 키',
  player_name   VARCHAR(64)     NULL COMMENT '플레이어 이름',
  health        SMALLINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '현재 체력',
  fatigue       SMALLINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '현재 피로',
  conditions    JSON            NULL COMMENT '상태이상 목록 (예: ["poison","stun"])',
  pos_x         SMALLINT        NULL COMMENT '맵 칸 x 좌표 (타일 JSON 좌표계)',
  pos_y         SMALLINT        NULL COMMENT '맵 칸 y 좌표',
  items         JSON            NULL COMMENT '소지·장착 아이템 키 목록',
  knocked_out   BOOLEAN         NOT NULL DEFAULT FALSE COMMENT '쓰러짐 여부',
  created_at    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_session_heroes_hero (session_id, hero_key),
  CONSTRAINT fk_session_heroes_session
    FOREIGN KEY (session_id) REFERENCES game_sessions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='세션별 영웅 상태';

-- ---------------------------------------------------------------------
-- 3. session_monsters : 한 판에 등장한 몬스터
--    몬스터 JSON 키, 그룹 번호, 하수인/마스터 구분, 체력, 상태이상, 위치,
--    처치 여부를 기록합니다. 같은 몬스터가 여러 마리 나오므로 개별 행으로 둡니다.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS session_monsters (
  id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT 'PK',
  session_id    BIGINT UNSIGNED NOT NULL COMMENT 'game_sessions.id',
  monster_key   VARCHAR(64)     NOT NULL COMMENT '몬스터 JSON 키',
  group_no      TINYINT UNSIGNED NOT NULL DEFAULT 1 COMMENT '몬스터 그룹 번호',
  rank_type     ENUM('minion','master') NOT NULL DEFAULT 'minion' COMMENT '하수인 / 마스터',
  health        SMALLINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '현재 체력',
  conditions    JSON            NULL COMMENT '상태이상 목록',
  pos_x         SMALLINT        NULL COMMENT '맵 칸 x 좌표',
  pos_y         SMALLINT        NULL COMMENT '맵 칸 y 좌표',
  defeated      BOOLEAN         NOT NULL DEFAULT FALSE COMMENT '처치 여부',
  created_at    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_session_monsters_session (session_id, defeated),
  KEY idx_session_monsters_group (session_id, monster_key, group_no),
  CONSTRAINT fk_session_monsters_session
    FOREIGN KEY (session_id) REFERENCES game_sessions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='세션별 몬스터 상태';

-- ---------------------------------------------------------------------
-- 4. game_events : 행동 로그
--    이동·공격·휴식·턴 종료·퀘스트 트리거 같은 행동을 순서대로 한 줄씩 기록합니다.
--    Notion 플레이 일지와 리플레이(재생)의 원본 데이터입니다.
--    seq 는 세션 안에서의 순번이며, 같은 순번이 두 번 기록되지 않게 UNIQUE 로 막습니다.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS game_events (
  id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT 'PK',
  session_id    BIGINT UNSIGNED NOT NULL COMMENT 'game_sessions.id',
  seq           INT UNSIGNED    NOT NULL COMMENT '세션 내 순번 (1부터 증가)',
  round_no      SMALLINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '발생 라운드',
  turn_no       SMALLINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '발생 턴',
  actor_type    ENUM('hero','monster','overlord','system') NOT NULL COMMENT '행동 주체 종류',
  actor_key     VARCHAR(64)     NULL COMMENT '행동 주체 키 (영웅·몬스터 JSON 키 등)',
  event_type    VARCHAR(32)     NOT NULL COMMENT 'move / attack / rest / turn_end / quest_trigger 등',
  payload       JSON            NULL COMMENT '행동 상세 (주사위 결과, 피해, 이동 경로 등)',
  created_at    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_game_events_seq (session_id, seq),
  KEY idx_game_events_type (session_id, event_type),
  CONSTRAINT fk_game_events_session
    FOREIGN KEY (session_id) REFERENCES game_sessions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='행동 로그 (Notion 플레이 일지 · 리플레이 원본)';

-- ---------------------------------------------------------------------
-- 5. rule_chunks : 룰북·퀘스트 북 원문 조각
--    RAG(Rule Master)용으로 룰북·퀘스트 북을 조항·카드 단위로 나눈 조각과
--    출처(문서, 페이지, 섹션)를 저장합니다.
--    키워드 검색용 FULLTEXT 인덱스는 한국어·영어를 함께 다루기 위해 ngram 파서를 씁니다.
--    임베딩 벡터 자체는 로컬 벡터 저장소에 두고, embedding_ref 에 그 저장소의 ID만 둡니다.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS rule_chunks (
  id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT 'PK',
  source_doc    ENUM('rulebook','quest_book','faq','card','other') NOT NULL COMMENT '출처 문서 종류',
  source_title  VARCHAR(128)    NOT NULL DEFAULT '' COMMENT '출처 문서명·카드명 (없으면 빈 문자열: UNIQUE 중복 방지)',
  page_no       SMALLINT UNSIGNED NULL COMMENT '원문 페이지',
  section       VARCHAR(255)    NULL COMMENT '섹션(조항) 제목',
  chunk_index   INT UNSIGNED    NOT NULL DEFAULT 0 COMMENT '문서 안에서의 청크 순번',
  content       TEXT            NOT NULL COMMENT '청크 본문',
  embedding_ref VARCHAR(128)    NULL COMMENT '로컬 벡터 저장소의 임베딩 ID (선택)',
  created_at    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_rule_chunks_pos (source_doc, source_title, chunk_index),
  KEY idx_rule_chunks_source (source_doc, page_no),
  FULLTEXT KEY ft_rule_chunks_content (content) WITH PARSER ngram
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='룰북·퀘스트 북 청크 (RAG · FULLTEXT 검색)';

-- ---------------------------------------------------------------------
-- 6. overlord_logs : 오버로드 LLM 호출 기록
--    모델명, 어댑터(base/lora), 프롬프트, 원본 출력, 파싱한 JSON,
--    JSON 유효 여부, 룰 준수 여부, 응답 시간, 토큰 수를 기록합니다.
--    PoC-4·PoC-6 의 Base vs LoRA JSON 성공률·규칙 준수율 측정 자료로 씁니다.
--    세션과 무관한 PoC 호출도 남길 수 있게 session_id 는 NULL 을 허용하고,
--    세션이 삭제돼도 실험 기록은 남도록 ON DELETE SET NULL 로 둡니다.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS overlord_logs (
  id              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT 'PK',
  session_id      BIGINT UNSIGNED NULL COMMENT 'game_sessions.id (PoC 단독 호출은 NULL)',
  model_name      VARCHAR(128)    NOT NULL COMMENT '모델명 (예: Qwen3.5-4B)',
  adapter         ENUM('base','lora') NOT NULL DEFAULT 'base' COMMENT '기본 모델 / LoRA 어댑터',
  prompt_summary  VARCHAR(500)    NULL COMMENT '프롬프트 요약',
  prompt_text     MEDIUMTEXT      NULL COMMENT '실제 입력 프롬프트 전체',
  raw_output      MEDIUMTEXT      NULL COMMENT '모델 원본 출력',
  parsed_json     JSON            NULL COMMENT '파싱에 성공한 행동 JSON',
  json_valid      BOOLEAN         NOT NULL DEFAULT FALSE COMMENT 'JSON 스키마 유효 여부',
  rule_ok         BOOLEAN         NULL COMMENT '룰 준수 여부 (검증 전이면 NULL)',
  latency_ms      INT UNSIGNED    NULL COMMENT '응답 시간(ms)',
  prompt_tokens   INT UNSIGNED    NULL COMMENT '입력 토큰 수',
  completion_tokens INT UNSIGNED  NULL COMMENT '출력 토큰 수',
  created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_overlord_logs_session (session_id),
  KEY idx_overlord_logs_adapter (adapter, json_valid),
  CONSTRAINT fk_overlord_logs_session
    FOREIGN KEY (session_id) REFERENCES game_sessions (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='오버로드 LLM 입출력 · PoC 지표 기록';

-- ---------------------------------------------------------------------
-- 7. notion_sync : Notion 플레이 일지 동기화 상태 (선택)
--    세션별로 Notion 페이지 ID, 동기화 상태, 마지막 동기화 시각, 오류 메시지를 기록합니다.
--    전송 실패 시 재전송 대상을 찾는 데 씁니다.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS notion_sync (
  id              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT 'PK',
  session_id      BIGINT UNSIGNED NOT NULL COMMENT 'game_sessions.id',
  notion_page_id  VARCHAR(64)     NULL COMMENT 'Notion 플레이 일지 페이지 ID',
  status          ENUM('pending','synced','failed') NOT NULL DEFAULT 'pending' COMMENT '동기화 상태',
  last_synced_at  DATETIME        NULL COMMENT '마지막 동기화 성공 시각',
  error_message   TEXT            NULL COMMENT '마지막 실패 오류 메시지',
  created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_notion_sync_session (session_id),
  KEY idx_notion_sync_status (status),
  CONSTRAINT fk_notion_sync_session
    FOREIGN KEY (session_id) REFERENCES game_sessions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Notion 플레이 일지 동기화 상태 (선택)';
