import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  BookOpen,
  ClipboardCheck,
  Crown,
  Flame,
  History,
  QrCode,
  Skull,
  Swords,
  Volume2,
  VolumeX,
  Wifi,
  WifiOff,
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
import { LobbyView } from "../components/LobbyView";
import { OverlordFeed } from "../components/OverlordFeed";
import { PartyOverviewPanel } from "../components/PartyOverviewPanel";
import { QrJoinModal } from "../components/QrJoinModal";
import { RuleMasterPanel } from "../components/RuleMasterPanel";
import { SetupGuideModal } from "../components/SetupGuideModal";
import { api } from "../lib/api";
import { setBgmScene } from "../lib/bgm";
import { computeReachableCells, localizeEventText, questNameKo } from "../lib/gameHelpers";
import { speakKorean, stopSpeaking } from "../lib/tts";
import type {
  HealthInfo,
  OverlordDecision,
  SessionListItem,
  SessionSnapshot,
  StaticCatalog,
} from "../lib/types";
import { useSessionSocket } from "../lib/ws";

const DEFAULT_PARTY = [
  { hero_id: "grisban_the_thirsty", class_id: "berserker" },
  { hero_id: "jain_fairwood", class_id: "wildlander" },
  { hero_id: "avric_albright", class_id: "disciple" },
];

type SideTab = "hero" | "overlord" | "rag" | "log";

