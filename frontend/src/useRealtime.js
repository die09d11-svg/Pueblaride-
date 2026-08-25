import { useEffect, useRef } from "react";
import { websocketUrl } from "./api";

export default function useRealtime(onEvent, enabled = true) {
  const callbackRef = useRef(onEvent);
  callbackRef.current = onEvent;

  useEffect(() => {
    if (!enabled) return undefined;
    let socket;
    let stopped = false;
    let reconnectTimer;
    let pingTimer;

    function connect() {
      if (stopped) return;
      socket = new WebSocket(websocketUrl());
      socket.onopen = () => {
        pingTimer = setInterval(() => {
          if (socket?.readyState === WebSocket.OPEN) socket.send("ping");
        }, 25000);
      };
      socket.onmessage = (event) => {
        try {
          callbackRef.current?.(JSON.parse(event.data));
        } catch (_) {}
      };
      socket.onclose = () => {
        clearInterval(pingTimer);
        if (!stopped) reconnectTimer = setTimeout(connect, 1800);
      };
    }

    connect();
    return () => {
      stopped = true;
      clearInterval(pingTimer);
      clearTimeout(reconnectTimer);
      socket?.close();
    };
  }, [enabled]);
}
