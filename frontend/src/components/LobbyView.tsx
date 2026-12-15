import React, { useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  Compass,
  Crosshair,
  Database,
  Flame,
  Heart,
  Map as MapIcon,
  ScrollText,
  Sparkles,
  Swords,
  Users,
  Wind,
  Zap,
} from "lucide-react";
import { heroNameKo, heroShortKo } from "../lib/gameHelpers";
import type { HealthInfo, SessionListItem, StaticCatalog } from "../lib/types";
import { CAMPAIGN_NODES, CampaignMap } from "./CampaignMap";

export interface PartySlot {
  hero_id: string;
  class_id: string;
}

type LobbyStep = "entry" | "party" | "quest";
type ArchetypeId = "warrior" | "scout" | "healer" | "mage";

const ARCHETYPES: Array<{
  id: ArchetypeId;
  label: string;
  shortLabel: string;
  badgeClass: string;
  activeChipClass: string;
}> = [
  {
    id: "warrior",
    label: "전사 계열",
    shortLabel: "전사",
    badgeClass: "bg-rose-950/90 border-rose-600/70 text-rose-200",
    activeChipClass: "bg-rose-900/90 border-rose-400/80 text-rose-100 shadow",
  },
  {
    id: "scout",
    label: "궁수 계열",
    shortLabel: "궁수",
    badgeClass: "bg-emerald-950/90 border-emerald-600/70 text-emerald-200",
    activeChipClass: "bg-emerald-900/90 border-emerald-400/80 text-emerald-100 shadow",
  },
  {
    id: "healer",
    label: "치유사 계열",
    shortLabel: "치유사",
    badgeClass: "bg-indigo-950/90 border-indigo-500/70 text-indigo-200",
    activeChipClass: "bg-indigo-900/90 border-indigo-400/80 text-indigo-100 shadow",
  },
  {
    id: "mage",
    label: "마법사 계열",
    shortLabel: "마법사",
    badgeClass: "bg-amber-950/90 border-amber-500/70 text-amber-200",
    activeChipClass: "bg-amber-800/90 border-amber-300/80 text-amber-50 shadow",
  },
];

function ArchetypeIcon({ id, className = "w-3.5 h-3.5" }: { id: ArchetypeId; className?: string }) {
  switch (id) {
    case "warrior":
      return <Swords className={className} />;
    case "scout":
      return <Crosshair className={className} />;
    case "healer":
      return <Heart className={className} />;
    case "mage":
      return <Sparkles className={className} />;
  }
}

