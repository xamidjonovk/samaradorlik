import Cookies from "js-cookie";
import type { WsEvent } from "@hokimiyat/shared/types";

type EventHandler = (event: WsEvent) => void;

// Backend WS auth-failure close code (backend/app/api/v1/ws.py line 68).
// The server closes with 4001 when the token is missing or invalid.
const WS_AUTH_FAIL_CODE = 4001;

/**
 * Ensure the access token is valid before opening a new WS connection.
 *
 * - If no user is logged in (accessExpiresAt is null), throws so the
 *   caller can stop the reconnect loop entirely.
 * - If the token is within 60 s of expiry (or already expired), calls
 *   refreshAccessToken() through the same single-flight gate used by
 *   all API calls.  This guarantees exactly one refresh request even if
 *   multiple subsystems (WS + proactive timer) both notice the expiry.
 * - Returns the current valid access token.
 */
async function ensureFreshToken(): Promise<string> {
  // Dynamic import avoids the circular dep: ws → authStore → apiClient → ws
  const { useAuthStore } = await import("@/store/authStore");
  const expiresAt = useAuthStore.getState().accessExpiresAt;

  if (expiresAt === null) {
    throw new Error("[WS] No active session — stopping reconnect loop.");
  }

  const secondsUntilExpiry = (expiresAt - Date.now()) / 1000;
  if (secondsUntilExpiry <= 60) {
    const { refreshAccessToken } = await import("@/lib/apiClient");
    return refreshAccessToken();
  }

  const token = Cookies.get("access_token");
  if (!token) {
    throw new Error("[WS] No access token cookie — stopping reconnect loop.");
  }
  return token;
}

class WebSocketClient {
  private ws: WebSocket | null = null;
  private userId: string | null = null;
  private handlers: Map<string, Set<EventHandler>> = new Map();
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private reconnectDelay = 2000;
  private pingInterval: ReturnType<typeof setInterval> | null = null;
  // projects-2jnn.3 — task subscriptions persist across reconnects so
  // mounted views (TaskDrawer) keep receiving comment.* events without
  // re-subscribing themselves.
  private taskSubs: Set<string> = new Set();

  connect(userId: string) {
    this.userId = userId;
    this._connect();
  }

  private _connect() {
    if (!this.userId) return;

    const token = Cookies.get("access_token");
    if (!token) return;

    const wsBase = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost/ws";
    const url = `${wsBase}/${this.userId}?token=${token}`;

    this.ws = new WebSocket(url);

    this.ws.onopen = () => {
      console.log("[WS] Connected");
      this.reconnectDelay = 2000;

      for (const taskId of this.taskSubs) {
        this._send({ action: "subscribe_task", task_id: taskId });
      }

      // Heartbeat
      this.pingInterval = setInterval(() => {
        if (this.ws?.readyState === WebSocket.OPEN) {
          this.ws.send("ping");
        }
      }, 30_000);
    };

    this.ws.onmessage = (e) => {
      if (e.data === "pong") return;
      try {
        const event: WsEvent = JSON.parse(e.data);
        this._dispatch(event);
      } catch {
        // ignore malformed
      }
    };

    this.ws.onclose = (evt) => {
      this._cleanup();

      if (evt.code === WS_AUTH_FAIL_CODE) {
        // Backend rejected the token — refresh before reconnecting.
        ensureFreshToken()
          .then((freshToken) => {
            this.reconnectDelay = Math.min(this.reconnectDelay * 1.5, 30_000);
            this._connectWithToken(freshToken);
          })
          .catch((err) => {
            console.warn("[WS] Auth refresh failed, stopping reconnect:", err);
            // apiClient already handles /login redirect on refresh failure.
          });
        return;
      }

      // Normal unexpected drop — reconnect with backoff using fresh token.
      this.reconnectTimer = setTimeout(() => {
        this.reconnectDelay = Math.min(this.reconnectDelay * 1.5, 30_000);
        ensureFreshToken()
          .then((freshToken) => this._connectWithToken(freshToken))
          .catch((err) => {
            console.warn("[WS] ensureFreshToken failed, stopping reconnect:", err);
          });
      }, this.reconnectDelay);
    };

    this.ws.onerror = () => {
      this.ws?.close();
    };
  }

  /** Open a new WS connection using an already-validated token. */
  private _connectWithToken(token: string) {
    if (!this.userId) return;
    const wsBase = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost/ws";
    const url = `${wsBase}/${this.userId}?token=${token}`;
    this.ws = new WebSocket(url);

    this.ws.onopen = () => {
      console.log("[WS] Reconnected");
      this.reconnectDelay = 2000;
      for (const taskId of this.taskSubs) {
        this._send({ action: "subscribe_task", task_id: taskId });
      }
      this.pingInterval = setInterval(() => {
        if (this.ws?.readyState === WebSocket.OPEN) {
          this.ws.send("ping");
        }
      }, 30_000);
    };

    this.ws.onmessage = (e) => {
      if (e.data === "pong") return;
      try {
        const event: WsEvent = JSON.parse(e.data);
        this._dispatch(event);
      } catch {
        // ignore malformed
      }
    };

    this.ws.onclose = (evt) => {
      this._cleanup();

      if (evt.code === WS_AUTH_FAIL_CODE) {
        ensureFreshToken()
          .then((freshToken) => {
            this.reconnectDelay = Math.min(this.reconnectDelay * 1.5, 30_000);
            this._connectWithToken(freshToken);
          })
          .catch((err) => {
            console.warn("[WS] Auth refresh failed, stopping reconnect:", err);
          });
        return;
      }

      this.reconnectTimer = setTimeout(() => {
        this.reconnectDelay = Math.min(this.reconnectDelay * 1.5, 30_000);
        ensureFreshToken()
          .then((freshToken) => this._connectWithToken(freshToken))
          .catch((err) => {
            console.warn("[WS] ensureFreshToken failed, stopping reconnect:", err);
          });
      }, this.reconnectDelay);
    };

    this.ws.onerror = () => {
      this.ws?.close();
    };
  }

  private _cleanup() {
    if (this.pingInterval) {
      clearInterval(this.pingInterval);
      this.pingInterval = null;
    }
  }

  disconnect() {
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    this._cleanup();
    this.ws?.close();
    this.ws = null;
    this.userId = null;
    this.taskSubs.clear();
  }

  private _send(payload: Record<string, unknown>) {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(payload));
    }
  }

  subscribeTask(taskId: string) {
    if (this.taskSubs.has(taskId)) return;
    this.taskSubs.add(taskId);
    this._send({ action: "subscribe_task", task_id: taskId });
  }

  unsubscribeTask(taskId: string) {
    if (!this.taskSubs.delete(taskId)) return;
    this._send({ action: "unsubscribe_task", task_id: taskId });
  }

  on(eventType: string, handler: EventHandler) {
    if (!this.handlers.has(eventType)) {
      this.handlers.set(eventType, new Set());
    }
    this.handlers.get(eventType)!.add(handler);
    return () => this.off(eventType, handler);
  }

  off(eventType: string, handler: EventHandler) {
    this.handlers.get(eventType)?.delete(handler);
  }

  private _dispatch(event: WsEvent) {
    // Dispatch to specific listeners
    this.handlers.get(event.event)?.forEach((h) => h(event));
    // Dispatch to wildcard listeners
    this.handlers.get("*")?.forEach((h) => h(event));
  }
}

// Singleton
export const wsClient = new WebSocketClient();
