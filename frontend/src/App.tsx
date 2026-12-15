import React, { useEffect, useState } from "react";
import { BoardPage } from "./pages/BoardPage";
import { PlayerPage } from "./pages/PlayerPage";
import { PreviewPage } from "./pages/PreviewPage";
import { ErrorBoundary } from "./components/ErrorBoundary";

type Route =
  | { mode: "board" }
  | { mode: "preview" }
  | { mode: "player"; sessionId: number; heroId?: string };

function parseHash(hash: string): Route {
  const clean = hash.replace(/^#/, "");
  if (clean === "/preview" || clean.startsWith("/preview/")) {
    return { mode: "preview" };
  }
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

  if (route.mode === "preview") {
    return <ErrorBoundary><PreviewPage /></ErrorBoundary>;
  }
  if (route.mode === "player") {
    return <ErrorBoundary><PlayerPage sessionId={route.sessionId} initialHeroId={route.heroId} /></ErrorBoundary>;
  }
  return <ErrorBoundary><BoardPage /></ErrorBoundary>;
};

export default App;
