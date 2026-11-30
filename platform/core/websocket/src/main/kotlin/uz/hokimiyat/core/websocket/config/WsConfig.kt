package uz.hokimiyat.core.websocket.config

/**
 * Runtime config for the WebSocket client. Provided by app-level Hilt module
 * so the library remains agnostic to BuildConfig flavors.
 *
 * @property baseUrl absolute ws root, e.g. "wss://hokimiyat.uz/ws" or
 *   "ws://10.0.2.2/ws" for the emulator. No trailing slash — the client
 *   appends `/<userId>?token=<access_token>`.
 */
data class WsConfig(
    val baseUrl: String,
)
