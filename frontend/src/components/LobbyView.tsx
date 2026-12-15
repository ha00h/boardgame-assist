import React, { useState } from "react";
import {
  BookOpen,
  ChevronDown,
  ChevronUp,
  Compass,
  Database,
  Flame,
  Heart,
  Lock,
  Map as MapIcon,
  ScrollText,
  Sparkles,
  Users,
  Wind,
  Zap,
} from "lucide-react";
import { heroNameKo } from "../lib/gameHelpers";
import type { HealthInfo, SessionListItem, StaticCatalog } from "../lib/types";
import { RuleMasterPanel } from "./RuleMasterPanel";

export interface PartySlot {
  hero_id: string;
  class_id: string;
}

interface QuestJourneyItem {
  id: string;
  chapter: string;
  titleKo: string;
  titleEn: string;
  subtitle: string;
  monstersHint: string;
  unlocked: boolean;
}

const CAMPAIGN_QUESTS: QuestJourneyItem[] = [
  {
    id: "first_blood",
    chapter: "프롤로그",
    titleKo: "첫 피",
    titleEn: "First Blood",
    subtitle: "어둠이 내려앉은 숲길, 에틴 마울러와 고블린 무리의 매복을 돌파하라.",
    monstersHint: "에틴 마울러 · 고블린 궁수",
    unlocked: true,
  },
  {
    id: "fat_goblin",
    chapter: "1막 · 제 1장",
    titleKo: "뚱뚱한 고블린",
    titleEn: "A Fat Goblin",
    subtitle: "납치된 마을 사람들을 찾아 고블린 두목 스플리그의 소굴로 잠입한다.",
    monstersHint: "부관 스플리그 · 고블린 궁수 · 동굴 거미",
    unlocked: false,
  },
  {
    id: "cardinals_plight",
    chapter: "1막 · 제 2장",
    titleKo: "추기경의 위기",
    titleEn: "The Cardinal's Plight",
    subtitle: "저주받은 유물의 흔적을 쫓아 폐허가 된 성채 깊숙이 들어간다.",
    monstersHint: "언데드 군단 · 어둠의 사제",
    unlocked: false,
  },
  {
    id: "masquerade_ball",
    chapter: "1막 · 제 3장",
    titleKo: "가면무도회",
    titleEn: "Masquerade Ball",
    subtitle: "귀족 저택에 숨어든 그림자 세력을 색출하고 음모를 저지한다.",
    monstersHint: "그림자 용 · 변장한 암살자",
    unlocked: false,
  },
];

const SESSION_STATUS_KO: Record<string, string> = {
  in_progress: "진행 중",
  active: "진행 중",
  ended: "종료됨",
  completed: "완료됨",
};

interface LobbyViewProps {
  catalog: StaticCatalog | null;
  health?: HealthInfo | null;
  party: PartySlot[];
  onChangeParty: (next: PartySlot[]) => void;
  sessions: SessionListItem[];
  busy?: boolean;
  error?: string | null;
  isPreview?: boolean;
  onStartNewGame: () => void;
  onOpenSession: (id: number) => void;
  onRefresh?: () => void;
}

