import { clearSession, getAccessToken, refreshAccessToken } from "./auth";

const WS_BASE =
  process.env.NEXT_PUBLIC_WS_URL ||
  (typeof window !== "undefined"
    ? `${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.host}`
    : "");

const MAX_BACKOFF_MS = 30_000;
const MAX_RECONNECT_ATTEMPTS = 10;

type RevokedCb = () => void;

let ws: WebSocket | null = null;
let revoked = false;
let attempt = 0;
let stopped = false;
const listeners: Set<RevokedCb> = new Set();

function backoffDelay(n: number): number {
  return Math.min(MAX_BACKOFF_MS, 1000 * Math.pow(2, n));
}

export function onRevoked(cb: RevokedCb): () => void {
  listeners.add(cb);
  return () => listeners.delete(cb);
}

export function triggerRevocation(): void {
  if (revoked) return;
  revoked = true;
  listeners.forEach((cb) => {
    try { cb(); } catch { /* ignore */ }
  });
}

export function connect(): void {
  if (revoked || stopped) return;
  if (typeof window === "undefined") return;
  const token = getAccessToken();
  if (!token) return;
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;

  const url = `${WS_BASE}/ws/user?token=${encodeURIComponent(token)}`;
  const socket = new WebSocket(url);
  ws = socket;

  socket.onopen = () => {
    attempt = 0;
  };

  socket.onmessage = (ev) => {
    try {
      const data = JSON.parse(ev.data);
      if (data.type === "session_revoked") {
        triggerRevocation();
      }
      // 其他如 ping 忽略
    } catch { /* ignore */ }
  };

  socket.onclose = async (ev) => {
    ws = null;
    if (revoked || stopped) return;
    if (ev.code === 4401) {
      triggerRevocation();
      return;
    }
    if (ev.code === 4001) {
      const ok = await refreshAccessToken();
      if (!ok) {
        clearSession();
        triggerRevocation();
        return;
      }
      attempt = 0;
      connect();
      return;
    }
    if (attempt >= MAX_RECONNECT_ATTEMPTS) return;
    const delay = backoffDelay(attempt++);
    setTimeout(connect, delay);
  };
}

export function disconnect(): void {
  stopped = true;
  if (ws) {
    try { ws.close(1000, "client signout"); } catch { /* ignore */ }
    ws = null;
  }
}

export function _resetForTest(): void {
  ws = null;
  revoked = false;
  attempt = 0;
  stopped = false;
  listeners.clear();
}
