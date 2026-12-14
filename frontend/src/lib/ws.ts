import { useEffect, useRef, useState } from "react";
import type { SessionSnapshot } from "./types";

export interface WsMessage extends Partial<SessionSnapshot> {
  type: "sync" | "state_updated" | "overlord_turn_resolved" | "error";
  detail?: string;
}

export function useSessionSocket(
  sessionId: number | null,
  onMessage: (msg: WsMessage) => void
) {
  const [connected, setConnected] = useState(false);
  const cbRef = useRef(onMessage);
  cbRef.current = onMessage;

  useEffect(() => {
    if (!sessionId) {
      setConnected(false);
      return;
    }
    let alive = true;
    let ws: WebSocket | null = null;
    let retryTimer: number | null = null;

    const connect = () => {
      if (!alive) return;
      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      const url = `${proto}//${window.location.host}/ws/${sessionId}`;
      ws = new WebSocket(url);
      ws.onopen = () => {
        if (alive) setConnected(true);
      };
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data) as WsMessage;
          cbRef.current(msg);
        } catch {
          // ignore malformed frames
        }
      };
      ws.onclose = () => {
        if (!alive) return;
        setConnected(false);
        retryTimer = window.setTimeout(connect, 2000);
      };
      ws.onerror = () => {
        ws?.close();
      };
    };

    connect();
    return () => {
      alive = false;
      if (retryTimer) window.clearTimeout(retryTimer);
      ws?.close();
    };
  }, [sessionId]);

  return connected;
}