export const LobbyView: React.FC<LobbyViewProps> = ({
  catalog,
  health,
  party,
  onChangeParty,
  sessions,
  busy = false,
  error = null,
  isPreview = false,
  onStartNewGame,
  onOpenSession,
  onRefresh,
}) => {
  const [questDrawerOpen, setQuestDrawerOpen] = useState(false);
  const [selectedQuestId, setSelectedQuestId] = useState("first_blood");
  const [lockedNotice, setLockedNotice] = useState<string | null>(null);

  const activeQuest =
    CAMPAIGN_QUESTS.find((q) => q.id === selectedQuestId) || CAMPAIGN_QUESTS[0];

  const handleQuestClick = (q: QuestJourneyItem) => {
    if (q.unlocked) {
      setSelectedQuestId(q.id);
      setLockedNotice(null);
      setQuestDrawerOpen(false);
    } else {
      setLockedNotice(
        `‘${q.titleKo}’ 여정은 아직 봉인되어 있습니다. 현재 MVP에서는 ‘첫 피’ 퀘스트를 플레이할 수 있습니다.`
      );
    }
  };

  const handleSetPartySize = (size: number) => {
    if (!catalog) return;
    if (size === party.length) return;
    if (size < party.length) {
      onChangeParty(party.slice(0, size));
      return;
    }
    const usedIds = new Set(party.map((p) => p.hero_id));
    const next = [...party];
    for (const h of catalog.heroes) {
      if (next.length >= size) break;
      if (usedIds.has(h.id)) continue;
      const cls = catalog.classes.find((c) => c.archetype === h.archetype);
      next.push({ hero_id: h.id, class_id: cls?.id || catalog.classes[0]?.id || "" });
      usedIds.add(h.id);
    }
    onChangeParty(next);
  };

  const selectedHeroIds = new Set(party.map((p) => p.hero_id));

  return (
    <div className="min-h-screen rpg-bg text-amber-50 p-4 sm:p-6">
      <div className="max-w-4xl mx-auto space-y-5">
        {/* 상단 여정(퀘스트) 헤더 + 클릭 시 다음 여정 목록 펼치기 */}
        <header className="rpg-panel rounded-2xl overflow-hidden">
          <div className="p-5 sm:p-6 space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="flex items-start gap-3">
                <div className="w-11 h-11 rounded-xl bg-gradient-to-b from-amber-700/80 to-stone-900 border border-amber-400/50 flex items-center justify-center shrink-0">
                  <Flame className="w-6 h-6 text-amber-300 torch-glow" />
                </div>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[11px] uppercase tracking-[0.2em] text-amber-400/80 font-fantasy">
                      Descent · Journeys in the Dark
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-emerald-950/80 border border-emerald-600/60 text-[10px] font-bold text-emerald-300">
                      {activeQuest.chapter} · 열림
                    </span>
                  </div>
                  <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-amber-50 font-fantasy mt-0.5">
                    {activeQuest.titleKo} — 어둠의 숲길
                  </h1>
                  <p className="text-xs sm:text-sm text-amber-200/75 mt-1">
                    “{activeQuest.subtitle}”
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2 text-[11px]">
                {isPreview ? (
                  <span className="px-2.5 py-1 rounded-full bg-amber-950/80 border border-amber-600/70 text-amber-200 font-semibold">
                    UI 미리보기 모드
                  </span>
                ) : (
                  health && (
                    <>
                      <span className="px-2.5 py-1 rounded-full bg-emerald-950/80 border border-emerald-700/70 text-emerald-300 flex items-center gap-1">
                        <Database className="w-3 h-3" /> {health.db_backend}
                      </span>
                      <span className="px-2.5 py-1 rounded-full bg-stone-900 border border-amber-900/50 text-amber-200/75 font-mono">
                        {health.lan_ip}
                      </span>
                    </>
                  )
                )}
              </div>
            </div>

            {/* 여정 선택 드로어 토글 바 */}
            <div className="pt-2 border-t border-amber-900/40 flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs text-stone-300 flex items-center gap-1.5">
                <MapIcon className="w-3.5 h-3.5 text-amber-400" />
                <span>
                  출현 몬스터: <b className="text-amber-200">{activeQuest.monstersHint}</b>
                </span>
              </div>
              <button
                type="button"
                onClick={() => {
                  setQuestDrawerOpen((v) => !v);
                  setLockedNotice(null);
                }}
                className="px-3 py-1.5 rounded-lg bg-stone-900/90 hover:bg-stone-800 border border-amber-700/60 text-xs font-semibold text-amber-200 flex items-center gap-1.5 transition"
              >
                <Sparkles className="w-3.5 h-3.5 text-amber-400" />
                여정(퀘스트) 목록 보기 ({CAMPAIGN_QUESTS.filter((q) => q.unlocked).length}/
                {CAMPAIGN_QUESTS.length})
                {questDrawerOpen ? (
                  <ChevronUp className="w-3.5 h-3.5" />
                ) : (
                  <ChevronDown className="w-3.5 h-3.5" />
                )}
              </button>
            </div>
          </div>

          {/* 펼쳐지는 캠페인 여정(퀘스트) 목록 */}
          {questDrawerOpen && (
            <div className="bg-stone-950/80 border-t border-amber-900/50 p-4 sm:p-5 space-y-3">
              <div className="flex items-center justify-between text-xs">
                <span className="font-bold text-amber-200 font-fantasy">
                  테리노스 캠페인 여정 지도
                </span>
                <span className="text-[11px] text-stone-400">
                  퀘스트를 완료하면 다음 여정이 순차적으로 열립니다
                </span>
              </div>

              <div className="grid sm:grid-cols-2 gap-2.5">
                {CAMPAIGN_QUESTS.map((q) => {
                  const isSelected = q.id === selectedQuestId;
                  return (
                    <button
                      key={q.id}
                      type="button"
                      onClick={() => handleQuestClick(q)}
                      className={`rounded-xl p-3 text-left border transition flex flex-col justify-between gap-1.5 ${
                        q.unlocked
                          ? isSelected
                            ? "bg-gradient-to-b from-amber-950/80 to-stone-900 border-amber-400/80 shadow"
                            : "rpg-card hover:border-amber-500/60"
                          : "bg-stone-950/70 border-stone-800/90 opacity-65 hover:opacity-85 cursor-not-allowed"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[10px] font-bold tracking-wider text-amber-400/85">
                          {q.chapter}
                        </span>
                        {q.unlocked ? (
                          <span className="px-2 py-0.5 rounded-full bg-emerald-950 border border-emerald-500/60 text-[10px] font-bold text-emerald-300">
                            {isSelected ? "선택됨" : "플레이 가능"}
                          </span>
                        ) : (
                          <span className="px-2 py-0.5 rounded-full bg-stone-900 border border-stone-700 text-[10px] text-stone-400 flex items-center gap-1">
                            <Lock className="w-2.5 h-2.5" /> 준비 중
                          </span>
                        )}
                      </div>
                      <div>
                        <div className="font-bold text-sm font-fantasy text-amber-100">
                          {q.titleKo}{" "}
                          <span className="text-[11px] font-normal text-stone-400">
                            ({q.titleEn})
                          </span>
                        </div>
                        <p className="text-[11px] text-stone-400 mt-0.5 line-clamp-2">
                          {q.subtitle}
                        </p>
                      </div>
                      <div className="text-[10px] text-amber-300/65">{q.monstersHint}</div>
                    </button>
                  );
                })}
              </div>

              {lockedNotice && (
                <div className="rounded-lg bg-amber-950/60 border border-amber-700/60 px-3 py-2 text-xs text-amber-200 flex items-center gap-1.5">
                  <Lock className="w-3.5 h-3.5 shrink-0 text-amber-400" />
                  <span>{lockedNotice}</span>
                </div>
              )}
            </div>
          )}
        </header>

        {error && (
          <div className="rounded-xl bg-rose-950/80 border border-rose-700/70 p-3 text-sm text-rose-200 flex flex-wrap items-center justify-between gap-2">
            <span>{error}</span>
            <a
              href="#/preview"
              className="px-3 py-1 rounded-lg bg-amber-700 hover:bg-amber-600 text-amber-50 text-xs font-bold"
            >
              백엔드 없이 UI 미리보기 열기 →
            </a>
          </div>
        )}

        <div className="grid md:grid-cols-2 gap-5">
          {/* 원정대 편성 (2~4인 선택 + 영웅/직업 직접 선택 + 스탯 미리보기) */}
          <section className="rpg-panel rounded-2xl p-5 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Compass className="w-5 h-5 text-amber-400" />
                <h2 className="font-bold text-lg font-fantasy text-amber-100">
                  원정대 편성
                </h2>
              </div>

              {/* 2~4인 파티 인원 선택 */}
              <div className="flex items-center gap-1 bg-stone-950/90 border border-amber-900/40 p-0.5 rounded-lg text-[11px]">
                <Users className="w-3 h-3 text-amber-400/70 ml-1.5 mr-0.5" />
                {[2, 3, 4].map((cnt) => (
                  <button
                    key={cnt}
                    type="button"
                    onClick={() => handleSetPartySize(cnt)}
                    className={`px-2 py-0.5 rounded font-bold transition ${
                      party.length === cnt
                        ? "bg-amber-700 text-amber-50"
                        : "text-stone-400 hover:text-amber-100"
                    }`}
                  >
                    {cnt}인
                  </button>
                ))}
              </div>
            </div>
            <div className="rpg-divider" />

            {catalog && (
              <div className="space-y-2.5">
                {party.map((slot, idx) => {
                  const heroMeta = catalog.heroes.find((h) => h.id === slot.hero_id);
                  const matchingClasses = catalog.classes.filter(
                    (c) => !heroMeta || c.archetype === heroMeta.archetype
                  );
                  return (
                    <div key={idx} className="rounded-xl rpg-card p-2.5 space-y-2">
                      <div className="flex items-center justify-between text-[11px] text-amber-300/75">
                        <span className="font-bold">영웅 #{idx + 1}</span>
                        {heroMeta && (
                          <span className="flex items-center gap-2 font-mono text-[10px] text-stone-300">
                            <span className="flex items-center gap-0.5 text-rose-300">
                              <Heart className="w-3 h-3" /> {heroMeta.health}
                            </span>
                            <span className="flex items-center gap-0.5 text-amber-300">
                              <Zap className="w-3 h-3" /> {heroMeta.stamina}
                            </span>
                            <span className="flex items-center gap-0.5 text-emerald-300">
                              <Wind className="w-3 h-3" /> {heroMeta.speed}
                            </span>
                          </span>
                        )}
                      </div>

                      <div className="grid grid-cols-2 gap-2">
                        <select
                          aria-label={`영웅 ${idx + 1} 선택`}
                          value={slot.hero_id}
                          onChange={(e) => {
                            const nextHero = catalog.heroes.find((h) => h.id === e.target.value);
                            const nextCls = catalog.classes.find(
                              (c) => c.archetype === nextHero?.archetype
                            );
                            onChangeParty(
                              party.map((p, i) =>
                                i === idx
                                  ? {
                                      hero_id: e.target.value,
                                      class_id: nextCls?.id || p.class_id,
                                    }
                                  : p
                              )
                            );
                          }}
                          className="bg-stone-950/90 border border-amber-900/50 rounded-lg px-2.5 py-2 text-xs text-amber-50 focus:outline-none focus:border-amber-500"
                        >
                          {catalog.heroes.map((h) => {
                            const takenElsewhere =
                              selectedHeroIds.has(h.id) && h.id !== slot.hero_id;
                            return (
                              <option key={h.id} value={h.id} disabled={takenElsewhere}>
                                {heroNameKo(catalog, { id: h.id })} ({h.archetype_ko})
                                {takenElsewhere ? " · 선택됨" : ""}
                              </option>
                            );
                          })}
                        </select>

                        <select
                          aria-label={`영웅 ${idx + 1} 직업 선택`}
                          value={slot.class_id}
                          onChange={(e) =>
                            onChangeParty(
                              party.map((p, i) =>
                                i === idx ? { ...p, class_id: e.target.value } : p
                              )
                            )
                          }
                          className="bg-stone-950/90 border border-amber-900/50 rounded-lg px-2.5 py-2 text-xs text-amber-50 focus:outline-none focus:border-amber-500"
                        >
                          {matchingClasses.map((c) => (
                            <option key={c.id} value={c.id}>
                              {c.name_ko}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            <button
              type="button"
              disabled={busy || !catalog}
              onClick={onStartNewGame}
              className="w-full py-3 rounded-xl bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-400/60 disabled:opacity-40 font-bold text-sm text-amber-50 shadow-[0_4px_14px_rgba(217,119,6,0.3)] font-fantasy tracking-wide transition"
            >
              {busy
                ? "모험을 여는 중..."
                : `⚔️ ${activeQuest.titleKo} 모험 시작하기 (${party.length}인 원정대)`}
            </button>
          </section>

          {/* 모험 일지 이어하기 */}
          <section className="rpg-panel rounded-2xl p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="font-bold text-lg font-fantasy text-amber-100 flex items-center gap-2">
                <ScrollText className="w-5 h-5 text-amber-400" /> 모험 일지 이어하기
              </h2>
              {onRefresh && (
                <button
                  type="button"
                  onClick={onRefresh}
                  className="text-xs text-amber-300/70 hover:text-amber-200"
                >
                  새로고침
                </button>
              )}
            </div>
            <div className="rpg-divider" />
            {sessions.length === 0 ? (
              <p className="text-xs text-stone-400">아직 기록된 모험이 없습니다.</p>
            ) : (
              <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                {sessions.map((s) => (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => onOpenSession(s.id)}
                    className="w-full flex items-center justify-between px-3 py-2.5 rounded-xl rpg-card hover:border-amber-500/60 text-left text-xs transition"
                  >
                    <div>
                      <div className="font-bold text-amber-100 font-fantasy">
                        모험 #{s.id} · 첫 피 (First Blood)
                      </div>
                      <div className="text-stone-400 mt-0.5">
                        제 {s.current_round} 라운드 ·{" "}
                        {s.active_side === "heroes" ? "영웅들의 차례" : "어둠의 군주 차례"} ·{" "}
                        {SESSION_STATUS_KO[s.status] || s.status}
                      </div>
                    </div>
                    <span className="text-amber-300 font-semibold">이어하기 →</span>
                  </button>
                ))}
              </div>
            )}
          </section>
        </div>

        {/* 고대의 룰 서적 */}
        <section className="rpg-panel rounded-2xl p-5 space-y-3">
          <h2 className="font-bold text-base font-fantasy text-amber-100 flex items-center gap-2">
            <BookOpen className="w-4 h-4 text-amber-400" /> 고대의 룰 서적 (Rule Master RAG)
          </h2>
          <RuleMasterPanel />
        </section>
      </div>
    </div>
  );
};
