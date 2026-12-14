import React, { useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  Bot,
  Database,
  History,
  PlusCircle,
  QrCode,
  Swords,
  Trophy,
  Wifi,
  WifiOff,
} from "lucide-react";
import { BoardGrid } from "../components/BoardGrid";
import { HeroActionPanel } from "../components/HeroActionPanel";
import { OverlordFeed } from "../components/OverlordFeed";
import { QrJoinModal } from "../components/QrJoinModal";
import { RuleMasterPanel } from "../components/RuleMasterPanel";
import { api } from "../lib/api";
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
  const [selectedHeroId, setSelectedHeroId] = useState<string>(DEFAULT_PARTY[0].hero_id);
  const [movePath, setMovePath] = useState<[number, number][]>([]);
  const [selectedTargetId, setSelectedTargetId] = useState<string | null>(null);
  const [tab, setTab] = useState<SideTab>("hero");
  const [ttsEnabled, setTtsEnabled] = useState(true);
  const [showQr, setShowQr] = useState(false);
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
      setError(e instanceof Error ? e.message : "백엔드 연결 실패 (8000 포트를 확인하세요)");
    }
  }, []);

  useEffect(() => {
    loadBootstrap();
  }, [loadBootstrap]);

  const wsConnected = useSessionSocket(snapshot?.session_id ?? null, (msg) => {
    if (msg.state && msg.session_id) {
      setSnapshot({
        session_id: msg.session_id,
        state: msg.state,
        event_count: msg.event_count ?? 0,
        recent_events: msg.recent_events ?? [],
      });
    }
    if (msg.decisions && msg.decisions.length > 0) {
      setDecisions(msg.decisions);
      if (ttsEnabled) {
        const line = [...msg.decisions].reverse().find((d) => d.dialogue)?.dialogue;
        if (line) speakKorean(line);
      }
    }
  });

  const startNewGame = async () => {
    setBusy(true);
    setError(null);
    try {
      const snap = await api.createSession(party, Math.floor(Math.random() * 10000));
      setSnapshot(snap);
      setDecisions([]);
      setMovePath([]);
      setSelectedHeroId(Object.keys(snap.state.heroes)[0]);
      setTab("hero");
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
      setMovePath([]);
      setSelectedHeroId(Object.keys(snap.state.heroes)[0]);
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
        setDecisions(res.decisions);
        if (ttsEnabled) {
          const line = [...res.decisions].reverse().find((d) => d.dialogue)?.dialogue;
          if (line) speakKorean(line);
        }
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "오버로드 턴 실행 실패");
    } finally {
      setBusy(false);
    }
  };

  // ------------------------- 로비 (세션 세팅 / 불러오기)
  if (!snapshot || !catalog) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-100 p-6">
        <div className="max-w-4xl mx-auto space-y-6">
          <header className="flex items-center justify-between border-b border-slate-800 pb-4">
            <div>
              <h1 className="text-2xl font-extrabold tracking-tight text-white">
                보드게임 어시스트 — Descent 2nd: First Blood
              </h1>
              <p className="text-sm text-slate-400">
                디지털 트윈 보드 · AI 오버로드(Qwen3.5-4B) · Rule Master RAG
              </p>
            </div>
            {health && (
              <div className="flex items-center gap-2 text-xs">
                <span className="px-2.5 py-1 rounded-full bg-emerald-950 border border-emerald-700 text-emerald-300 flex items-center gap-1">
                  <Database className="w-3.5 h-3.5" /> DB: {health.db_backend}
                </span>
                <span className="px-2.5 py-1 rounded-full bg-slate-800 text-slate-300 font-mono">
                  {health.lan_ip}
                </span>
              </div>
            )}
          </header>

          {error && (
            <div className="rounded-xl bg-rose-950/70 border border-rose-700 p-3 text-sm text-rose-200">
              {error}
            </div>
          )}

          <div className="grid md:grid-cols-2 gap-6">
            {/* 새 게임 세팅 */}
            <section className="rounded-2xl bg-slate-900 border border-slate-800 p-5 space-y-4">
              <h2 className="font-bold text-lg flex items-center gap-2">
                <PlusCircle className="w-5 h-5 text-emerald-400" /> 새 게임 시작 (첫 피)
              </h2>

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
                          className="bg-slate-800 border border-slate-700 rounded-lg px-2.5 py-2 text-xs"
                        >
                          {catalog.heroes.map((h) => (
                            <option key={h.id} value={h.id}>
                              {h.name_ko} ({h.archetype_ko})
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
                          className="bg-slate-800 border border-slate-700 rounded-lg px-2.5 py-2 text-xs"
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
                className="w-full py-3 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 font-bold text-sm"
              >
                {busy ? "세션 생성 중..." : "First Blood 시작하기 (3인 파티)"}
              </button>
            </section>

            {/* 저장된 세션 불러오기 */}
            <section className="rounded-2xl bg-slate-900 border border-slate-800 p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="font-bold text-lg flex items-center gap-2">
                  <History className="w-5 h-5 text-indigo-400" /> 저장된 세션
                </h2>
                <button
                  type="button"
                  onClick={loadBootstrap}
                  className="text-xs text-slate-400 hover:text-white"
                >
                  새로고침
                </button>
              </div>
              {sessions.length === 0 ? (
                <p className="text-xs text-slate-500">아직 저장된 세션이 없습니다.</p>
              ) : (
                <div className="space-y-2 max-h-64 overflow-y-auto">
                  {sessions.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => openSession(s.id)}
                      className="w-full flex items-center justify-between px-3 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-left text-xs transition"
                    >
                      <div>
                        <div className="font-bold text-white">
                          세션 #{s.id} · {s.quest_id}
                        </div>
                        <div className="text-slate-400">
                          R{s.current_round} · {s.active_side} · {s.status}
                        </div>
                      </div>
                      <span className="text-indigo-300 font-semibold">불러오기 →</span>
                    </button>
                  ))}
                </div>
              )}
            </section>
          </div>

          {/* 로비에서도 Rule Master 테스트 가능 */}
          <section className="rounded-2xl bg-slate-900 border border-slate-800 p-5 space-y-3">
            <h2 className="font-bold text-base flex items-center gap-2">
              <BookOpen className="w-4 h-4 text-indigo-400" /> Rule Master RAG (룰 미리 물어보기)
            </h2>
            <RuleMasterPanel />
          </section>
        </div>
      </div>
    );
  }

  // ------------------------- 라이브 게임 보드 화면
  const { state } = snapshot;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* 상단 HUD */}
      <header className="border-b border-slate-800 bg-slate-900/90 px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => {
              setSnapshot(null);
              loadBootstrap();
            }}
            className="text-xs px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300"
          >
            ← 로비
          </button>
          <span className="font-extrabold text-sm text-white">
            세션 #{snapshot.session_id} · 라운드 {state.round}
          </span>
          <span
            className={`px-2.5 py-0.5 rounded-full text-xs font-bold ${
              state.phase === "hero_turn"
                ? "bg-emerald-900/80 text-emerald-200 border border-emerald-600"
                : state.phase === "overlord_turn"
                  ? "bg-purple-900/80 text-purple-200 border border-purple-600"
                  : "bg-amber-900/80 text-amber-200 border border-amber-500"
            }`}
          >
            {state.phase === "hero_turn"
              ? "영웅 턴"
              : state.phase === "overlord_turn"
                ? "오버로드 턴"
                : state.winner === "heroes"
                  ? "영웅 승리!"
                  : "오버로드 승리!"}
          </span>
        </div>

        <div className="flex items-center gap-2 text-xs">
          <span
            className={`flex items-center gap-1 px-2 py-1 rounded-lg ${
              wsConnected ? "text-emerald-400 bg-emerald-950/60" : "text-slate-400 bg-slate-800"
            }`}
          >
            {wsConnected ? <Wifi className="w-3.5 h-3.5" /> : <WifiOff className="w-3.5 h-3.5" />}
            {wsConnected ? "실시간" : "연결중"}
          </span>
          <button
            type="button"
            onClick={() => setShowQr(true)}
            className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 font-bold flex items-center gap-1.5"
          >
            <QrCode className="w-4 h-4" /> QR 접속
          </button>
        </div>
      </header>

      {/* 승패 배너 / 오류 배너 */}
      {state.phase === "ended" && (
        <div className="bg-amber-900/50 border-b border-amber-600 px-4 py-3 text-center font-extrabold text-amber-200 flex items-center justify-center gap-2">
          <Trophy className="w-5 h-5" />
          {state.winner === "heroes"
            ? "영웅 승리! 마울러를 물리쳤습니다!"
            : "오버로드 승리! 고블린 궁수들이 탈출해 피로 토큰 5개를 모았습니다!"}
        </div>
      )}
      {error && (
        <div className="bg-rose-950/80 border-b border-rose-700 px-4 py-2 text-xs text-rose-200 flex items-center justify-between">
          <span>규칙 오류: {error}</span>
          <button type="button" onClick={() => setError(null)} className="underline">
            닫기
          </button>
        </div>
      )}

      {/* 메인 2단 레이아웃 */}
      <main className="flex-1 grid lg:grid-cols-[1fr_410px] gap-4 p-4 max-w-[1600px] w-full mx-auto">
        {/* 87칸 보드 */}
        <section>
          <BoardGrid
            width={catalog.map.width}
            height={catalog.map.height}
            cells={catalog.map.cells}
            state={state}
            movePath={movePath}
            selectedTargetId={selectedTargetId}
            onCellClick={(x, y) => {
              if (state.phase === "hero_turn" && state.active) {
                setMovePath((prev) => [...prev, [x, y]]);
              }
            }}
            onMonsterClick={(m) => {
              setSelectedTargetId(m.id);
              setTab("hero");
            }}
          />
        </section>

        {/* 우측 컨트롤 사이드바 */}
        <aside className="rounded-2xl bg-slate-900 border border-slate-800 p-4 flex flex-col gap-4 h-fit">
          <div className="grid grid-cols-4 gap-1 bg-slate-950 p-1 rounded-xl text-xs font-bold">
            <button
              type="button"
              onClick={() => setTab("hero")}
              className={`py-2 rounded-lg flex items-center justify-center gap-1 ${
                tab === "hero" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              <Swords className="w-3.5 h-3.5" /> 영웅
            </button>
            <button
              type="button"
              onClick={() => setTab("overlord")}
              className={`py-2 rounded-lg flex items-center justify-center gap-1 ${
                tab === "overlord" ? "bg-purple-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              <Bot className="w-3.5 h-3.5" /> 오버로드
            </button>
            <button
              type="button"
              onClick={() => setTab("rag")}
              className={`py-2 rounded-lg flex items-center justify-center gap-1 ${
                tab === "rag" ? "bg-cyan-700 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              <BookOpen className="w-3.5 h-3.5" /> 룰 질문
            </button>
            <button
              type="button"
              onClick={() => setTab("log")}
              className={`py-2 rounded-lg flex items-center justify-center gap-1 ${
                tab === "log" ? "bg-slate-700 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              <History className="w-3.5 h-3.5" /> 로그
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
                  className="rounded-lg bg-slate-950/80 border border-slate-800 px-2.5 py-1.5"
                >
                  <span className="text-[10px] text-slate-500 font-mono mr-1.5">{ev.type}</span>
                  <span className="text-slate-200">{ev.text || JSON.stringify(ev.data)}</span>
                </div>
              ))}
            </div>
          )}
        </aside>
      </main>

      {showQr && health && (
        <QrJoinModal
          sessionId={snapshot.session_id}
          lanIp={health.lan_ip}
          heroes={Object.values(state.heroes)}
          onClose={() => setShowQr(false)}
        />
      )}
    </div>
  );
};