const HERO_DEFAULT_CLASS: Record<string, string> = {
  grisban_the_thirsty: "berserker",
  syndrael: "knight",
  jain_fairwood: "wildlander",
  tomble_burrowell: "thief",
  avric_albright: "disciple",
  ashrian: "spiritspeaker",
  widow_tarha: "necromancer",
  leoric_of_the_book: "runemaster",
};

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
  const [step, setStep] = useState<LobbyStep>("entry");
  const [selectedQuestId, setSelectedQuestId] = useState("first_blood");

  const activeQuest =
    CAMPAIGN_NODES.find((q) => q.id === selectedQuestId) || CAMPAIGN_NODES[0];

  const getSlotArchetype = (slot: PartySlot): ArchetypeId => {
    const hero = catalog?.heroes.find((h) => h.id === slot.hero_id);
    const arch = hero?.archetype as ArchetypeId | undefined;
    return arch || "warrior";
  };

  const activeArchetypes = new Set<ArchetypeId>(party.map(getSlotArchetype));

  const buildDefaultSlot = (arch: ArchetypeId): PartySlot | null => {
    if (!catalog) return null;
    const hero = catalog.heroes.find((h) => h.archetype === arch);
    if (!hero) return null;
    const defaultClsId =
      HERO_DEFAULT_CLASS[hero.id] ||
      catalog.classes.find((c) => c.archetype === arch)?.id ||
      "";
    return { hero_id: hero.id, class_id: defaultClsId };
  };

  // 인원(2/3/4인) 버튼 클릭 시: 4개 계열 중 해당 인원수만큼 자동 활성화 (4인이면 전체 선택)
  const handleSetPartySize = (size: number) => {
    if (!catalog) return;
    if (size === party.length) return;
    if (size < party.length) {
      onChangeParty(party.slice(0, size));
      return;
    }
    const next = [...party];
    const usedArch = new Set(next.map(getSlotArchetype));
    for (const a of ARCHETYPES) {
      if (next.length >= size) break;
      if (usedArch.has(a.id)) continue;
      const slot = buildDefaultSlot(a.id);
      if (slot) {
        next.push(slot);
        usedArch.add(a.id);
      }
    }
    onChangeParty(next);
  };

  // 계열 칩 클릭 시: 켜고 끄기 (최소 2개 ~ 최대 4개 유지)
  const handleToggleArchetype = (arch: ArchetypeId) => {
    if (!catalog) return;
    if (activeArchetypes.has(arch)) {
      if (party.length <= 2) return; // 최소 2인 유지
      onChangeParty(party.filter((slot) => getSlotArchetype(slot) !== arch));
      return;
    }
    const newSlot = buildDefaultSlot(arch);
    if (!newSlot) return;
    // ARCHETYPES 순서대로 정렬 유지
    const next = [...party, newSlot].sort((a, b) => {
      const ia = ARCHETYPES.findIndex((x) => x.id === getSlotArchetype(a));
      const ib = ARCHETYPES.findIndex((x) => x.id === getSlotArchetype(b));
      return ia - ib;
    });
    onChangeParty(next);
  };

  return (
    <div className="min-h-screen rpg-bg text-amber-50 p-4 sm:p-6 flex flex-col justify-center">
      <div className="max-w-4xl w-full mx-auto space-y-5">
        {/* 타이틀 헤더 */}
        <header className="rpg-panel rounded-2xl p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3.5">
              <div className="w-12 h-12 rounded-xl bg-gradient-to-b from-amber-700/80 to-stone-900 border border-amber-400/50 flex items-center justify-center shrink-0">
                <Flame className="w-6 h-6 text-amber-300 torch-glow" />
              </div>
              <div>
                <div className="text-[11px] uppercase tracking-[0.22em] text-amber-400/80 font-fantasy">
                  Descent · Journeys in the Dark
                </div>
                <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-amber-50 font-fantasy">
                  그림자 룬 — 어둠의 여정
                </h1>
              </div>
            </div>

            <div className="flex items-center gap-2 text-[11px]">
              {isPreview ? (
                <span className="px-2.5 py-1 rounded-full bg-amber-950/80 border border-amber-600/70 text-amber-200 font-semibold">
                  체험 모드
                </span>
              ) : (
                health && (
                  <span className="px-2.5 py-1 rounded-full bg-emerald-950/80 border border-emerald-700/70 text-emerald-300 flex items-center gap-1">
                    <Database className="w-3 h-3" /> 저장소 연결됨
                  </span>
                )
              )}
            </div>
          </div>

          {/* 새 모험 진행 단계 표시 */}
          {step !== "entry" && (
            <div className="mt-4 pt-3.5 border-t border-amber-900/40 flex flex-wrap items-center justify-between gap-2 text-xs">
              <button
                type="button"
                onClick={() => setStep(step === "quest" ? "party" : "entry")}
                className="px-2.5 py-1 rounded-lg bg-stone-900/90 hover:bg-stone-800 border border-amber-900/50 text-amber-200/85 flex items-center gap-1"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                {step === "quest" ? "원정대 다시 고르기" : "처음으로"}
              </button>

              <div className="flex items-center gap-2">
                <span
                  className={`px-2.5 py-1 rounded-full font-bold flex items-center gap-1 border ${
                    step === "party"
                      ? "bg-amber-800/90 border-amber-400/70 text-amber-50"
                      : "bg-emerald-950/80 border-emerald-600/60 text-emerald-300"
                  }`}
                >
                  {step === "quest" ? <Check className="w-3 h-3" /> : "1."} 원정대 편성
                </span>
                <ArrowRight className="w-3.5 h-3.5 text-stone-500" />
                <span
                  className={`px-2.5 py-1 rounded-full font-bold flex items-center gap-1 border ${
                    step === "quest"
                      ? "bg-amber-800/90 border-amber-400/70 text-amber-50"
                      : "bg-stone-900/80 border-stone-700 text-stone-400"
                  }`}
                >
                  2. 여정 선택
                </span>
              </div>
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
              체험 모드로 둘러보기 →
            </a>
          </div>
        )}

        {/* STEP 0: 처음인지 / 이어서인지 선택 */}
        {step === "entry" && (
          <div className="grid md:grid-cols-2 gap-5">
            <button
              type="button"
              onClick={() => setStep("party")}
              className="rpg-panel rounded-2xl p-6 text-left flex flex-col justify-between gap-6 hover:border-amber-400/70 transition group"
            >
              <div className="space-y-3">
                <div className="w-12 h-12 rounded-xl bg-gradient-to-b from-amber-600/80 to-amber-950 border border-amber-400/60 flex items-center justify-center group-hover:scale-105 transition">
                  <Swords className="w-6 h-6 text-amber-100" />
                </div>
                <div>
                  <h2 className="text-xl font-bold font-fantasy text-amber-100">
                    새 모험 시작하기
                  </h2>
                  <p className="text-xs sm:text-sm text-stone-300 mt-1.5 leading-relaxed">
                    함께 떠날 원정대(2~4인)를 편성하고, 그림자 룬 대륙의 첫 여정을 선택합니다.
                  </p>
                </div>
              </div>
              <div className="flex items-center justify-between pt-3 border-t border-amber-900/40 text-sm font-bold text-amber-300 font-fantasy">
                <span>원정대 편성으로 이동</span>
                <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition" />
              </div>
            </button>

            <section className="rpg-panel rounded-2xl p-6 flex flex-col justify-between gap-4">
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="w-10 h-10 rounded-xl bg-stone-900 border border-amber-800/60 flex items-center justify-center">
                      <ScrollText className="w-5 h-5 text-amber-400" />
                    </div>
                    <div>
                      <h2 className="text-lg font-bold font-fantasy text-amber-100">
                        모험 이어하기
                      </h2>
                      <p className="text-[11px] text-stone-400">
                        중단했던 지점부터 그대로 이어집니다
                      </p>
                    </div>
                  </div>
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
                  <div className="py-6 text-center text-xs text-stone-400">
                    아직 기록된 모험이 없습니다. 왼쪽에서 새 모험을 시작해 보세요.
                  </div>
                ) : (
                  <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                    {sessions.map((s) => (
                      <button
                        key={s.id}
                        type="button"
                        onClick={() => onOpenSession(s.id)}
                        className="w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl rpg-card hover:border-amber-500/60 text-left text-xs transition"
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
              </div>
            </section>
          </div>
        )}

        {/* STEP 1: 원정대 편성 (4가지 계열 선택 + 계열별 영웅/직업 필터링) */}
        {step === "party" && (
          <section className="rpg-panel rounded-2xl p-5 sm:p-6 space-y-5">
            {/* 헤더 + 4가지 계열 선택 + 인원(2/3/4인) */}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-3">
                <div className="flex items-center gap-2">
                  <Compass className="w-5 h-5 text-amber-400" />
                  <h2 className="font-bold text-lg font-fantasy text-amber-100">
                    1단계 · 원정대 편성
                  </h2>
                </div>

                {/* 4가지 계열 토글 칩 */}
                <div className="flex flex-wrap items-center gap-1.5">
                  {ARCHETYPES.map((a) => {
                    const active = activeArchetypes.has(a.id);
                    const disabled = active && party.length <= 2;
                    return (
                      <button
                        key={a.id}
                        type="button"
                        disabled={disabled}
                        onClick={() => handleToggleArchetype(a.id)}
                        title={
                          disabled
                            ? "최소 2개 계열을 선택해야 합니다"
                            : active
                              ? `${a.label} 제외`
                              : `${a.label} 추가`
                        }
                        className={`px-2.5 py-1 rounded-lg text-xs font-bold border flex items-center gap-1 transition ${
                          active
                            ? a.activeChipClass
                            : "bg-stone-950/80 border-stone-800 text-stone-500 hover:text-stone-200 hover:border-stone-600"
                        } ${disabled ? "cursor-not-allowed opacity-85" : ""}`}
                      >
                        <ArchetypeIcon id={a.id} className="w-3 h-3" />
                        <span>{a.shortLabel}</span>
                        {active && <Check className="w-3 h-3 opacity-85" />}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* 2인 / 3인 / 4인 빠른 선택 */}
              <div className="flex items-center gap-1 bg-stone-950/90 border border-amber-900/40 p-1 rounded-xl text-xs">
                <Users className="w-3.5 h-3.5 text-amber-400/70 ml-1.5 mr-0.5" />
                {[2, 3, 4].map((cnt) => (
                  <button
                    key={cnt}
                    type="button"
                    onClick={() => handleSetPartySize(cnt)}
                    className={`px-3 py-1 rounded-lg font-bold transition ${
                      party.length === cnt
                        ? "bg-amber-700 text-amber-50 shadow"
                        : "text-stone-400 hover:text-amber-100"
                    }`}
                  >
                    {cnt}인
                  </button>
                ))}
              </div>
            </div>

            <div className="rpg-divider" />

            {/* 계열 표기 | 영웅 선택 | 직업 선택 */}
            {catalog && (
              <div className="space-y-2.5">
                {party.map((slot, idx) => {
                  const archId = getSlotArchetype(slot);
                  const archInfo =
                    ARCHETYPES.find((a) => a.id === archId) || ARCHETYPES[0];
                  const archHeroes = catalog.heroes.filter((h) => h.archetype === archId);
                  const heroMeta = catalog.heroes.find((h) => h.id === slot.hero_id);
                  const clsMeta = catalog.classes.find((c) => c.id === slot.class_id);

                  return (
                    <div
                      key={`${archId}-${idx}`}
                      className="rounded-xl rpg-card p-3 flex flex-col sm:flex-row sm:items-center gap-3"
                    >
                      {/* 앞쪽: 계열 표기 */}
                      <div className="flex items-center justify-between sm:justify-start gap-2 sm:w-32 shrink-0 sm:border-r sm:border-amber-900/40 sm:pr-3">
                        <span
                          className={`px-2.5 py-1 rounded-lg text-xs font-bold border inline-flex items-center gap-1.5 ${archInfo.badgeClass}`}
                        >
                          <ArchetypeIcon id={archId} className="w-3.5 h-3.5" />
                          {archInfo.label}
                        </span>

                        {heroMeta && (
                          <span className="flex sm:hidden items-center gap-2 font-mono text-[11px] text-stone-300">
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

                      {/* 가운데: 고정 너비 영웅 선택 + 고정 너비 직업 배지 */}
                      <div className="flex items-center gap-2.5">
                        <select
                          aria-label={`${archInfo.label} 영웅 선택`}
                          value={slot.hero_id}
                          onChange={(e) => {
                            const nextHeroId = e.target.value;
                            const nextClsId =
                              HERO_DEFAULT_CLASS[nextHeroId] ||
                              catalog.classes.find((c) => c.archetype === archId)?.id ||
                              slot.class_id;
                            onChangeParty(
                              party.map((p, i) =>
                                i === idx
                                  ? { hero_id: nextHeroId, class_id: nextClsId }
                                  : p
                              )
                            );
                          }}
                          className="w-full sm:w-56 shrink-0 bg-stone-950/90 border border-amber-900/50 rounded-lg px-3 py-2 text-xs text-amber-50 focus:outline-none focus:border-amber-500"
                        >
                          {archHeroes.map((h) => (
                            <option key={h.id} value={h.id}>
                              {heroNameKo(catalog, { id: h.id })}
                            </option>
                          ))}
                        </select>

                        {clsMeta && (
                          <span className="w-28 text-center px-2.5 py-2 rounded-lg bg-stone-950/70 border border-amber-900/40 text-[11px] font-semibold text-amber-200/85 shrink-0">
                            {clsMeta.name_ko}
                          </span>
                        )}
                      </div>

                      {/* 오른쪽: 데스크톱 스탯 표시 */}
                      {heroMeta && (
                        <div className="hidden sm:flex items-center justify-end gap-2.5 font-mono text-[11px] text-stone-300 shrink-0 sm:ml-auto">
                          <span className="flex items-center gap-0.5 text-rose-300" title="체력">
                            <Heart className="w-3 h-3" /> {heroMeta.health}
                          </span>
                          <span className="flex items-center gap-0.5 text-amber-300" title="기력">
                            <Zap className="w-3 h-3" /> {heroMeta.stamina}
                          </span>
                          <span className="flex items-center gap-0.5 text-emerald-300" title="속도">
                            <Wind className="w-3 h-3" /> {heroMeta.speed}
                          </span>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
              <span className="text-[11px] text-stone-400">
                상단 계열 버튼을 눌러 원하는 계열({party.length}개 선택됨)을 조합할 수 있습니다.
              </span>
              <button
                type="button"
                disabled={!catalog}
                onClick={() => setStep("quest")}
                className="w-full sm:w-auto px-6 py-3 rounded-xl bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-400/60 disabled:opacity-40 font-bold text-sm text-amber-50 shadow-[0_4px_14px_rgba(217,119,6,0.3)] font-fantasy flex items-center justify-center gap-2 transition"
              >
                <span>원정대 확정 · 여정 선택하기</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </section>
        )}

        {/* STEP 2: 여정(퀘스트) 지도 선택 */}
        {step === "quest" && (
          <section className="rpg-panel rounded-2xl p-5 sm:p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <MapIcon className="w-5 h-5 text-amber-400" />
                <div>
                  <h2 className="font-bold text-lg font-fantasy text-amber-100">
                    2단계 · 떠날 여정 선택
                  </h2>
                  <p className="text-xs text-stone-400">
                    지도에서 열린 퀘스트를 확인하고 모험을 시작하세요.
                  </p>
                </div>
              </div>

              {catalog && (
                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                  {party.map((p, idx) => (
                    <span
                      key={idx}
                      className="px-2 py-0.5 rounded-full bg-stone-900 border border-amber-800/60 text-amber-200 font-semibold"
                    >
                      {heroShortKo(catalog, { id: p.hero_id })}
                    </span>
                  ))}
                </div>
              )}
            </div>
            <div className="rpg-divider" />

            <CampaignMap
              selectedQuestId={selectedQuestId}
              onSelectQuest={(qid) => setSelectedQuestId(qid)}
            />

            <div className="flex justify-end pt-2">
              <button
                type="button"
                disabled={busy || !catalog}
                onClick={onStartNewGame}
                className="w-full sm:w-auto px-7 py-3 rounded-xl bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-400/60 disabled:opacity-40 font-bold text-sm text-amber-50 shadow-[0_4px_14px_rgba(217,119,6,0.3)] font-fantasy flex items-center justify-center gap-2 transition"
              >
                <Swords className="w-4 h-4" />
                {busy
                  ? "모험을 여는 중..."
                  : `${activeQuest.titleKo} 모험 떠나기 (${party.length}인 원정대)`}
              </button>
            </div>
          </section>
        )}
      </div>
    </div>
  );
};
