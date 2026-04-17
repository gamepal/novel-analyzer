"use client";
import { useEffect, useRef, useState } from "react";

export function useTaskWebSocket(taskId: string) {
  const [progress, setProgress] = useState<Record<string, unknown> | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    const token = localStorage.getItem("token");
    if (!token) return;
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${protocol}//${window.location.host}/ws/tasks/${taskId}?token=${token}`);
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.type !== "ping") setProgress(data);
      } catch {}
    };
    ws.onerror = () => ws.close();
    wsRef.current = ws;
    return () => { ws.close(); };
  }, [taskId]);

  return progress;
}
