import React, { useEffect, useMemo, useState } from "react";
import { BookOpen, Swords, Wifi, WifiOff } from "lucide-react";
import { BoardGrid } from "../components/BoardGrid";
import { HeroActionPanel } from "../components/HeroActionPanel";
import { RuleMasterPanel } from "../components/RuleMasterPanel";
import { api } from "../lib/api";
import { computeReachableCells } from "../lib/gameHelpers";
import type { SessionSnapshot, StaticCatalog } from "../lib/types";
import { useSessionSocket } from "../lib/ws";

interface PlayerPageProps {
  sessionId: number;
  initialHeroId?: string;
}

export const PlayerPage: React.FC<PlayerPageProps> = ({ sessionId, initialHeroId }) => {
  const [catalog, setCatalog] = useState<StaticCatalog | null>(null);
  const [snapshot, setSnapshot] = useState<SessionSnapshot | null>(null);
  const [heroId, setHeroId] = useState<string>(initialHeroId || "");
  const [oneClickMove, setOneClickMove] = useState(true);
  const [movePath, setMovePath] = useState<[number, number][]>([]);
  const [selectedTargetId, setSelectedTargetId] = useState<string | null>(null);
  const [tab, setTab] = useState<"play" | "rag">("play");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.getStatic(), api.getSession(sessionId)])
      .then(([cat, snap]) => {
        setCatalog(cat);
        setSnapshot(snap);
        if (!initialHeroId) {
          setHeroId(Object.keys(snap.state.heroes)[0] || "");
        }
      })
      .catch((e) => setError(e instanceof Error ? e.message : "세션 불러오기 실패"));
  }, [sessionId, initialHeroId]);

  const connected = useSessionSocket(sessionId, (msg) => {
    if (msg.state && msg.session_id) {
      setSnapshot({
        session_id: msg.session_id,
        state: msg.state,
        event_count: msg.event_count ?? 0,
        recent_events: msg.recent_events ?? [],
      });
    }
  });

  const reachableCells = useMemo(() => {
    if (!snapshot || !catalog) return new Map();
    const myHero = snapshot.state.heroes[heroId];
    return computeReachableCells(catalog.map.cells, snapshot.state, myHero);
  }, [snapshot, catalog, heroId]);

  const handleAction = async (action: Record<string, unknown>) => {
    setBusy(true);
    setError(null);
    try {
      const res = await api.applyAction(sessionId, action);
      setSnapshot(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "행동 실패");
    } finally {
      setBusy(false);
    }
  };

  if (!snapshot || !catalog) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-200 p-6 flex items-center justify-center text-sm">
        {error || `세션 #${sessionId} 불러오는 중...`}
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 pb-10">
      <header className="sticky top-0 z-20 bg-slate-900/95 border-b border-slate-800 px-4 py-3 flex items-center justify-between">
        <div>
          <div className="text-xs text-slate-400">
            세션 #{sessionId} · 라운드 {snapshot.state.round}
          </div>
          <div className="font-bold text-sm">
            {snapshot.state.phase === "hero_turn"
              ? snapshot.state.active === heroId
                ? "내 영웅 차례!"
                : "영웅 턴"
              : snapshot.state.phase === "overlord_turn"
                ? "오버로드 턴 (대기)"
                : "게임 종료"}
          </div>
        </div>
        <span
          className={`text-xs flex items-center gap-1 ${
            connected ? "text-emerald-400" : "text-slate-500"
          }`}
        >
          {connected ? <Wifi className="w-3.5 h-3.5" /> : <WifiOff className="w-3.5 h-3.5" />}
          {connected ? "동기화" : "재연결"}
        </span>
      </header>

      <div className="max-w-lg mx-auto p-3 space-y-3">
        <div className="grid grid-cols-2 gap-1.5 bg-slate-900 p-1 rounded-xl text-xs font-bold">
          <button
            type="button"
            onClick={() => setTab("play")}
            className={`py-2 rounded-lg flex items-center justify-center gap-1.5 ${
              tab === "play" ? "bg-indigo-600 text-white" : "text-slate-400"
            }`}
          >
            <Swords className="w-4 h-4" /> 내 영웅 조작
          </button>
          <button
            type="button"
            onClick={() => setTab("rag")}
            className={`py-2 rounded-lg flex items-center justify-center gap-1.5 ${
              tab === "rag" ? "bg-cyan-700 text-white" : "text-slate-400"
            }`}
          >
            <BookOpen className="w-4 h-4" /> 룰 질문 (RAG)
          </button>
        </div>

        {error && (
          <div className="rounded-xl bg-rose-950/80 border border-rose-700 p-2.5 text-xs text-rose-200">
            {error}
          </div>
        )}

        {tab === "play" ? (
          <>
            <HeroActionPanel
              catalog={catalog}
              state={snapshot.state}
              selectedHeroId={heroId}
              onSelectHero={(id) => {
                setHeroId(id);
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
            <BoardGrid
              catalog={catalog}
              width={catalog.map.width}
              height={catalog.map.height}
              cells={catalog.map.cells}
              state={snapshot.state}
              reachableCells={reachableCells}
              movePath={movePath}
              selectedTargetId={selectedTargetId}
              compact
              onCellClick={async (x, y) => {
                if (busy || snapshot.state.phase !== "hero_turn" || snapshot.state.active !== heroId) {
                  return;
                }
                const reach = reachableCells.get(`${x},${y}`);
                if (oneClickMove) {
                  if (reach) {
                    await handleAction({ type: "move", actor: heroId, path: reach.path });
                  }
                } else {
                  setMovePath((prev) => [...prev, [x, y]]);
                }
              }}
              onMonsterClick={(m) => setSelectedTargetId(m.id)}
            />
          </>
        ) : (
          <RuleMasterPanel />
        )}
      </div>
    </div>
  );
};
