package uz.hokimiyat.core.websocket.client

/**
 * Public state surface so screens can render an "offline" badge or trigger a
 * one-shot reconnect button. Reflects the underlying socket — [Disconnected]
 * means either no intent to connect or no successful handshake yet.
 */
enum class ConnectionState {
    Disconnected,
    Connecting,
    Connected,
}
