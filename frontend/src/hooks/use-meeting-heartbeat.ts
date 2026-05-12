/**
 * useMeetingHeartbeat — opens a WS /ws/meeting/{sessionId} channel and pings
 * every 10s while recording is active.
 *
 * Projects: projects-xqyx
 *
 * - On mount with a sessionId: connects and starts the 10s ping interval.
 * - On unmount (tab close, stop): closes the socket (server starts grace timer).
 * - Reconnect: if the socket drops and sessionId is still set, reconnects
 *   automatically (cancels grace timer on server).
 * - Exposes `connectionLost` flag for an optional UI badge.
 */

"use client";

import { useEffect, useRef, useState } from "react";
import Cookies from "js-cookie";

const PING_INTERVAL_MS = 10_000;
const RECONNECT_DELAY_MS = 2_000;

interface HeartbeatState {
  /** True when WS is currently disconnected (reconnecting or not started). */
  connectionLost: boolean;
}

export function useMeetingHeartbeat(
  sessionId: string | null | undefined
): HeartbeatState {
  const [connectionLost, setConnectionLost] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const reconnectRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    if (!sessionId) {
      // Clean up when session ends
      _cleanup();
      setConnectionLost(false);
      return;
    }

    _connect(sessionId);

    return () => {
      _cleanup();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId]);

  function _cleanup() {
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
    if (reconnectRef.current) {
      clearTimeout(reconnectRef.current);
      reconnectRef.current = null;
    }
    if (wsRef.current) {
      // Close cleanly — server starts grace timer
      wsRef.current.close(1000, "session_stop");
      wsRef.current = null;
    }
  }

  function _connect(sid: string) {
    if (!mountedRef.current) return;

    const token = Cookies.get("access_token");
    if (!token) {
      // No auth token — skip WS (will reconnect after login)
      return;
    }

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const host = process.env.NEXT_PUBLIC_WS_HOST || window.location.host;
    const url = `${protocol}//${host}/api/v1/ws/meeting/${sid}?token=${encodeURIComponent(token)}`;

    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => {
      if (!mountedRef.current) {
        ws.close();
        return;
      }
      setConnectionLost(false);
      // Start ping interval
      intervalRef.current = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send("ping");
        }
      }, PING_INTERVAL_MS);
    };

    ws.onmessage = (_evt) => {
      // "pong" from server — no action needed
    };

    ws.onclose = (evt) => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
        intervalRef.current = null;
      }
      if (!mountedRef.current) return;
      if (evt.code === 1000) {
        // Clean close (session stopped) — don't reconnect
        setConnectionLost(false);
        return;
      }
      // Unexpected drop — show badge and reconnect
      setConnectionLost(true);
      reconnectRef.current = setTimeout(() => {
        if (mountedRef.current && sid === sessionId) {
          _connect(sid);
        }
      }, RECONNECT_DELAY_MS);
    };

    ws.onerror = () => {
      setConnectionLost(true);
    };
  }

  return { connectionLost };
}
