import { AppState, type AppStateStatus } from "react-native";
import type { WsEvent } from "@hokimiyat/shared/types";
import { getAccessTokenSync } from "./storage";

type EventHandler = (event: WsEvent) => void;

const WS_BASE = process.env.EXPO_PUBLIC_WS_URL || "ws://localhost/ws";

class MobileWebSocketClient {
  private ws: WebSocket | null = null;
  private userId: string | null = null;
  private handlers: Map<string, Set<EventHandler>> = new Map();
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private reconnectDelay = 2000;
  private pingInterval: ReturnType<typeof setInterval> | null = null;
  private appStateSub: { remove(): void } | null = null;
  private connected = false;
  private explicitlyClosed = false;

  connect(userId: string) {
    this.userId = userId;
    this.explicitlyClosed = false;

    if (!this.appStateSub) {
      this.appStateSub = AppState.addEventListener(
        "change",
        this.onAppStateChange,
      );
    }

    if (AppState.currentState === "active") {
      this.open();
    }
  }

  private onAppStateChange = (state: AppStateStatus) => {
    if (state === "active") {
      if (!this.connected && !this.explicitlyClosed && this.userId) {
        this.open();
      }
    } else if (state === "background" || state === "inactive") {
      this.dropSocket();
    }
  };

  private open() {
    if (!this.userId) return;
    if (this.ws && this.ws.readyState === WebSocket.OPEN) return;

    const token = getAccessTokenSync();
    if (!token) return;

    const url = `${WS_BASE}/${this.userId}?token=${token}`;
    this.ws = new WebSocket(url);

    this.ws.onopen = () => {
      this.connected = true;
      this.reconnectDelay = 2000;

      this.pingInterval = setInterval(() => {
        if (this.ws?.readyState === WebSocket.OPEN) {
          this.ws.send("ping");
        }
      }, 30_000);
    };

    this.ws.onmessage = (e) => {
      if (typeof e.data !== "string") return;
      if (e.data === "pong") return;
      try {
        const event: WsEvent = JSON.parse(e.data);
        this.dispatch(event);
      } catch {
        // ignore malformed
      }
    };

    this.ws.onclose = () => {
      this.connected = false;
      this.clearTimers();

      if (this.explicitlyClosed) return;
      if (AppState.currentState !== "active") return;

      this.reconnectTimer = setTimeout(() => {
        this.reconnectDelay = Math.min(this.reconnectDelay * 1.5, 30_000);
        this.open();
      }, this.reconnectDelay);
    };

    this.ws.onerror = () => {
      this.ws?.close();
    };
  }

  private dropSocket() {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    this.clearTimers();
    this.connected = false;
    if (this.ws) {
      // onclose will fire but explicitlyClosed guards reconnect if disconnect() called
      this.ws.onclose = null;
      this.ws.close();
      this.ws = null;
    }
  }

  private clearTimers() {
    if (this.pingInterval) {
      clearInterval(this.pingInterval);
      this.pingInterval = null;
    }
  }

  disconnect() {
    this.explicitlyClosed = true;
    this.userId = null;
    this.dropSocket();
    this.appStateSub?.remove();
    this.appStateSub = null;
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

  private dispatch(event: WsEvent) {
    this.handlers.get(event.event)?.forEach((h) => h(event));
    this.handlers.get("*")?.forEach((h) => h(event));
  }
}

export const wsClient = new MobileWebSocketClient();