export const BoardPage: React.FC = () => {
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [catalog, setCatalog] = useState<StaticCatalog | null>(null);
  const [sessions, setSessions] = useState<SessionListItem[]>([]);
  const [party, setParty] = useState(DEFAULT_PARTY);

  const [snapshot, setSnapshot] = useState<SessionSnapshot | null>(null);
  const prevStateRef = useRef<SessionSnapshot["state"] | null>(null);
  useEffect(() => {
    if (snapshot?.state) prevStateRef.current = snapshot.state;
  }, [snapshot?.state]);
  const [decisions, setDecisions] = useState<OverlordDecision[]>([]);
  const [overlordBanner, setOverlordBanner] = useState<{
    dialogue: string;
    summary: string;
  } | null>(null);
  const [selectedHeroId, setSelectedHeroId] = useState<string>(DEFAULT_PARTY[0].hero_id);
  const [oneClickMove, setOneClickMove] = useState(true);
  const [movePath, setMovePath] = useState<[number, number][]>([]);
  const [selectedTargetId, setSelectedTargetId] = useState<string | null>(null);
  const [tab, setTab] = useState<SideTab>("hero");
  const [directControlOpen, setDirectControlOpen] = useState(false);
  const [ttsEnabled, setTtsEnabled] = useState(true);
  const [showQr, setShowQr] = useState(false);
  const [showSetupGuide, setShowSetupGuide] = useState(false);
  const [showGameOver, setShowGameOver] = useState(false);
  const [combatClash, setCombatClash] = useState<CombatClashData | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!error) return;
    const t = setTimeout(() => setError(null), 3500);
    return () => clearTimeout(t);
  }, [error]);

  const loadBootstrap = useCallback(async () => {
    try {
      const [h, st, ls] = await Promise.all([
        api.getHealth(),
        api.getStatic(),
        api.listSessions(),
      ]);
      setHealth(h);
      setCatalog(st);
      setSessions(ls.sessions);
    } catch (e) {
      setError(e instanceof Error ? e.message : "서버에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.");
    }
  }, []);

  useEffect(() => {
    loadBootstrap();
  }, [loadBootstrap]);

  // 현재 게임 단계에 맞춰 배경음악 분위기 자동 전환
  useEffect(() => {
    const phase = snapshot?.state?.phase;
    const winner = snapshot?.state?.winner;
    if (!phase) {
      setBgmScene("lobby");
    } else if (phase === "ended") {
      setBgmScene(winner === "heroes" ? "victory" : "defeat");
    } else if (phase === "overlord_turn") {
      setBgmScene("overlord_turn");
    } else {
      setBgmScene("hero_turn");
    }
  }, [snapshot?.state?.phase, snapshot?.state?.winner]);

  const applyOverlordPresentation = useCallback(
    (newDecisions: OverlordDecision[], eventsCount: number) => {
      setDecisions(newDecisions);
      const line = [...newDecisions].reverse().find((d) => d.dialogue)?.dialogue || "";
      const summary = `어둠의 군세 ${newDecisions.length}체 행동 완료 (기록 ${eventsCount}건)`;
      if (line || newDecisions.length > 0) {
        setOverlordBanner({ dialogue: line || "어둠의 군세가 움직였다.", summary });
      }
      if (ttsEnabled && line) {
        speakKorean(line);
      }
    },
    [ttsEnabled]
  );

  const wsConnected = useSessionSocket(snapshot?.session_id ?? null, (msg) => {
    if (msg.state && msg.session_id) {
      setSnapshot({
        session_id: msg.session_id,
        state: msg.state,
        event_count: msg.event_count ?? 0,
        recent_events: msg.recent_events ?? [],
      });
      if (msg.state.phase === "ended") {
        setShowGameOver(true);
      }
    }
    const movedEv = [...(msg.new_events ?? msg.recent_events ?? [])].reverse().find((e: any) => e.type === "moved" && e.data?.path?.length > 1);
    if (movedEv) {
      setOverlordBanner({
        dialogue: localizeEventText(movedEv.text) || "이동",
        summary: `이동 경로 ${(movedEv.data as any).path.length}칸`,
      });
    }
    const attackEv = [...(msg.new_events ?? [])].reverse().find(
      (e: any) => e.type === "attack_resolved" || e.type === "monster_attack_declared"
    );
    if (attackEv && catalog && msg.state) {
      const d = attackEv.data as any;
      const clash = buildCombatClashFromAction(
        catalog,
        msg.state,
        {
          type: "attack",
          actor: d?.attacker,
          target: d?.target,
          dice: d?.attack_dice ?? [],
          defense: d?.defense_dice ?? [],
        },
        true,
        prevStateRef.current
      );
      if (clash) {
        setCombatClash(clash);
      } else {
        setOverlordBanner({
          dialogue: localizeEventText(attackEv.text) || "전투",
          summary: `주사위 공격 ${d?.damage_total ?? ""} 방어 ${d?.shields ?? ""}`,
        });
      }
    }
    if (msg.decisions && msg.decisions.length > 0) {
      applyOverlordPresentation(msg.decisions, msg.new_events?.length ?? 0);
    }
  });

  const toggleTts = useCallback(() => {
    setTtsEnabled((v) => {
      const next = !v;
      if (!next) stopSpeaking();
      return next;
    });
  }, []);

  // 현재 순서(영웅 차례 / 군주 차례)에 맞춰 우측 패널과 활성 영웅 자동 전환
  useEffect(() => {
    if (!snapshot) return;
    const { phase, active } = snapshot.state;
    if (phase === "overlord_turn") {
      setTab("overlord");
    } else if (phase === "hero_turn") {
      setTab("hero");
      if (active) {
        setSelectedHeroId(active);
        setMovePath([]);
      }
    }
  }, [snapshot?.state.phase, snapshot?.state.active]);

  const reachableCells = useMemo(() => {
    if (!snapshot || !catalog) return new Map();
    const activeHero = snapshot.state.active
      ? snapshot.state.heroes[snapshot.state.active]
      : undefined;
    return computeReachableCells(catalog.map.cells, snapshot.state, activeHero);
  }, [snapshot, catalog]);

  const startNewGame = async () => {
    setBusy(true);
    setError(null);
    try {
      const snap = await api.createSession(party, Math.floor(Math.random() * 10000));
      try {
        const pendingName = localStorage.getItem("party-name-pending");
        if (pendingName && pendingName.trim()) {
          localStorage.setItem(`party-name-${snap.session_id}`, pendingName.trim());
        }
      } catch {
        // ignore
      }
      setSnapshot(snap);
      setDecisions([]);
      setOverlordBanner(null);
      setMovePath([]);
      setSelectedHeroId(Object.keys(snap.state.heroes)[0]);
      setTab("hero");
      setShowSetupGuide(true);
      setShowGameOver(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "세션 생성 실패");
    } finally {
      setBusy(false);
    }
  };

  const openSession = async (id: number) => {
    setBusy(true);
    setError(null);
    try {
      const snap = await api.getSession(id);
      setSnapshot(snap);
      setDecisions([]);
      setOverlordBanner(null);
      setMovePath([]);
      setSelectedHeroId(Object.keys(snap.state.heroes)[0]);
      setShowSetupGuide(false);
      setShowGameOver(snap.state.phase === "ended");
    } catch (e) {
      setError(e instanceof Error ? e.message : "세션 불러오기 실패");
    } finally {
      setBusy(false);
    }
  };

  const handleAction = async (action: Record<string, unknown>) => {
    if (!snapshot || !catalog) return;
    setBusy(true);
    setError(null);
    const clashPreview =
      action.type === "attack"
        ? buildCombatClashFromAction(catalog, snapshot.state, action, true)
        : null;
    try {
      const res = await api.applyAction(snapshot.session_id, action);
      setSnapshot(res);
      if (clashPreview) {
        setCombatClash(clashPreview);
      }
      if (res.state.phase === "overlord_turn") {
        setTab("overlord");
      } else if (res.state.phase === "ended") {
        setShowGameOver(true);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "행동 적용 실패");
    } finally {
      setBusy(false);
    }
  };

  const handleRunOverlord = async (mode: "ollama" | "heuristic") => {
    if (!snapshot) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.runOverlordTurn(snapshot.session_id, mode);
      setSnapshot(res);
      if (res.decisions) {
        applyOverlordPresentation(res.decisions, res.new_events?.length ?? 0);
      }
      if (res.state.phase === "ended") {
        setShowGameOver(true);
      }
    } catch (e) {
      setError(e instanceof Error ? localizeEventText(e.message) : "어둠의 군주 턴 실행에 실패했습니다.");
    } finally {
      setBusy(false);
    }
  };

  const handleBoardCellClick = async (x: number, y: number) => {
    if (!snapshot || busy) return;
    const { state } = snapshot;
    if (state.phase !== "hero_turn" || !state.active) return;

    const key = `${x},${y}`;
    const reach = reachableCells.get(key);
    if (oneClickMove) {
      if (reach) {
        await handleAction({ type: "move", actor: state.active, path: reach.path });
      }
    } else {
      setMovePath((prev) => [...prev, [x, y]]);
    }
  };

  // ------------------------- 로비 (S1 모험 준비 화면)
  if (!snapshot || !catalog) {
    return (
      <LobbyView
        catalog={catalog}
        health={health}
        party={party}
        onChangeParty={setParty}
        sessions={sessions}
        busy={busy}
        error={error}
        onStartNewGame={startNewGame}
        onOpenSession={openSession}
        onRefresh={loadBootstrap}
      />
    );
  }

  // ------------------------- 라이브 모험 화면 (S4)
  const { state } = snapshot;
  const mauler = Object.values(state.monsters).find((m) => m.is_mauler);
  const maulerHp = mauler ? Math.max(0, mauler.max_health - mauler.damage) : 0;
  const maulerMax = mauler ? mauler.max_health : 0;

  return (
    <div className="min-h-screen rpg-bg text-amber-50 flex flex-col">
      {/* 모험 상단 헤더 */}
      <header className="rpg-parchment-banner px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => {
              setSnapshot(null);
              loadBootstrap();
            }}
            className="text-xs px-2.5 py-1 rounded-lg bg-stone-900/90 hover:bg-stone-800 border border-amber-900/50 text-amber-200/80"
          >
            ← 여관(로비)
          </button>

          <div className="flex items-center gap-2">
            <Flame className="w-4 h-4 text-amber-400 torch-glow" />
            <span className="font-bold text-sm sm:text-base text-amber-100 font-fantasy">
              {catalog.quest?.name_ko || questNameKo(catalog.quest?.id)} · 제 {state.round} 라운드
            </span>
            <span className="text-[11px] text-amber-300/50 font-mono">#{snapshot.session_id}</span>
          </div>

          <span
            key={state.phase}
            className={`animate-phase-flash px-3 py-0.5 rounded-full text-xs font-bold border ${
              state.phase === "hero_turn"
                ? "bg-emerald-950/90 text-emerald-200 border-emerald-500/60"
                : state.phase === "overlord_turn"
                  ? "bg-purple-950/90 text-purple-200 border-purple-500/60"
                  : "bg-amber-950/90 text-amber-200 border-amber-400/70"
            }`}
          >
            {state.phase === "hero_turn"
              ? "⚔️ 영웅들의 차례"
              : state.phase === "overlord_turn"
                ? "👑 어둠의 군주 차례"
                : state.winner === "heroes"
                  ? "🏆 원정대 승리!"
                  : "💀 군주 승리!"}
          </span>

          {/* 퀘스트 목표 긴장감 HUD */}
          <div className="hidden md:flex items-center gap-2 text-[11px] pl-2 border-l border-amber-900/50">
            <span className="px-2 py-0.5 rounded-md bg-stone-900/80 border border-purple-800/60 text-purple-200 flex items-center gap-1">
              <Crown className="w-3 h-3 text-amber-300" />
              마울러 {mauler ? `체력 ${maulerHp}/${maulerMax}` : "처치됨!"}
            </span>
            <span className="px-2 py-0.5 rounded-md bg-stone-900/80 border border-rose-800/60 text-rose-200 flex items-center gap-1">
              <Skull className="w-3 h-3 text-rose-400" />
              탈출 {state.overlord_fatigue_tokens} / 5
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2 text-xs">
          <span
            className={`flex items-center gap-1 px-2 py-1 rounded-lg border ${
              wsConnected
                ? "text-emerald-300 bg-emerald-950/60 border-emerald-800/60"
                : "text-stone-400 bg-stone-900 border-stone-800"
            }`}
          >
            {wsConnected ? <Wifi className="w-3.5 h-3.5" /> : <WifiOff className="w-3.5 h-3.5" />}
            {wsConnected ? "동기화" : "연결중"}
          </span>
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
            onClick={() => setShowSetupGuide(true)}
            className="px-2.5 py-1.5 rounded-lg bg-stone-900/90 hover:bg-stone-800 border border-amber-900/50 text-amber-100 font-semibold flex items-center gap-1"
          >
            <ClipboardCheck className="w-3.5 h-3.5 text-amber-400" /> 세팅 가이드
          </button>
          <button
            type="button"
            onClick={() => setShowQr(true)}
            className="px-3 py-1.5 rounded-lg bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-400/60 font-bold text-amber-50 flex items-center gap-1.5 shadow"
          >
            <QrCode className="w-4 h-4" /> 영웅별 QR
          </button>
        </div>
      </header>

      {/* 오버로드 군주 대사 연출 배너 */}
      {overlordBanner && (
        <div
          key={overlordBanner.dialogue}
          className="animate-banner-slide animate-overlord-aura bg-gradient-to-r from-[#1a0f1f] via-[#2b1429] to-[#1a0f1f] border-b border-amber-500/35 px-4 py-2.5 flex items-center justify-between gap-3"
        >
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-8 h-8 rounded-full bg-purple-950 border border-amber-400/60 flex items-center justify-center shrink-0">
              <Crown className="w-4 h-4 text-amber-300" />
            </div>
            <div className="min-w-0">
              <div className="text-sm sm:text-base font-bold text-amber-100 font-fantasy truncate">
                “{overlordBanner.dialogue}”
              </div>
              <div className="text-[11px] text-purple-200/75">{overlordBanner.summary}</div>
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => speakKorean(overlordBanner.dialogue)}
              className="px-2.5 py-1 rounded-lg bg-purple-900/80 hover:bg-purple-800 border border-amber-400/40 text-xs text-amber-100 flex items-center gap-1"
            >
              <Volume2 className="w-3.5 h-3.5" /> 다시 듣기
            </button>
            <button
              type="button"
              onClick={() => setOverlordBanner(null)}
              className="p-1 text-purple-300 hover:text-amber-100"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {error && (
        <div className="fixed bottom-6 left-1/2 -translate-x-1/2 z-50 bg-rose-950/95 border border-rose-500/70 rounded-2xl px-5 py-3 text-sm text-rose-100 shadow-2xl flex items-center gap-3 animate-bounce">
          <span>{error}</span>
          <button type="button" onClick={() => setError(null)} className="underline text-xs">
            닫기
          </button>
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
              onClick={() => setTab("hero")}
              className={`py-2 rounded-lg flex items-center justify-center gap-1 transition ${
                tab === "hero"
                  ? "bg-gradient-to-b from-amber-700 to-amber-900 text-amber-50 border border-amber-400/50 shadow"
                  : "text-stone-400 hover:text-amber-100"
              }`}
            >
              <Swords className="w-3.5 h-3.5" /> 원정대
            </button>
            <button
              type="button"
              onClick={() => setTab("overlord")}
              className={`py-2 rounded-lg flex items-center justify-center gap-1 transition ${
                tab === "overlord"
                  ? "bg-gradient-to-b from-purple-800 to-purple-950 text-amber-50 border border-purple-400/50 shadow"
                  : "text-stone-400 hover:text-amber-100"
              }`}
            >
              <Crown className="w-3.5 h-3.5" /> 군주
            </button>
            <button
              type="button"
              onClick={() => setTab("rag")}
              className={`py-2 rounded-lg flex items-center justify-center gap-1 transition ${
                tab === "rag"
                  ? "bg-gradient-to-b from-emerald-800 to-emerald-950 text-amber-50 border border-emerald-500/50 shadow"
                  : "text-stone-400 hover:text-amber-100"
              }`}
            >
              <BookOpen className="w-3.5 h-3.5" /> 룰 고서
            </button>
            <button
              type="button"
              onClick={() => setTab("log")}
              className={`py-2 rounded-lg flex items-center justify-center gap-1 transition ${
                tab === "log"
                  ? "bg-stone-800 text-amber-100 border border-amber-700/50"
                  : "text-stone-400 hover:text-amber-100"
              }`}
            >
              <History className="w-3.5 h-3.5" /> 연대기
            </button>
          </div>

          {tab === "hero" && (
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
                onOpenQr={() => setShowQr(true)}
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
                    onToggleOneClickMove={() => {
                      setOneClickMove((v) => !v);
                      setMovePath([]);
                    }}
                    reachableCount={reachableCells.size}
                    movePath={movePath}
                    onClearPath={() => setMovePath([])}
                    selectedTargetId={selectedTargetId}
                    onSelectTarget={setSelectedTargetId}
                    onAction={handleAction}
                    busy={busy}
                  />
                </div>
              )}
            </div>
          )}

          {tab === "overlord" && (
            <OverlordFeed
              state={state}
              decisions={decisions}
              ttsEnabled={ttsEnabled}
              onToggleTts={toggleTts}
              onRunOverlord={handleRunOverlord}
              busy={busy}
            />
          )}

          {tab === "rag" && <RuleMasterPanel />}

          {tab === "log" && (
            <div className="space-y-1.5 max-h-[480px] overflow-y-auto text-xs pr-1">
              {[...snapshot.recent_events].reverse().map((ev, idx) => (
                <div
                  key={idx}
                  className="rounded-lg rpg-card px-2.5 py-1.5"
                >
                  <span className="text-amber-50/90">
                    {localizeEventText(ev.text) || "전투 기록"}
                  </span>
                </div>
              ))}
            </div>
          )}
        </aside>
      </main>

      {showQr && health && (
        <QrJoinModal
          catalog={catalog}
          sessionId={snapshot.session_id}
          lanIp={health.lan_ip}
          heroes={Object.values(state.heroes)}
          onClose={() => setShowQr(false)}
        />
      )}

      {showSetupGuide && (
        <SetupGuideModal
          heroCount={Object.keys(state.heroes).length}
          onComplete={() => setShowSetupGuide(false)}
        />
      )}

      {combatClash && (
        <CombatClashModal clash={combatClash} onClose={() => setCombatClash(null)} />
      )}

      {showGameOver && state.phase === "ended" && (
        <GameOverModal
          catalog={catalog}
          state={state}
          events={snapshot.recent_events}
          sessionId={snapshot.session_id}
          onGoLobby={() => {
            setShowGameOver(false);
            setSnapshot(null);
            loadBootstrap();
          }}
          onDismiss={() => setShowGameOver(false)}
        />
      )}
    </div>
  );
};
