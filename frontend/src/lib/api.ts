import type {
  HealthInfo,
  RagAnswer,
  SessionListItem,
  SessionSnapshot,
  StaticCatalog,
} from "./types";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  const text = await res.text();
  const data = text ? JSON.parse(text) : {};
  if (!res.ok) {
    throw new Error(data.detail || `요청 실패 (${res.status})`);
  }
  return data as T;
}

export const api = {
  getHealth: () => request<HealthInfo>("/api/health"),
  getStatic: () => request<StaticCatalog>("/api/static"),
  listSessions: () => request<{ sessions: SessionListItem[] }>("/api/sessions"),
  createSession: (heroes: Array<{ hero_id: string; class_id: string }>, seed = 42) =>
    request<SessionSnapshot>("/api/sessions", {
      method: "POST",
      body: JSON.stringify({ quest_id: "first_blood", heroes, seed }),
    }),
  getSession: (sessionId: number) => request<SessionSnapshot>(`/api/sessions/${sessionId}`),
  applyAction: (sessionId: number, action: Record<string, unknown>) =>
    request<SessionSnapshot>(`/api/sessions/${sessionId}/actions`, {
      method: "POST",
      body: JSON.stringify({ action }),
    }),
  runOverlordTurn: (sessionId: number, mode: "ollama" | "heuristic" = "ollama") =>
    request<SessionSnapshot>(`/api/sessions/${sessionId}/overlord-turn`, {
      method: "POST",
      body: JSON.stringify({ mode }),
    }),
  askRules: (question: string) =>
    request<RagAnswer>("/api/chat/rules", {
      method: "POST",
      body: JSON.stringify({ question }),
    }),
};
