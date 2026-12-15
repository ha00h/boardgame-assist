import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  BookOpen,
  ClipboardCheck,
  Compass,
  Crown,
  Database,
  Flame,
  History,
  QrCode,
  ScrollText,
  Skull,
  Swords,
  Volume2,
  Wifi,
  WifiOff,
  X,
} from "lucide-react";
import { BoardGrid } from "../components/BoardGrid";
import { GameOverModal } from "../components/GameOverModal";
import { HeroActionPanel } from "../components/HeroActionPanel";
import { OverlordFeed } from "../components/OverlordFeed";
import { QrJoinModal } from "../components/QrJoinModal";
import { RuleMasterPanel } from "../components/RuleMasterPanel";
import { SetupGuideModal } from "../components/SetupGuideModal";
import { api } from "../lib/api";
import { computeReachableCells } from "../lib/gameHelpers";
import { speakKorean } from "../lib/tts";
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
  const [ttsEnabled, setTtsEnabled] = useState(true);
  const [showQr, setShowQr] = useState(false);
  const [showSetupGuide, setShowSetupGuide] = useState(false);
  const [showGameOver, setShowGameOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
      setError(e instanceof Error ? e.message : "백엔드 연결 실패 (8001 포트를 확인하세요)");
    }
  }, []);

  useEffect(() => {
    loadBootstrap();
  }, [loadBootstrap]);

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
    if (msg.decisions && msg.decisions.length > 0) {
      applyOverlordPresentation(msg.decisions, msg.new_events?.length ?? 0);
    }
  });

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
    if (!snapshot) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.applyAction(snapshot.session_id, action);
      setSnapshot(res);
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
      setError(e instanceof Error ? e.message : "오버로드 턴 실행 실패");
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
      <div className="min-h-screen rpg-bg text-amber-50 p-6">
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
              {health && (
                <div className="flex items-center gap-2 text-[11px]">
                  <span className="px-2.5 py-1 rounded-full bg-emerald-950/80 border border-emerald-700/70 text-emerald-300 flex items-center gap-1">
                    <Database className="w-3 h-3" /> {health.db_backend}
                  </span>
                  <span className="px-2.5 py-1 rounded-full bg-stone-900 border border-amber-900/50 text-amber-200/75 font-mono">
                    {health.lan_ip}
                  </span>
                </div>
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
                백엔드 없이 UI 미리보기 열기 →
              </a>
            </div>
          )}

          <div className="grid md:grid-cols-2 gap-6">
            <section className="rpg-panel rounded-2xl p-5 space-y-4">
              <div className="flex items-center gap-2">
                <Compass className="w-5 h-5 text-amber-400" />
                <h2 className="font-bold text-lg font-fantasy text-amber-100">
                  원정대 편성 (새 모험)
                </h2>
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
                      <div key={idx} className="grid grid-cols-2 gap-2">
                        <select
                          value={slot.hero_id}
                          onChange={(e) => {
                            const nextHero = catalog.heroes.find((h) => h.id === e.target.value);
                            const nextCls = catalog.classes.find(
                              (c) => c.archetype === nextHero?.archetype
                            );
                            setParty((prev) =>
                              prev.map((p, i) =>
                                i === idx
                                  ? {
                                      hero_id: e.target.value,
                                      class_id: nextCls?.id || p.class_id,
                                    }
                                  : p
                              )
                            );
                          }}
                          className="bg-stone-900/90 border border-amber-900/50 rounded-lg px-2.5 py-2 text-xs text-amber-50 focus:outline-none focus:border-amber-500"
                        >
                          {catalog.heroes.map((h) => (
                            <option key={h.id} value={h.id}>
                              {h.name_ko || h.name_en} ({h.archetype_ko})
                            </option>
                          ))}
                        </select>
                        <select
                          value={slot.class_id}
                          onChange={(e) =>
                            setParty((prev) =>
                              prev.map((p, i) =>
                                i === idx ? { ...p, class_id: e.target.value } : p
                              )
                            )
                          }
                          className="bg-stone-900/90 border border-amber-900/50 rounded-lg px-2.5 py-2 text-xs text-amber-50 focus:outline-none focus:border-amber-500"
                        >
                          {matchingClasses.map((c) => (
                            <option key={c.id} value={c.id}>
                              {c.name_ko}
                            </option>
                          ))}
                        </select>
                      </div>
                    );
                  })}
                </div>
              )}

              <button
                type="button"
                disabled={busy || !catalog}
                onClick={startNewGame}
                className="w-full py-3 rounded-xl bg-gradient-to-b from-amber-600 to-amber-800 hover:from-amber-500 hover:to-amber-700 border border-amber-400/60 disabled:opacity-40 font-bold text-sm text-amber-50 shadow-[0_4px_14px_rgba(217,119,6,0.3)] font-fantasy tracking-wide transition"
              >
                {busy ? "모험을 여는 중..." : "⚔️ 첫 피 모험 시작하기 (3인 원정대)"}
              </button>
            </section>

            <section className="rpg-panel rounded-2xl p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="font-bold text-lg font-fantasy text-amber-100 flex items-center gap-2">
                  <ScrollText className="w-5 h-5 text-amber-400" /> 모험 일지 이어하기
                </h2>
                <button
                  type="button"
                  onClick={loadBootstrap}
                  className="text-xs text-amber-300/70 hover:text-amber-200"
                >
                  새로고침
                </button>
              </div>
              <div className="rpg-divider" />
              {sessions.length === 0 ? (
                <p className="text-xs text-stone-400">아직 기록된 모험이 없습니다.</p>
              ) : (
                <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                  {sessions.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => openSession(s.id)}
                      className="w-full flex items-center justify-between px-3 py-2.5 rounded-xl rpg-card hover:border-amber-500/60 text-left text-xs transition"
                    >
                      <div>
                        <div className="font-bold text-amber-100 font-fantasy">
                          모험 #{s.id} · 첫 피 (First Blood)
                        </div>
                        <div className="text-stone-400 mt-0.5">
                          제 {s.current_round} 라운드 ·{" "}
                          {s.active_side === "heroes" ? "영웅들의 차례" : "어둠의 군주 차례"} ·{" "}
                          {s.status}
                        </div>
                      </div>
                      <span className="text-amber-300 font-semibold">이어하기 →</span>
                    </button>
                  ))}
                </div>
              )}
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
              첫 피 · 제 {state.round} 라운드
            </span>
            <span className="text-[11px] text-amber-300/50 font-mono">#{snapshot.session_id}</span>
          </div>

          <span
            className={`px-3 py-0.5 rounded-full text-xs font-bold border ${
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
              마울러 {mauler ? `HP ${maulerHp}/${maulerMax}` : "처치됨!"}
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
        <div className="bg-gradient-to-r from-[#1a0f1f] via-[#2b1429] to-[#1a0f1f] border-b border-amber-500/35 px-4 py-2.5 flex items-center justify-between gap-3">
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
        <div className="bg-rose-950/90 border-b border-rose-700/80 px-4 py-2 text-xs text-rose-200 flex items-center justify-between">
          <span>규칙 알림: {error}</span>
          <button type="button" onClick={() => setError(null)} className="underline">
            닫기
          </button>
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
              setTab("hero");
            }}
          />
        </section>

        <aside className="rpg-panel rounded-2xl p-4 flex flex-col gap-4 h-fit">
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
          )}

          {tab === "overlord" && (
            <OverlordFeed
              state={state}
              decisions={decisions}
              ttsEnabled={ttsEnabled}
              onToggleTts={() => setTtsEnabled((v) => !v)}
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
                  <span className="text-[10px] text-amber-400/60 font-mono mr-1.5">{ev.type}</span>
                  <span className="text-amber-50/90">{ev.text || JSON.stringify(ev.data)}</span>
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

      {showGameOver && state.phase === "ended" && (
        <GameOverModal
          catalog={catalog}
          state={state}
          events={snapshot.recent_events}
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
