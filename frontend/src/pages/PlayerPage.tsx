import React, { useEffect, useMemo, useState } from "react";
import { MobilePlayerView } from "../components/MobilePlayerView";
import {
  CombatClashModal,
  buildCombatClashFromAction,
  type CombatClashData,
} from "../components/CombatClashModal";
import { api } from "../lib/api";
import { computeReachableCells, localizeEventText } from "../lib/gameHelpers";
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
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [combatClash, setCombatClash] = useState<CombatClashData | null>(null);

  useEffect(() => {
    Promise.all([api.getStatic(), api.getSession(sessionId)])
      .then(([cat, snap]) => {
        setCatalog(cat);
        setSnapshot(snap);
        if (!initialHeroId) {
          setHeroId(Object.keys(snap.state.heroes)[0] || "");
        }
      })
      .catch((e) =>
        setError(e instanceof Error ? localizeEventText(e.message) : "모험 정보를 불러오지 못했습니다.")
      );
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
    const clashPreview =
      action.type === "attack" && snapshot && catalog
        ? buildCombatClashFromAction(catalog, snapshot.state, action, true)
        : null;
    try {
      const res = await api.applyAction(sessionId, action);
      setSnapshot(res);
      if (clashPreview) {
        setCombatClash(clashPreview);
      }
    } catch (e) {
      setError(e instanceof Error ? localizeEventText(e.message) : "행동 적용에 실패했습니다.");
    } finally {
      setBusy(false);
    }
  };

  if (!snapshot || !catalog) {
    return (
      <div className="min-h-screen rpg-bg text-amber-100 p-6 flex items-center justify-center text-sm font-fantasy">
        {error || `모험 #${sessionId} 불러오는 중...`}
      </div>
    );
  }

  return (
    <>
    <MobilePlayerView
      catalog={catalog}
      state={snapshot.state}
      sessionId={sessionId}
      heroId={heroId}
      connected={connected}
      oneClickMove={oneClickMove}
      onToggleOneClickMove={() => {
        setOneClickMove((v) => !v);
        setMovePath([]);
      }}
      reachableCells={reachableCells}
      movePath={movePath}
      onClearPath={() => setMovePath([])}
      selectedTargetId={selectedTargetId}
      onSelectTarget={setSelectedTargetId}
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
      onAction={handleAction}
      busy={busy}
      error={error}
      events={snapshot.recent_events}
      onGoLobby={() => {
        window.location.hash = "#/";
      }}
    />
    {combatClash && (
      <CombatClashModal clash={combatClash} onClose={() => setCombatClash(null)} />
    )}
    </>
  );
};
