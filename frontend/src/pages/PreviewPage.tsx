import React, { useMemo, useState } from "react";
import {
  BookOpen,
  ClipboardCheck,
  Compass,
  Crown,
  Eye,
  Flame,
  History,
  QrCode,
  ScrollText,
  Skull,
  Smartphone,
  Swords,
  Volume2,
  Wifi,
  X,
} from "lucide-react";
import { BoardGrid } from "../components/BoardGrid";
import { GameOverModal } from "../components/GameOverModal";
import { HeroActionPanel } from "../components/HeroActionPanel";
import { OverlordFeed } from "../components/OverlordFeed";
import { QrJoinModal } from "../components/QrJoinModal";
import { RuleMasterPanel } from "../components/RuleMasterPanel";
import { SetupGuideModal } from "../components/SetupGuideModal";
import { computeReachableCells } from "../lib/gameHelpers";
import mockDataRaw from "../lib/mockPreviewData.json";
import { speakKorean } from "../lib/tts";
import type {
  GameState,
  OverlordDecision,
  SessionSnapshot,
  StaticCatalog,
} from "../lib/types";

type PreviewView =
  | "lobby"
  | "board_hero"
  | "board_overlord"
  | "board_rag"
  | "modal_setup"
  | "modal_qr"
  | "modal_gameover"
  | "mobile_player";

const MOCK_DATA = mockDataRaw as unknown as {
  catalog: StaticCatalog;
  snapshot: SessionSnapshot;
};

const SAMPLE_DECISIONS: OverlordDecision[] = [
  {
    monster_id: "ettin_1",
    candidate_id: "ettin_1:move_hero:6,5",
    reason: "에틴 마울러가 중앙 교차로로 전진해 굶주린 그리스반을 압박합니다.",
    dialogue: "어리석은 침입자들아, 이 숲에서 살아 나갈 생각은 버려라!",
    source: "llm",
    retries: 0,
    latency_ms: 4120,
  },
  {
    monster_id: "goblin_archer_1",
    candidate_id: "goblin_archer_1:move_attack:9,5",
    reason: "고블린 궁수 두목이 사거리를 확보하고 원거리 공격을 가합니다.",
    dialogue: "화살 비를 퍼부어라! 한 놈도 보내지 마라!",
    source: "llm",
    retries: 0,
    latency_ms: 3480,
  },
];

const VIEW_TABS: Array<{ id: PreviewView; label: string }> = [
  { id: "lobby", label: "1. 로비 (S1)" },
  { id: "board_hero", label: "2. 보드·원정대" },
  { id: "board_overlord", label: "3. 보드·군주+배너" },
  { id: "board_rag", label: "4. 보드·룰 고서" },
  { id: "modal_setup", label: "5. 세팅 가이드 (S2)" },
  { id: "modal_qr", label: "6. 영웅별 QR (S1)" },
  { id: "modal_gameover", label: "7. 게임 종료 (S6)" },
  { id: "mobile_player", label: "8. 모바일 뷰 (390px)" },
];

