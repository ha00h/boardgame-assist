import React, { useEffect, useMemo, useState } from "react";
import {
  BookOpen,
  ClipboardCheck,
  Crown,
  Eye,
  Flame,
  History,
  QrCode,
  Skull,
  Smartphone,
  Swords,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import { BgmToggleButton } from "../components/BgmToggleButton";
import { BoardGrid } from "../components/BoardGrid";
import {
  buildCombatClashFromAction,
  CombatClashModal,
  type CombatClashData,
} from "../components/CombatClashModal";
import { GameOverModal } from "../components/GameOverModal";
import { HeroActionPanel } from "../components/HeroActionPanel";
import { LobbyView, type PartySlot } from "../components/LobbyView";
import { MobilePlayerView } from "../components/MobilePlayerView";
import { OverlordFeed } from "../components/OverlordFeed";
import { PartyOverviewPanel } from "../components/PartyOverviewPanel";
import { QrJoinModal } from "../components/QrJoinModal";
import { RuleMasterPanel } from "../components/RuleMasterPanel";
import { SetupGuideModal } from "../components/SetupGuideModal";
import { setBgmScene } from "../lib/bgm";
import { actionTypeKo, computeReachableCells } from "../lib/gameHelpers";
import mockDataRaw from "../lib/mockPreviewData.json";
import { speakKorean, stopSpeaking } from "../lib/tts";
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
  | "mobile_player"
  | "tablet_player";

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
  { id: "tablet_player", label: "9. 태블릿 뷰 (1024px)" },
];

function createInitialPreviewState(): GameState {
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
}

