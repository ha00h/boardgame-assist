import React, { useEffect, useState } from "react";
import { BoardPage } from "./pages/BoardPage";
import { PlayerPage } from "./pages/PlayerPage";

function parseHash(hash: string): { mode: "board" } | { mode: "player"; sessionId: number; heroId?: string } {
  const clean = hash.replace(/^#/, "");
  const m = clean.match(/^\/play\/(\d+)(?:\/([^/]+))?$/);
  if (m) {
    return { mode: "player", sessionId: Number(m[1]), heroId: m[2] };
  }
  return { mode: "board" };
}

export const App: React.FC = () => {
  const [route, setRoute] = useState(() => parseHash(window.location.hash));

  useEffect(() => {
    const onHash = () => setRoute(parseHash(window.location.hash));
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  if (route.mode === "player") {
    return <PlayerPage sessionId={route.sessionId} initialHeroId={route.heroId} />;
  }
  return <BoardPage />;
};

export default App;