export const PreviewPage: React.FC = () => {
  const catalog = MOCK_DATA.catalog;
  const [view, setView] = useState<PreviewView>("board_hero");
  const [state, setState] = useState<GameState>(() => {
    const cloned: GameState = JSON.parse(JSON.stringify(MOCK_DATA.snapshot.state));
    // 데모 몰입감을 위해 약간 전투가 진행된 상태로 설정
    cloned.round = 2;
    cloned.overlord_fatigue_tokens = 2;
    if (cloned.heroes.grisban_the_thirsty) {
      cloned.heroes.grisban_the_thirsty.damage = 3;
      cloned.heroes.grisban_the_thirsty.fatigue = 1;
    }
    cloned.actions_left = 2;
    const mauler = Object.values(cloned.monsters).find((m) => m.is_mauler);
    if (mauler) mauler.damage = 4;
    return cloned;
  });

  const [selectedHeroId, setSelectedHeroId] = useState("grisban_the_thirsty");
  const [oneClickMove, setOneClickMove] = useState(true);
  const [movePath, setMovePath] = useState<[number, number][]>([]);
  const [selectedTargetId, setSelectedTargetId] = useState<string | null>(
    Object.keys(MOCK_DATA.snapshot.state.monsters)[0] || null
  );
  const [ttsEnabled, setTtsEnabled] = useState(true);
  const [mobileTab, setMobileTab] = useState<"play" | "rag">("play");
  const [toast, setToast] = useState<string | null>(null);

  const reachableCells = useMemo(() => {
    const activeHero = state.active ? state.heroes[state.active] : undefined;
    return computeReachableCells(catalog.map.cells, state, activeHero);
  }, [catalog.map.cells, state]);

  const showToast = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 2200);
  };

  const handleMockAction = async (action: Record<string, unknown>) => {
    const type = String(action.type || "");
    if (type === "move" && Array.isArray(action.path) && action.path.length > 0) {
      const actor = String(action.actor || selectedHeroId);
      const dest = action.path[action.path.length - 1] as [number, number];
      setState((prev) => ({
        ...prev,
        heroes: {
          ...prev.heroes,
          [actor]: {
            ...prev.heroes[actor],
            position: dest,
          },
        },
      }));
      showToast(`미리보기 이동 적용: (${dest[0]}, ${dest[1]})`);
      return;
    }
    showToast(`미리보기 모드입니다 (${type} 동작 시뮬레이션)`);
  };

  const handleBoardCellClick = async (x: number, y: number) => {
    const reach = reachableCells.get(`${x},${y}`);
    if (oneClickMove && reach && state.active) {
      await handleMockAction({ type: "move", actor: state.active, path: reach.path });
    } else if (!oneClickMove) {
      setMovePath((prev) => [...prev, [x, y]]);
    }
  };

  const mauler = Object.values(state.monsters).find((m) => m.is_mauler);
  const maulerHp = mauler ? Math.max(0, mauler.max_health - mauler.damage) : 0;
  const maulerMax = mauler ? mauler.max_health : 0;

  const endedState: GameState = useMemo(
    () => ({
      ...state,
      phase: "ended",
      winner: "heroes",
    }),
    [state]
  );

  const sideTab: "hero" | "overlord" | "rag" =
    view === "board_overlord" ? "overlord" : view === "board_rag" ? "rag" : "hero";

  return (
    <div className="min-h-screen rpg-bg text-amber-50 flex flex-col">
      {/* 상단 UI 미리보기 스위처 바 (백엔드 불필요) */}
      <div className="sticky top-0 z-50 bg-stone-950/95 backdrop-blur border-b border-amber-500/40 px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="px-2 py-1 rounded-md bg-amber-500/20 border border-amber-400/60 text-amber-200 font-bold flex items-center gap-1">
            <Eye className="w-3.5 h-3.5" /> UI 미리보기 (오프라인)
          </span>
          {VIEW_TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setView(t.id)}
              className={`px-2.5 py-1 rounded-lg font-semibold border transition ${
                view === t.id
                  ? "bg-amber-700 border-amber-300 text-white shadow"
                  : "bg-stone-900 border-stone-700 text-stone-300 hover:text-amber-100 hover:border-amber-700"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
        <a
          href="#/"
          className="px-2.5 py-1 rounded-lg bg-stone-900 hover:bg-stone-800 border border-stone-700 text-stone-300 text-[11px]"
        >
          라이브 모드로 →
        </a>
      </div>

      {toast && (
        <div className="fixed bottom-4 right-4 z-50 px-3.5 py-2 rounded-xl bg-amber-950/95 border border-amber-400/70 text-amber-100 text-xs font-semibold shadow-2xl">
          {toast}
        </div>
      )}

      {/* VIEW 1: 로비 (S1) */}
      {view === "lobby" && (
        <div className="flex-1 p-6">
          <div className="max-w-4xl mx-auto space-y-6">
            <header className="rpg-panel rounded-2xl p-6 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <div className="w-11 h-11 rounded-xl bg-gradient-to-b from-amber-700/80 to-stone-900 border border-amber-400/50 flex items-center justify-center shrink-0">
                    <Flame className="w-6 h-6 text-amber-300 torch-glow" />
                  </div>
                  <div>
                    <div className="text-[11px] uppercase tracking-[0.22em] text-amber-400/80 font-fantasy">
                      Descent · Journeys in the Dark
                    </div>
                    <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-amber-50 font-fantasy">
                      첫 피 — 어둠의 숲길
                    </h1>
                    <p className="text-xs sm:text-sm text-amber-200/70 mt-1">
                      “에틴 마울러와 고블린 무리가 길목을 막았다. 탈출을 저지하고 숲을 지켜라.”
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2 text-[11px]">
                  <span className="px-2.5 py-1 rounded-full bg-amber-950/80 border border-amber-600/70 text-amber-200">
                    UI Mock Data
                  </span>
                </div>
              </div>
            </header>

            <div className="grid md:grid-cols-2 gap-6">
              <section className="rpg-panel rounded-2xl p-5 space-y-4">
                <div className="flex items-center gap-2">
                  <Compass className="w-5 h-5 text-amber-400" />
                  <h2 className="font-bold text-lg font-fantasy text-amber-100">
                    원정대 편성 (새 모험)
                  </h2>
                </div>
                <div className="rpg-divider" />
                <div className="space-y-2.5">
                  {[
                    { hero: "굶주린 그리스반 (전사)", cls: "광전사" },
                    { hero: "제인 페어우드 (궁수)", cls: "와일드랜더" },
                    { hero: "아브릭 알브라이트 (치유사)", cls: "디사이플" },
                  ].map((row, idx) => (
                    <div key={idx} className="grid grid-cols-2 gap-2">
                      <div className="bg-stone-900/90 border border-amber-900/50 rounded-lg px-2.5 py-2 text-xs text-amber-50">
                        {row.hero}
                      </div>
                      <div className="bg-stone-900/90 border border-amber-900/50 rounded-lg px-2.5 py-2 text-xs text-amber-50">
                        {row.cls}
                      </div>
                    </div>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={() => setView("board_hero")}
                  className="w-full py-3 rounded-xl bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-400/60 font-bold text-sm text-amber-50 shadow font-fantasy"
                >
                  ⚔️ 첫 피 모험 시작하기 (3인 원정대)
                </button>
              </section>

              <section className="rpg-panel rounded-2xl p-5 space-y-4">
                <h2 className="font-bold text-lg font-fantasy text-amber-100 flex items-center gap-2">
                  <ScrollText className="w-5 h-5 text-amber-400" /> 모험 일지 이어하기
                </h2>
                <div className="rpg-divider" />
                <div className="space-y-2">
                  {[
                    { id: 7, round: 2, side: "영웅들의 차례", status: "진행 중" },
                    { id: 6, round: 4, side: "어둠의 군주 차례", status: "진행 중" },
                  ].map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => setView("board_hero")}
                      className="w-full flex items-center justify-between px-3 py-2.5 rounded-xl rpg-card hover:border-amber-500/60 text-left text-xs transition"
                    >
                      <div>
                        <div className="font-bold text-amber-100 font-fantasy">
                          모험 #{s.id} · 첫 피 (First Blood)
                        </div>
                        <div className="text-stone-400 mt-0.5">
                          제 {s.round} 라운드 · {s.side} · {s.status}
                        </div>
                      </div>
                      <span className="text-amber-300 font-semibold">이어하기 →</span>
                    </button>
                  ))}
                </div>
              </section>
            </div>

            <section className="rpg-panel rounded-2xl p-5 space-y-3">
              <h2 className="font-bold text-base font-fantasy text-amber-100 flex items-center gap-2">
                <BookOpen className="w-4 h-4 text-amber-400" /> 고대의 룰 서적 (Rule Master RAG)
              </h2>
              <RuleMasterPanel />
            </section>
          </div>
        </div>
      )}

      {/* VIEW 8: 모바일 플레이어 뷰 (390px 스마트폰 프레임 시뮬레이션) */}
      {view === "mobile_player" && (
        <div className="flex-1 flex flex-col items-center justify-start py-6 px-3 gap-3">
          <div className="text-xs text-amber-200/75 flex items-center gap-1.5">
            <Smartphone className="w-4 h-4 text-amber-400" />
            모바일 QR 플레이어 뷰 미리보기 (390px 아이폰 너비)
          </div>
          <div className="w-[390px] max-w-full rounded-[32px] border-4 border-stone-700 bg-slate-950 overflow-hidden shadow-2xl">
            <header className="bg-slate-900/95 border-b border-slate-800 px-4 py-3 flex items-center justify-between">
              <div>
                <div className="text-xs text-slate-400">세션 #7 · 라운드 {state.round}</div>
                <div className="font-bold text-sm text-white">내 영웅 차례!</div>
              </div>
              <span className="text-xs flex items-center gap-1 text-emerald-400">
                <Wifi className="w-3.5 h-3.5" /> 동기화
              </span>
            </header>

            <div className="p-3 space-y-3 max-h-[760px] overflow-y-auto">
              <div className="grid grid-cols-2 gap-1.5 bg-slate-900 p-1 rounded-xl text-xs font-bold">
                <button
                  type="button"
                  onClick={() => setMobileTab("play")}
                  className={`py-2 rounded-lg flex items-center justify-center gap-1.5 ${
                    mobileTab === "play" ? "bg-indigo-600 text-white" : "text-slate-400"
                  }`}
                >
                  <Swords className="w-4 h-4" /> 내 영웅 조작
                </button>
                <button
                  type="button"
                  onClick={() => setMobileTab("rag")}
                  className={`py-2 rounded-lg flex items-center justify-center gap-1.5 ${
                    mobileTab === "rag" ? "bg-cyan-700 text-white" : "text-slate-400"
                  }`}
                >
                  <BookOpen className="w-4 h-4" /> 룰 질문 (RAG)
                </button>
              </div>

              {mobileTab === "play" ? (
                <>
                  <HeroActionPanel
                    catalog={catalog}
                    state={state}
                    selectedHeroId={selectedHeroId}
                    oneClickMove={oneClickMove}
                    onToggleOneClickMove={() => setOneClickMove((v) => !v)}
                    reachableCount={reachableCells.size}
                    movePath={movePath}
                    onClearPath={() => setMovePath([])}
                    selectedTargetId={selectedTargetId}
                    onSelectTarget={setSelectedTargetId}
                    onAction={handleMockAction}
                    busy={false}
                  />
                  <div className="rounded-xl bg-slate-900 border border-slate-800 p-2">
                    <BoardGrid
                      catalog={catalog}
                      width={catalog.map.width}
                      height={catalog.map.height}
                      cells={catalog.map.cells}
                      state={state}
                      reachableCells={reachableCells}
                      movePath={movePath}
                      selectedTargetId={selectedTargetId}
                      onCellClick={handleBoardCellClick}
                      onMonsterClick={(m) => setSelectedTargetId(m.id)}
                      compact
                    />
                  </div>
                </>
              ) : (
                <div className="rounded-xl bg-slate-900 border border-slate-800 p-3">
                  <RuleMasterPanel />
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* VIEW 2~7: 메인 보드 + 사이드 패널 + 모달들 */}
      {view !== "lobby" && view !== "mobile_player" && (
        <>
          <header className="rpg-parchment-banner px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={() => setView("lobby")}
                className="text-xs px-2.5 py-1 rounded-lg bg-stone-900/90 hover:bg-stone-800 border border-amber-900/50 text-amber-200/80"
              >
                ← 여관(로비)
              </button>
              <div className="flex items-center gap-2">
                <Flame className="w-4 h-4 text-amber-400 torch-glow" />
                <span className="font-bold text-sm sm:text-base text-amber-100 font-fantasy">
                  첫 피 · 제 {state.round} 라운드
                </span>
                <span className="text-[11px] text-amber-300/50 font-mono">#7</span>
              </div>
              <span className="px-3 py-0.5 rounded-full text-xs font-bold border bg-emerald-950/90 text-emerald-200 border-emerald-500/60">
                ⚔️ 영웅들의 차례
              </span>
              <div className="hidden md:flex items-center gap-2 text-[11px] pl-2 border-l border-amber-900/50">
                <span className="px-2 py-0.5 rounded-md bg-stone-900/80 border border-purple-800/60 text-purple-200 flex items-center gap-1">
                  <Crown className="w-3 h-3 text-amber-300" />
                  마울러 HP {maulerHp}/{maulerMax}
                </span>
                <span className="px-2 py-0.5 rounded-md bg-stone-900/80 border border-rose-800/60 text-rose-200 flex items-center gap-1">
                  <Skull className="w-3 h-3 text-rose-400" />
                  탈출 {state.overlord_fatigue_tokens} / 5
                </span>
              </div>
            </div>

            <div className="flex items-center gap-2 text-xs">
              <button
                type="button"
                onClick={() => setView("modal_setup")}
                className="px-2.5 py-1.5 rounded-lg bg-stone-900/90 hover:bg-stone-800 border border-amber-900/50 text-amber-100 font-semibold flex items-center gap-1"
              >
                <ClipboardCheck className="w-3.5 h-3.5 text-amber-400" /> 세팅 가이드
              </button>
              <button
                type="button"
                onClick={() => setView("modal_qr")}
                className="px-3 py-1.5 rounded-lg bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-400/60 font-bold text-amber-50 flex items-center gap-1.5 shadow"
              >
                <QrCode className="w-4 h-4" /> 영웅별 QR
              </button>
            </div>
          </header>

          {view === "board_overlord" && (
            <div className="bg-gradient-to-r from-[#1a0f1f] via-[#2b1429] to-[#1a0f1f] border-b border-amber-500/35 px-4 py-2.5 flex items-center justify-between gap-3">
              <div className="flex items-center gap-3 min-w-0">
                <div className="w-8 h-8 rounded-full bg-purple-950 border border-amber-400/60 flex items-center justify-center shrink-0">
                  <Crown className="w-4 h-4 text-amber-300" />
                </div>
                <div className="min-w-0">
                  <div className="text-sm sm:text-base font-bold text-amber-100 font-fantasy truncate">
                    “어리석은 침입자들아, 이 숲에서 살아 나갈 생각은 버려라!”
                  </div>
                  <div className="text-[11px] text-purple-200/75">
                    어둠의 군세 2체 행동 완료 (미리보기 연출 배너)
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() =>
                    speakKorean("어리석은 침입자들아, 이 숲에서 살아 나갈 생각은 버려라!")
                  }
                  className="px-2.5 py-1 rounded-lg bg-purple-900/80 hover:bg-purple-800 border border-amber-400/40 text-xs text-amber-100 flex items-center gap-1"
                >
                  <Volume2 className="w-3.5 h-3.5" /> 다시 듣기
                </button>
                <button
                  type="button"
                  onClick={() => setView("board_hero")}
                  className="p-1 text-purple-300 hover:text-amber-100"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>
          )}

          <main className="flex-1 grid lg:grid-cols-[1fr_420px] gap-4 p-4 max-w-[1600px] w-full mx-auto">
            <section className="min-w-0">
              <BoardGrid
                catalog={catalog}
                width={catalog.map.width}
                height={catalog.map.height}
                cells={catalog.map.cells}
                state={state}
                reachableCells={reachableCells}
                movePath={movePath}
                selectedTargetId={selectedTargetId}
                onCellClick={handleBoardCellClick}
                onMonsterClick={(m) => {
                  setSelectedTargetId(m.id);
                  setView("board_hero");
                }}
              />
            </section>

            <aside className="rpg-panel rounded-2xl p-4 flex flex-col gap-4 h-fit">
              <div className="grid grid-cols-4 gap-1 bg-stone-950/90 border border-amber-900/40 p-1 rounded-xl text-xs font-bold">
                <button
                  type="button"
                  onClick={() => setView("board_hero")}
                  className={`py-2 rounded-lg flex items-center justify-center gap-1 transition ${
                    sideTab === "hero"
                      ? "bg-gradient-to-b from-amber-700 to-amber-900 text-amber-50 border border-amber-400/50 shadow"
                      : "text-stone-400 hover:text-amber-100"
                  }`}
                >
                  <Swords className="w-3.5 h-3.5" /> 원정대
                </button>
                <button
                  type="button"
                  onClick={() => setView("board_overlord")}
                  className={`py-2 rounded-lg flex items-center justify-center gap-1 transition ${
                    sideTab === "overlord"
                      ? "bg-gradient-to-b from-purple-800 to-purple-950 text-amber-50 border border-purple-400/50 shadow"
                      : "text-stone-400 hover:text-amber-100"
                  }`}
                >
                  <Crown className="w-3.5 h-3.5" /> 군주
                </button>
                <button
                  type="button"
                  onClick={() => setView("board_rag")}
                  className={`py-2 rounded-lg flex items-center justify-center gap-1 transition ${
                    sideTab === "rag"
                      ? "bg-gradient-to-b from-emerald-800 to-emerald-950 text-amber-50 border border-emerald-500/50 shadow"
                      : "text-stone-400 hover:text-amber-100"
                  }`}
                >
                  <BookOpen className="w-3.5 h-3.5" /> 룰 고서
                </button>
                <button
                  type="button"
                  onClick={() => setView("modal_gameover")}
                  className="py-2 rounded-lg flex items-center justify-center gap-1 text-stone-400 hover:text-amber-100"
                >
                  <History className="w-3.5 h-3.5" /> 종료화면
                </button>
              </div>

              {sideTab === "hero" && (
                <HeroActionPanel
                  catalog={catalog}
                  state={state}
                  selectedHeroId={selectedHeroId}
                  onSelectHero={(id) => {
                    setSelectedHeroId(id);
                    setMovePath([]);
                  }}
                  oneClickMove={oneClickMove}
                  onToggleOneClickMove={() => setOneClickMove((v) => !v)}
                  reachableCount={reachableCells.size}
                  movePath={movePath}
                  onClearPath={() => setMovePath([])}
                  selectedTargetId={selectedTargetId}
                  onSelectTarget={setSelectedTargetId}
                  onAction={handleMockAction}
                  busy={false}
                />
              )}

              {sideTab === "overlord" && (
                <OverlordFeed
                  state={{ ...state, phase: "overlord_turn" }}
                  decisions={SAMPLE_DECISIONS}
                  ttsEnabled={ttsEnabled}
                  onToggleTts={() => setTtsEnabled((v) => !v)}
                  onRunOverlord={async (mode) => showToast(`오버로드 미리보기 실행 (${mode})`)}
                  busy={false}
                />
              )}

              {sideTab === "rag" && <RuleMasterPanel />}
            </aside>
          </main>
        </>
      )}

      {/* 모달 미리보기들 */}
      {view === "modal_setup" && (
        <SetupGuideModal heroCount={3} onComplete={() => setView("board_hero")} />
      )}
      {view === "modal_qr" && (
        <QrJoinModal
          catalog={catalog}
          sessionId={7}
          lanIp="192.168.40.6"
          heroes={Object.values(state.heroes)}
          onClose={() => setView("board_hero")}
        />
      )}
      {view === "modal_gameover" && (
        <GameOverModal
          catalog={catalog}
          state={endedState}
          events={MOCK_DATA.snapshot.recent_events}
          onGoLobby={() => setView("lobby")}
          onDismiss={() => setView("board_hero")}
        />
      )}
    </div>
  );
};