export const PreviewPage: React.FC = () => {
  const catalog = MOCK_DATA.catalog;
  const [view, setView] = useState<PreviewView>("lobby");
  const [party, setParty] = useState<PartySlot[]>([
    { hero_id: "grisban_the_thirsty", class_id: "berserker" },
    { hero_id: "jain_fairwood", class_id: "wildlander" },
    { hero_id: "avric_albright", class_id: "disciple" },
  ]);
  const [state, setState] = useState<GameState>(() => createInitialPreviewState());

  const [selectedHeroId, setSelectedHeroId] = useState("grisban_the_thirsty");
  const [oneClickMove, setOneClickMove] = useState(true);
  const [movePath, setMovePath] = useState<[number, number][]>([]);
  const [selectedTargetId, setSelectedTargetId] = useState<string | null>(
    Object.keys(MOCK_DATA.snapshot.state.monsters)[0] || null
  );
  const [ttsEnabled, setTtsEnabled] = useState(true);
  const [directControlOpen, setDirectControlOpen] = useState(false);
  const [combatClash, setCombatClash] = useState<CombatClashData | null>(null);
  const [previewDefensePending, setPreviewDefensePending] = useState<boolean>(false);
  const [previewMobileOutcome, setPreviewMobileOutcome] = useState<"none" | "heroes" | "overlord">("none");
  const [overlordBusy, setOverlordBusy] = useState(false);
  const [previewDecisions, setPreviewDecisions] = useState<OverlordDecision[]>(SAMPLE_DECISIONS);
  const [bannerInfo, setBannerInfo] = useState({
    dialogue: "어리석은 침입자들아, 이 숲에서 살아 나갈 생각은 버려라!",
    summary: "우측 '어둠의 군주 턴 실행'을 누르면 말 이동·공격·음성 연출을 바로 볼 수 있습니다.",
  });
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    if (view === "lobby") setBgmScene("lobby");
    else if (view === "board_overlord") setBgmScene("overlord_turn");
    else if (view === "modal_gameover") setBgmScene("victory");
    else setBgmScene("hero_turn");
  }, [view]);

  const runPreviewOverlordSimulation = async () => {
    if (overlordBusy) return;
    setOverlordBusy(true);
    // 이미 한 번 시뮬레이션했다면 초기 배치로 되돌린 뒤 다시 재생
    setState(createInitialPreviewState());
    setPreviewDecisions([]);
    setBannerInfo({
      dialogue: "어둠의 군주가 전장을 살피며 계략을 짜고 있습니다...",
      summary: "에틴 마울러와 고블린 궁수 부대 행동 계산 중",
    });

    await new Promise((r) => setTimeout(r, 850));

    // 1단계: 에틴 마울러 중앙 통로(x=6..7, y=3..4)로 적법한 2×2 이동(이동력 3) + 1차 대사 & 음성
    setState((prev) => {
      const next: GameState = JSON.parse(JSON.stringify(prev));
      if (next.monsters.ettin_1) {
        next.monsters.ettin_1.position = [6, 3];
        next.monsters.ettin_1.cells = [
          [6, 3],
          [7, 3],
          [6, 4],
          [7, 4],
        ];
      }
      return next;
    });
    setPreviewDecisions([SAMPLE_DECISIONS[0]]);
    setBannerInfo({
      dialogue: SAMPLE_DECISIONS[0].dialogue,
      summary: "1/2 · 에틴 마울러가 중앙 교차로로 전진해 굶주린 그리스반을 압박합니다.",
    });
    if (ttsEnabled) speakKorean(SAMPLE_DECISIONS[0].dialogue);

    await new Promise((r) => setTimeout(r, 3400));

    // 2단계: 고블린 궁수 두목 전진 사격(그리스반 피해 +2) + 부하 출구 이동 + 탈출 게이지 상승
    setState((prev) => {
      const next: GameState = JSON.parse(JSON.stringify(prev));
      if (next.monsters.goblin_archer_4) {
        next.monsters.goblin_archer_4.position = [8, 5];
        next.monsters.goblin_archer_4.cells = [[8, 5]];
      }
      if (next.monsters.goblin_archer_1) {
        next.monsters.goblin_archer_1.position = [6, 5];
        next.monsters.goblin_archer_1.cells = [[6, 5]];
      }
      if (next.heroes.grisban_the_thirsty) {
        next.heroes.grisban_the_thirsty.damage = Math.min(
          next.heroes.grisban_the_thirsty.max_health - 1,
          next.heroes.grisban_the_thirsty.damage + 2
        );
      }
      next.overlord_fatigue_tokens = Math.min(5, next.overlord_fatigue_tokens + 1);
      next.round = prev.round + 1;
      return next;
    });
    setPreviewDecisions(SAMPLE_DECISIONS);
    setBannerInfo({
      dialogue: SAMPLE_DECISIONS[1].dialogue,
      summary: "2/2 · 고블린 궁수 두목 사격(그리스반 피해 2) · 탈출 게이지 상승 · 다음 라운드 진입",
    });
    if (ttsEnabled) speakKorean(SAMPLE_DECISIONS[1].dialogue);
    showToast("어둠의 군주 턴 연출 완료! (다시 누르면 처음부터 재연출)");
    setOverlordBusy(false);
  };

  const toggleTts = () => {
    setTtsEnabled((v) => {
      const next = !v;
      if (!next) stopSpeaking();
      return next;
    });
  };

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
    if (type === "attack") {
      const clash = buildCombatClashFromAction(catalog, state, action, true);
      if (clash) {
        setCombatClash(clash);
        if (!clash.miss && clash.finalDamage > 0) {
          setState((prev) => {
            const next: GameState = JSON.parse(JSON.stringify(prev));
            const target = next.monsters[clash.targetId];
            if (target) {
              target.damage = Math.min(target.max_health, target.damage + clash.finalDamage);
            }
            return next;
          });
        }
        return;
      }
    }
    if (type === "defense_roll") {
      setPreviewDefensePending(false);
      const dice = Array.isArray(action.dice)
        ? (action.dice as Array<{ die: string; face: number }>)
        : [];
      const shield = dice.reduce((sum, d) => {
        const f = catalog.dice[d.die]?.faces.find((x) => x.face === d.face);
        return sum + (f?.shield || 0);
      }, 0);
      showToast(`방어 주사위 제출 완료! (총 방어 🛡${shield})`);
      return;
    }
    showToast(`미리보기 모드입니다 (${actionTypeKo(type)} 동작 시뮬레이션)`);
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

  const endedState: GameState = useMemo(() => {
    const cloned: GameState = JSON.parse(JSON.stringify(state));
    cloned.phase = "ended";
    cloned.winner = "heroes";
    if (cloned.heroes.grisban_the_thirsty) {
      cloned.heroes.grisban_the_thirsty.search_cards = ["potion_life"];
    }
    if (cloned.heroes.jain_fairwood) {
      cloned.heroes.jain_fairwood.search_cards = ["treasure_chest"];
    }
    if (cloned.heroes.avric_albright) {
      cloned.heroes.avric_albright.search_cards = ["potion_vigor"];
    }
    return cloned;
  }, [state]);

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

      {/* VIEW 1: 로비 (S1) — 실제 BoardPage와 동일한 공유 컴포넌트 */}
      {view === "lobby" && (
        <LobbyView
          catalog={catalog}
          party={party}
          onChangeParty={setParty}
          sessions={[
            {
              id: 7,
              quest_id: "first_blood",
              status: "in_progress",
              current_round: 2,
              active_side: "heroes",
              created_at: "2026-12-14",
              updated_at: "2026-12-14",
            },
            {
              id: 6,
              quest_id: "first_blood",
              status: "in_progress",
              current_round: 4,
              active_side: "overlord",
              created_at: "2026-12-14",
              updated_at: "2026-12-14",
            },
          ]}
          isPreview
          onStartNewGame={() => {
            showToast(`${party.length}인 원정대로 보드 미리보기를 엽니다.`);
            setView("board_hero");
          }}
          onOpenSession={() => setView("board_hero")}
        />
      )}

      {/* VIEW 8: 모바일 플레이어 뷰 (390px 스마트폰 프레임 시뮬레이션) */}
      {view === "mobile_player" && (
        <div className="flex-1 flex flex-col items-center justify-start py-6 px-3 gap-3">
          <div className="text-xs text-amber-200/75 flex flex-wrap items-center justify-center gap-2">
            <span className="flex items-center gap-1.5">
              <Smartphone className="w-4 h-4 text-amber-400" />
              모바일 QR 플레이어 뷰 미리보기 (390px 아이폰 너비)
            </span>
            <button
              type="button"
              onClick={() => {
                setPreviewMobileOutcome("none");
                setPreviewDefensePending((v) => !v);
              }}
              className="px-2.5 py-1 rounded-lg bg-purple-950/90 hover:bg-purple-900 border border-purple-400/60 text-amber-100 font-bold text-[11px] transition"
            >
              🛡️ 방어 팝업
            </button>
            <button
              type="button"
              onClick={() => {
                setPreviewDefensePending(false);
                setPreviewMobileOutcome((v) => (v === "heroes" ? "none" : "heroes"));
              }}
              className="px-2.5 py-1 rounded-lg bg-emerald-950/90 hover:bg-emerald-900 border border-emerald-400/60 text-emerald-100 font-bold text-[11px] transition"
            >
              🏆 승리 팝업
            </button>
            <button
              type="button"
              onClick={() => {
                setPreviewDefensePending(false);
                setPreviewMobileOutcome((v) => (v === "overlord" ? "none" : "overlord"));
              }}
              className="px-2.5 py-1 rounded-lg bg-rose-950/90 hover:bg-rose-900 border border-rose-400/60 text-rose-100 font-bold text-[11px] transition"
            >
              💀 패배 팝업
            </button>
          </div>
          <div className="w-[390px] max-w-full rounded-[32px] border-4 border-amber-900/60 overflow-hidden shadow-2xl">
            <MobilePlayerView
              key={`mobile-${previewMobileOutcome}`}
              catalog={catalog}
              state={{
                ...state,
                ...(previewMobileOutcome !== "none"
                  ? {
                      phase: "ended" as const,
                      winner: previewMobileOutcome,
                    }
                  : {}),
                ...(previewDefensePending
                  ? {
                      defense_pending: {
                        attacker: "goblin_archer_4",
                        target: selectedHeroId,
                        attack_dice: [
                          { die: "blue", face: 4 },
                          { die: "yellow", face: 5 },
                        ],
                      },
                    }
                  : {}),
                heroes: {
                  ...state.heroes,
                  [selectedHeroId]: {
                    ...state.heroes[selectedHeroId],
                    search_cards: ["potion_life", "potion_vigor"],
                    shop_cards: ["iron_longsword"],
                  },
                },
              }}
              events={[
                ...MOCK_DATA.snapshot.recent_events,
                { type: "attack", text: "제인 페어우드가 고블린 궁수 부하를 쓰러뜨렸습니다." },
                { type: "attack", text: "굶주린 그리스반이 최후의 일격으로 에틴 마울러를 처치했습니다!" },
              ]}
              onGoLobby={() => {
                setPreviewMobileOutcome("none");
                setView("lobby");
              }}
              sessionId={7}
              heroId={selectedHeroId}
              connected
              oneClickMove={oneClickMove}
              onToggleOneClickMove={() => setOneClickMove((v) => !v)}
              reachableCells={reachableCells}
              movePath={movePath}
              onClearPath={() => setMovePath([])}
              selectedTargetId={selectedTargetId}
              onSelectTarget={setSelectedTargetId}
              onCellClick={handleBoardCellClick}
              onAction={handleMockAction}
              busy={false}
              framed
              layoutMode="mobile"
              isPreview
            />
          </div>
        </div>
      )}

      {/* VIEW 9: 태블릿 플레이어 뷰 (1024px 아이패드 가로 프레임 시뮬레이션) */}
      {view === "tablet_player" && (
        <div className="flex-1 flex flex-col items-center justify-start py-5 px-3 gap-3">
          <div className="text-xs text-amber-200/75 flex items-center gap-1.5">
            <Smartphone className="w-4 h-4 text-amber-400 rotate-90" />
            태블릿 QR 플레이어 뷰 미리보기 (1024×740 가로 · 내 영웅 전용)
          </div>
          <div className="w-[1040px] max-w-full rounded-[28px] border-4 border-amber-900/60 overflow-hidden shadow-2xl">
            <MobilePlayerView
              catalog={catalog}
              state={{
                ...state,
                heroes: {
                  ...state.heroes,
                  [selectedHeroId]: {
                    ...state.heroes[selectedHeroId],
                    search_cards: ["potion_life"],
                  },
                },
              }}
              sessionId={7}
              heroId={selectedHeroId}
              connected
              oneClickMove={oneClickMove}
              onToggleOneClickMove={() => setOneClickMove((v) => !v)}
              reachableCells={reachableCells}
              movePath={movePath}
              onClearPath={() => setMovePath([])}
              selectedTargetId={selectedTargetId}
              onSelectTarget={setSelectedTargetId}
              onCellClick={handleBoardCellClick}
              onAction={handleMockAction}
              busy={false}
              framed
              layoutMode="tablet"
              isPreview
            />
          </div>
        </div>
      )}

      {/* VIEW 2~7: 메인 보드 + 사이드 패널 + 모달들 */}
      {view !== "lobby" && view !== "mobile_player" && view !== "tablet_player" && (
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
              <span
                className={`px-3 py-0.5 rounded-full text-xs font-bold border ${
                  view === "board_overlord"
                    ? "bg-purple-950/90 text-purple-200 border-purple-500/60"
                    : "bg-emerald-950/90 text-emerald-200 border-emerald-500/60"
                }`}
              >
                {view === "board_overlord" ? "👑 어둠의 군주 차례" : "⚔️ 영웅들의 차례"}
              </span>
              <div className="hidden md:flex items-center gap-2 text-[11px] pl-2 border-l border-amber-900/50">
                <span className="px-2 py-0.5 rounded-md bg-stone-900/80 border border-purple-800/60 text-purple-200 flex items-center gap-1">
                  <Crown className="w-3 h-3 text-amber-300" />
                  마울러 체력 {maulerHp}/{maulerMax}
                </span>
                <span className="px-2 py-0.5 rounded-md bg-stone-900/80 border border-rose-800/60 text-rose-200 flex items-center gap-1">
                  <Skull className="w-3 h-3 text-rose-400" />
                  탈출 {state.overlord_fatigue_tokens} / 5
                </span>
              </div>
            </div>

            <div className="flex items-center gap-2 text-xs">
              <BgmToggleButton />
              <button
                type="button"
                onClick={toggleTts}
                title={ttsEnabled ? "어둠의 군주 음성 끄기" : "어둠의 군주 음성 켜기"}
                className={`px-2.5 py-1.5 rounded-lg border font-semibold flex items-center gap-1 transition ${
                  ttsEnabled
                    ? "bg-purple-950/80 hover:bg-purple-900 border-purple-500/60 text-amber-100"
                    : "bg-stone-900/90 hover:bg-stone-800 border-stone-700 text-stone-400"
                }`}
              >
                {ttsEnabled ? (
                  <Volume2 className="w-3.5 h-3.5 text-amber-300" />
                ) : (
                  <VolumeX className="w-3.5 h-3.5 text-stone-400" />
                )}
                {ttsEnabled ? "음성 켜짐" : "음성 꺼짐"}
              </button>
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
                    “{bannerInfo.dialogue}”
                  </div>
                  <div className="text-[11px] text-purple-200/75">{bannerInfo.summary}</div>
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => speakKorean(bannerInfo.dialogue)}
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

          <main className="flex-1 grid lg:grid-cols-[1fr_360px] gap-4 p-3 sm:p-4 max-w-[1720px] w-full mx-auto">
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
                  setSelectedTargetId((prev) => (prev === m.id ? null : m.id));
                }}
              />
            </section>

            <aside className="rpg-panel rounded-2xl p-3.5 flex flex-col gap-3.5 h-fit">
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
                <div className="space-y-3">
                  <PartyOverviewPanel
                    catalog={catalog}
                    state={state}
                    directControlOpen={directControlOpen}
                    onToggleDirectControl={() => setDirectControlOpen((v) => !v)}
                    onSelectHeroForControl={(id) => {
                      setSelectedHeroId(id);
                      setMovePath([]);
                    }}
                    onOpenQr={() => setView("modal_qr")}
                  />

                  {directControlOpen && (
                    <div className="pt-3 border-t border-amber-900/40">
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
                    </div>
                  )}
                </div>
              )}

              {sideTab === "overlord" && (
                <OverlordFeed
                  state={{ ...state, phase: "overlord_turn" }}
                  decisions={previewDecisions}
                  ttsEnabled={ttsEnabled}
                  onToggleTts={toggleTts}
                  onRunOverlord={async () => {
                    await runPreviewOverlordSimulation();
                  }}
                  busy={overlordBusy}
                />
              )}

              {sideTab === "rag" && <RuleMasterPanel />}
            </aside>
          </main>
        </>
      )}

      {combatClash && (
        <CombatClashModal clash={combatClash} onClose={() => setCombatClash(null)} />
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
          sessionId={7}
          isPreview
          events={[
            ...MOCK_DATA.snapshot.recent_events,
            { type: "attack", text: "제인 페어우드가 고블린 궁수 부하를 원거리 사격으로 쓰러뜨렸습니다." },
            { type: "move", text: "아브릭 올브라이트가 굶주린 그리스반의 상처를 치유했습니다 (+3 체력)." },
            { type: "attack", text: "굶주린 그리스반이 최후의 일격으로 에틴 마울러를 처치했습니다!" },
          ]}
          onGoLobby={() => setView("lobby")}
          onDismiss={() => setView("board_hero")}
        />
      )}
    </div>
  );
};
