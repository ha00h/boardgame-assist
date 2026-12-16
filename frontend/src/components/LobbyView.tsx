import React, { useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Check,
  ChevronLeft,
  ChevronRight,
  Crosshair,
  Database,
  Flame,
  Footprints,
  Heart,
  Map as MapIcon,
  Plus,
  ScrollText,
  Shield,
  Skull,
  Sparkles,
  Swords,
  Users,
  X,
  Zap,
} from "lucide-react";
import { setBgmScene } from "../lib/bgm";
import { heroNameKo, heroShortKo, questNameKo } from "../lib/gameHelpers";
import type { HealthInfo, SessionListItem, StaticCatalog } from "../lib/types";
import { BgmToggleButton } from "./BgmToggleButton";
import { CAMPAIGN_NODES, CampaignMap } from "./CampaignMap";
import { HeroPortrait } from "./HeroPortrait";

export interface PartySlot {
  hero_id: string;
  class_id: string;
}

type LobbyStep = "entry" | "party" | "quest";
type ArchetypeId = "warrior" | "scout" | "healer" | "mage";

const ARCHETYPES: Array<{
  id: ArchetypeId;
  label: string;
  enLabel: string;
  spotlight: string;
  borderActive: string;
  playerBadge: string;
  accentText: string;
  barColor: string;
}> = [
  {
    id: "warrior",
    label: "전사 계열",
    enLabel: "전사",
    spotlight: "radial-gradient(ellipse 80% 60% at 50% 18%, rgba(225, 29, 72, 0.34), transparent 72%)",
    borderActive: "border-rose-500/80 shadow-[0_0_24px_rgba(225,29,72,0.22)]",
    playerBadge: "bg-gradient-to-b from-rose-600 to-rose-900 border-rose-300/80 text-white",
    accentText: "text-rose-300",
    barColor: "from-rose-600 to-rose-400",
  },
  {
    id: "scout",
    label: "궁수 계열",
    enLabel: "궁수",
    spotlight: "radial-gradient(ellipse 80% 60% at 50% 18%, rgba(16, 185, 129, 0.32), transparent 72%)",
    borderActive: "border-emerald-500/80 shadow-[0_0_24px_rgba(16,185,129,0.20)]",
    playerBadge: "bg-gradient-to-b from-emerald-600 to-emerald-900 border-emerald-300/80 text-white",
    accentText: "text-emerald-300",
    barColor: "from-emerald-600 to-emerald-400",
  },
  {
    id: "healer",
    label: "치유사 계열",
    enLabel: "치유사",
    spotlight: "radial-gradient(ellipse 80% 60% at 50% 18%, rgba(99, 102, 241, 0.34), transparent 72%)",
    borderActive: "border-indigo-400/80 shadow-[0_0_24px_rgba(99,102,241,0.22)]",
    playerBadge: "bg-gradient-to-b from-indigo-600 to-indigo-900 border-indigo-300/80 text-white",
    accentText: "text-indigo-300",
    barColor: "from-indigo-500 to-sky-400",
  },
  {
    id: "mage",
    label: "마법사 계열",
    enLabel: "마법사",
    spotlight: "radial-gradient(ellipse 80% 60% at 50% 18%, rgba(245, 158, 11, 0.34), transparent 72%)",
    borderActive: "border-amber-400/80 shadow-[0_0_24px_rgba(245,158,11,0.22)]",
    playerBadge: "bg-gradient-to-b from-amber-500 to-amber-800 border-amber-200/80 text-white",
    accentText: "text-amber-300",
    barColor: "from-amber-600 to-yellow-400",
  },
];

const HERO_FLAVOR: Record<string, { title: string; classId: string }> = {
  grisban_the_thirsty: { title: "격노의 드워프", classId: "berserker" },
  syndrael: { title: "수호의 성기사", classId: "knight" },
  jain_fairwood: { title: "숲의 명사수", classId: "wildlander" },
  tomble_burrowell: { title: "그림자 도적", classId: "thief" },
  avric_albright: { title: "빛의 성직자", classId: "disciple" },
  ashrian: { title: "영혼의 교감자", classId: "spiritspeaker" },
  widow_tarha: { title: "어둠의 강령술사", classId: "necromancer" },
  leoric_of_the_book: { title: "고대 룬의 현자", classId: "runemaster" },
};

function HeroCrestArtwork({ heroId }: { heroId: string; archId: ArchetypeId }) {
  return (
    <div className="relative flex items-center justify-center my-1">
      <HeroPortrait
        heroId={heroId}
        className="w-28 h-28 sm:w-32 sm:h-32 drop-shadow-[0_8px_18px_rgba(0,0,0,0.85)]"
      />
    </div>
  );
}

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

const PARTY_FIRST = ["새벽","황혼","그림자","바람","불꽃","서리","달빛","별빛","폭풍","심연"];
const PARTY_SECOND = ["원정대","기사단","수호자","방랑자","추적자","파수꾼","맹세","등불","칼날","방패"];
function randomPartyName() {
  const a = PARTY_FIRST[Math.floor(Math.random()*PARTY_FIRST.length)];
  const b = PARTY_SECOND[Math.floor(Math.random()*PARTY_SECOND.length)];
  return `${a}의 ${b}`;
}
function partyNameOf(id: number): string {
  try { return localStorage.getItem(`party-name-${id}`) || `모험 #${id}`; } catch { return `모험 #${id}`; }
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

  useEffect(() => {
    setBgmScene("lobby");
  }, []);
  const [selectedQuestId, setSelectedQuestId] = useState("first_blood");
  const [partyName, setPartyName] = useState(() => randomPartyName());

  const activeQuest =
    CAMPAIGN_NODES.find((q) => q.id === selectedQuestId) || CAMPAIGN_NODES[0];

  const getSlotArchetype = (slot: PartySlot): ArchetypeId => {
    const hero = catalog?.heroes.find((h) => h.id === slot.hero_id);
    return (hero?.archetype as ArchetypeId) || "warrior";
  };

  const slotByArch = new Map<ArchetypeId, PartySlot>();
  for (const s of party) {
    slotByArch.set(getSlotArchetype(s), s);
  }

  const buildDefaultSlot = (arch: ArchetypeId): PartySlot | null => {
    if (!catalog) return null;
    const hero = catalog.heroes.find((h) => h.archetype === arch);
    if (!hero) return null;
    const clsId =
      HERO_FLAVOR[hero.id]?.classId ||
      catalog.classes.find((c) => c.archetype === arch)?.id ||
      "";
    return { hero_id: hero.id, class_id: clsId };
  };

  const sortPartyByArchetype = (list: PartySlot[]) =>
    [...list].sort((a, b) => {
      const ia = ARCHETYPES.findIndex((x) => x.id === getSlotArchetype(a));
      const ib = ARCHETYPES.findIndex((x) => x.id === getSlotArchetype(b));
      return ia - ib;
    });

  const handleSetPartySize = (size: number) => {
    if (!catalog || size === party.length) return;
    if (size < party.length) {
      onChangeParty(party.slice(0, size));
      return;
    }
    const next = [...party];
    for (const a of ARCHETYPES) {
      if (next.length >= size) break;
      if (slotByArch.has(a.id)) continue;
      const slot = buildDefaultSlot(a.id);
      if (slot) next.push(slot);
    }
    onChangeParty(sortPartyByArchetype(next));
  };

  const handleToggleArchetype = (arch: ArchetypeId) => {
    if (!catalog) return;
    if (slotByArch.has(arch)) {
      if (party.length <= 2) return;
      onChangeParty(party.filter((s) => getSlotArchetype(s) !== arch));
      return;
    }
    const newSlot = buildDefaultSlot(arch);
    if (!newSlot) return;
    onChangeParty(sortPartyByArchetype([...party, newSlot]));
  };

  const handleCycleHero = (arch: ArchetypeId, dir: -1 | 1) => {
    if (!catalog) return;
    const archHeroes = catalog.heroes.filter((h) => h.archetype === arch);
    const current = slotByArch.get(arch);
    if (!current || archHeroes.length <= 1) return;
    const curIdx = archHeroes.findIndex((h) => h.id === current.hero_id);
    const nextHero = archHeroes[(curIdx + dir + archHeroes.length) % archHeroes.length];
    const nextClsId =
      HERO_FLAVOR[nextHero.id]?.classId ||
      catalog.classes.find((c) => c.archetype === arch)?.id ||
      current.class_id;
    onChangeParty(
      party.map((s) =>
        getSlotArchetype(s) === arch ? { hero_id: nextHero.id, class_id: nextClsId } : s
      )
    );
  };

  // 활성 계열에 1P, 2P, 3P, 4P 번호 부여
  const playerNumberByArch = new Map<ArchetypeId, number>();
  let pNum = 1;
  for (const a of ARCHETYPES) {
    if (slotByArch.has(a.id)) {
      playerNumberByArch.set(a.id, pNum++);
    }
  }

  return (
    <div className="min-h-screen rpg-bg text-amber-50 p-4 sm:p-6 flex flex-col justify-center">
      <div className="max-w-5xl w-full mx-auto space-y-5">
        {/* 타이틀 헤더 */}
        <header className="rpg-panel rounded-2xl p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3.5">
              <div className="w-12 h-12 rounded-xl bg-gradient-to-b from-amber-700/80 to-stone-900 border border-amber-400/50 flex items-center justify-center shrink-0">
                <Flame className="w-6 h-6 text-amber-300 torch-glow" />
              </div>
              <div>
                <div className="text-[11px] tracking-[0.22em] text-amber-400/80 font-fantasy">
                  디센트 · 어둠 속의 여정
                </div>
                <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-amber-50 font-fantasy">
                  그림자 룬 — 어둠의 여정
                </h1>
              </div>
            </div>

            <div className="flex items-center gap-2 text-[11px]">
              <BgmToggleButton compact />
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

          {/* 하단 고정 바 (3개 장면 모두 헤더 높이 동일 유지) */}
          <div className="mt-4 pt-3.5 border-t border-amber-900/40 flex flex-wrap items-center justify-between gap-2 text-xs min-h-[34px]">
            {step === "entry" ? (
              <>
                <span className="text-amber-200/75 font-fantasy">
                  “테리노스 대륙의 영웅이 되어 어둠의 군주에 맞서십시오.”
                </span>
                <span className="px-2.5 py-1 rounded-full bg-stone-900/80 border border-amber-900/50 text-amber-300/80 font-semibold">
                  모험 시작 대기
                </span>
              </>
            ) : (
              <>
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
              </>
            )}
          </div>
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

        {/* STEP 0: 새 모험 vs 이어하기 (영웅 선택 화면과 동일한 고정 높이) */}
        {step === "entry" && (
          <div className="animate-card-swap grid md:grid-cols-2 gap-5 lg:h-[580px]">
            <div
              role="button"
              tabIndex={0}
              onClick={() => setStep("party")}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  setStep("party");
                }
              }}
              className="rpg-panel rounded-2xl p-6 sm:p-7 text-left flex flex-col justify-between gap-6 hover:border-amber-400/70 transition group h-full cursor-pointer"
            >
              <div className="space-y-4">
                <div className="w-14 h-14 rounded-2xl bg-gradient-to-b from-amber-600/80 to-amber-950 border border-amber-400/60 flex items-center justify-center group-hover:scale-105 transition">
                  <Swords className="w-7 h-7 text-amber-100" />
                </div>
                <div>
                  <div className="text-[11px] tracking-[0.2em] text-amber-400/75 font-fantasy">
                    새 모험
                  </div>
                  <h2 className="text-2xl font-bold font-fantasy text-amber-100 mt-0.5">
                    새 모험 시작하기
                  </h2>
                  <p className="text-sm text-stone-300 mt-2 leading-relaxed">
                    함께 떠날 원정대(2~4인)를 편성하고, 그림자 룬 대륙의 첫 여정을 선택합니다.
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-2" onClick={(e)=>e.stopPropagation()}>
                <span className="text-xs text-amber-200 font-bold shrink-0">원정대 이름</span>
                <input value={partyName} onChange={(e)=>setPartyName(e.target.value)} className="flex-1 px-3 py-1.5 rounded-lg bg-stone-950 border border-amber-900/60 text-amber-50 text-sm" />
                <button type="button" onClick={(e)=>{e.stopPropagation(); setPartyName(randomPartyName());}} className="px-2 py-1.5 rounded-lg bg-stone-900 border border-amber-900/50 text-xs text-amber-200">다시 뽑기</button>
              </div>
              <div className="rounded-xl rpg-card p-4 space-y-1.5 text-xs text-stone-300">
                <div className="font-bold text-amber-200 font-fantasy">진행 순서</div>
                <div>1단계 · 4개 계열(전사·궁수·치유사·마법사)에서 영웅 선택</div>
                <div>2단계 · 그림자 룬 여정 지도에서 퀘스트 확인 후 출발</div>
              </div>

              <div className="flex items-center justify-between pt-4 border-t border-amber-900/40 text-base font-bold text-amber-300 font-fantasy">
                <span>원정대 편성으로 이동</span>
                <ArrowRight className="w-5 h-5 group-hover:translate-x-1 transition" />
              </div>
            </div>

            <section className="rpg-panel rounded-2xl p-6 sm:p-7 flex flex-col justify-between gap-4 h-full overflow-hidden">
              <div className="space-y-3 flex-1 min-h-0 flex flex-col">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <div className="w-12 h-12 rounded-xl bg-stone-900 border border-amber-800/60 flex items-center justify-center">
                      <ScrollText className="w-6 h-6 text-amber-400" />
                    </div>
                    <div>
                      <div className="text-[11px] tracking-[0.2em] text-amber-400/75 font-fantasy">
                        여정 이어하기
                      </div>
                      <h2 className="text-xl font-bold font-fantasy text-amber-100">
                        모험 이어하기
                      </h2>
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
                  <div className="flex-1 flex items-center justify-center text-center text-xs text-stone-400">
                    아직 기록된 모험이 없습니다. 왼쪽에서 새 모험을 시작해 보세요.
                  </div>
                ) : (
                  <div className="space-y-2.5 flex-1 overflow-y-auto pr-1">
                    {sessions.map((s) => (
                      <button
                        key={s.id}
                        type="button"
                        onClick={() => onOpenSession(s.id)}
                        className="w-full flex items-center justify-between px-4 py-3 rounded-xl rpg-card hover:border-amber-500/60 text-left text-xs transition"
                      >
                        <div>
                          <div className="font-bold text-sm text-amber-100 font-fantasy">
                            {partyNameOf(s.id)} · {questNameKo(s.quest_id)}
                          </div>
                          <div className="text-stone-400 mt-0.5">
                            제 {s.current_round} 라운드 ·{" "}
                            {s.active_side === "heroes" ? "영웅들의 차례" : "어둠의 군주 차례"} ·{" "}
                            {SESSION_STATUS_KO[s.status] || "진행 중"}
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

        {/* STEP 1: 아케이드 RPG 스타일 고정 4열 영웅 선택 스테이지 (기준 높이 lg:h-[580px]) */}
        {step === "party" && (
          <section className="rpg-panel animate-card-swap rounded-2xl p-5 sm:p-6 flex flex-col justify-between gap-4 lg:h-[580px]">
            {/* 상단 타이틀 + 2/3/4인 빠른 버튼 */}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="text-[10px] tracking-[0.2em] text-amber-400/75 font-fantasy">
                  영웅 선택 · {party.length}인 준비 완료
                </div>
                <h2 className="font-bold text-xl font-fantasy text-amber-100">
                  원정대 영웅 선택
                </h2>
              </div>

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

            {/* 고정 4열 영웅 단상 (2/3/4인 선택 시에도 창 높이 고정!) */}
            {catalog && (
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
                {ARCHETYPES.map((arch) => {
                  const slot = slotByArch.get(arch.id);
                  const isActive = Boolean(slot);
                  const playerNo = playerNumberByArch.get(arch.id);
                  const archHeroes = catalog.heroes.filter((h) => h.archetype === arch.id);
                  const previewHero = slot
                    ? catalog.heroes.find((h) => h.id === slot.hero_id) || archHeroes[0]
                    : archHeroes[0];
                  const clsId = slot
                    ? slot.class_id
                    : (previewHero && HERO_FLAVOR[previewHero.id]?.classId) || "";
                  const clsMeta = catalog.classes.find((c) => c.id === clsId);
                  const flavor = previewHero ? HERO_FLAVOR[previewHero.id] : undefined;

                  return (
                    <div
                      key={arch.id}
                      style={{ backgroundImage: isActive ? arch.spotlight : undefined }}
                      className={`relative rounded-2xl border p-4 flex flex-col justify-between min-h-[388px] transition-all duration-200 ${
                        isActive
                          ? `bg-stone-950/90 ${arch.borderActive}`
                          : "bg-stone-950/55 border-stone-800/90 opacity-65 hover:opacity-90"
                      }`}
                    >
                      {/* 상단: 1P~4P 배지 + 참가 해제 버튼 */}
                      <div className="flex items-center justify-between">
                        {isActive ? (
                          <span
                            className={`px-2.5 py-0.5 rounded-md text-xs font-extrabold border font-fantasy tracking-wider shadow ${arch.playerBadge}`}
                          >
                            {playerNo}P
                          </span>
                        ) : (
                          <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-stone-900 border border-stone-700 text-stone-500">
                            대기
                          </span>
                        )}

                        <span className={`text-[10px] font-extrabold tracking-widest ${arch.accentText}`}>
                          {arch.enLabel}
                        </span>

                        {isActive && party.length > 2 ? (
                          <button
                            type="button"
                            onClick={() => handleToggleArchetype(arch.id)}
                            title={`${arch.label} 제외`}
                            className="p-1 rounded-md text-stone-400 hover:text-rose-300 hover:bg-stone-900 transition"
                          >
                            <X className="w-3.5 h-3.5" />
                          </button>
                        ) : (
                          <span className="w-5" />
                        )}
                      </div>

                      {/* 중앙: 영웅 문장/초상 영역 + 좌우 교체 화살표 */}
                      <div className="flex flex-col items-center text-center my-1">
                        <div className="text-[11px] font-bold text-stone-400">{arch.label}</div>

                        <div className="w-full flex items-center justify-between gap-1">
                          <button
                            type="button"
                            disabled={!isActive}
                            onClick={() => handleCycleHero(arch.id, -1)}
                            aria-label={`${arch.label} 이전 영웅`}
                            className={`p-1.5 rounded-full border transition ${
                              isActive
                                ? "bg-stone-900/90 border-amber-700/60 text-amber-200 hover:bg-amber-900/60"
                                : "opacity-0 pointer-events-none"
                            }`}
                          >
                            <ChevronLeft className="w-4 h-4" />
                          </button>

                          <div className={isActive ? "" : "grayscale opacity-60"}>
                            {previewHero && (
                              <HeroCrestArtwork heroId={previewHero.id} archId={arch.id} />
                            )}
                          </div>

                          <button
                            type="button"
                            disabled={!isActive}
                            onClick={() => handleCycleHero(arch.id, 1)}
                            aria-label={`${arch.label} 다음 영웅`}
                            className={`p-1.5 rounded-full border transition ${
                              isActive
                                ? "bg-stone-900/90 border-amber-700/60 text-amber-200 hover:bg-amber-900/60"
                                : "opacity-0 pointer-events-none"
                            }`}
                          >
                            <ChevronRight className="w-4 h-4" />
                          </button>
                        </div>

                        {/* 영웅 이름 · 직업 · 부제 (더 크고 또렷하게) */}
                        {previewHero && (
                          <div className="space-y-1 mt-1.5">
                            <div className="font-bold text-lg font-fantasy text-amber-50 leading-snug">
                              {heroNameKo(catalog, { id: previewHero.id })}
                            </div>
                            <div className="flex items-center justify-center gap-1.5 text-xs">
                              {clsMeta && (
                                <span className={`font-bold ${arch.accentText}`}>
                                  {clsMeta.name_ko}
                                </span>
                              )}
                              {flavor && (
                                <span className="text-stone-300/80">· {flavor.title}</span>
                              )}
                            </div>
                          </div>
                        )}
                      </div>

                      {/* 하단: 활성 시 큼직한 3칸 스탯 HUD / 비활성 시 원정대 합류 버튼 */}
                      {isActive && previewHero ? (
                        <div className="pt-3 border-t border-amber-900/40 space-y-2.5">
                          <div className="h-2 w-full rounded-full bg-stone-900 overflow-hidden border border-stone-800">
                            <div
                              className={`h-full bg-gradient-to-r ${arch.barColor}`}
                              style={{ width: `${Math.min(100, (previewHero.health / 14) * 100)}%` }}
                            />
                          </div>
                          <div className="grid grid-cols-3 gap-1.5 text-center">
                            <div className="rounded-lg bg-stone-900/90 border border-rose-900/50 py-1.5 px-1">
                              <div className="text-[10px] text-rose-300/90 font-semibold flex items-center justify-center gap-0.5">
                                <Heart className="w-3 h-3" /> 체력
                              </div>
                              <div className="text-base font-extrabold font-mono text-amber-50 leading-tight mt-0.5">
                                {previewHero.health}
                              </div>
                            </div>
                            <div className="rounded-lg bg-stone-900/90 border border-amber-900/50 py-1.5 px-1">
                              <div className="text-[10px] text-amber-300/90 font-semibold flex items-center justify-center gap-0.5">
                                <Zap className="w-3 h-3" /> 기력
                              </div>
                              <div className="text-base font-extrabold font-mono text-amber-50 leading-tight mt-0.5">
                                {previewHero.stamina}
                              </div>
                            </div>
                            <div className="rounded-lg bg-stone-900/90 border border-emerald-900/50 py-1.5 px-1">
                              <div className="text-[10px] text-emerald-300/90 font-semibold flex items-center justify-center gap-0.5">
                                <Footprints className="w-3 h-3" /> 이동
                              </div>
                              <div className="text-base font-extrabold font-mono text-amber-50 leading-tight mt-0.5">
                                {previewHero.speed}
                              </div>
                            </div>
                          </div>
                        </div>
                      ) : (
                        <button
                          type="button"
                          onClick={() => handleToggleArchetype(arch.id)}
                          className="mt-2 w-full py-3.5 rounded-xl bg-stone-900/95 hover:bg-stone-800 border-2 border-stone-600/80 hover:border-amber-400/70 text-sm font-extrabold tracking-wider text-stone-200 hover:text-amber-100 flex items-center justify-center gap-1.5 shadow-inner transition font-fantasy"
                        >
                          <Plus className="w-4 h-4 text-amber-400" />
                          원정대 합류
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <span className="text-[11px] text-stone-400">
                각 계열 카드의 <b className="text-amber-200">◀ ▶</b> 버튼으로 영웅을 바꾸고, 빈 슬롯의{" "}
                <b className="text-amber-200">원정대 합류</b>로 인원을 조정하세요.
              </span>
              <button
                type="button"
                disabled={!catalog}
                onClick={() => setStep("quest")}
                className="w-full sm:w-auto px-7 py-3 rounded-xl bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-400/60 disabled:opacity-40 font-bold text-sm text-amber-50 shadow-[0_4px_14px_rgba(217,119,6,0.3)] font-fantasy flex items-center justify-center gap-2 transition"
              >
                <span>원정대 확정 · 여정 선택하기</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </section>
        )}

        {/* STEP 2: 여정(퀘스트) 지도 선택 (영웅 선택 화면과 동일한 고정 높이 lg:h-[580px]) */}
        {step === "quest" && (
          <section className="rpg-panel animate-card-swap rounded-2xl p-5 sm:p-6 flex flex-col gap-3 lg:h-[580px] overflow-hidden">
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
              onStartPrologue={() => { try { localStorage.setItem("party-name-pending", partyName); } catch {} onStartNewGame(); }}
              partyCount={party.length}
              busy={busy}
            />
          </section>
        )}
      </div>
    </div>
  );
};
