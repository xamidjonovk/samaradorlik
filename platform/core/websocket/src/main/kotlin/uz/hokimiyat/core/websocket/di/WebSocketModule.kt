package uz.hokimiyat.core.websocket.di

import dagger.Module
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent

/**
 * No bindings yet — [uz.hokimiyat.core.websocket.client.WebSocketClient] is a
 * @Singleton with @Inject constructor, and [uz.hokimiyat.core.websocket.config.WsConfig]
 * is provided by app-level NetworkConfigModule. Module kept as an explicit
 * @InstallIn marker so Hilt picks up future bindings (topic dispatcher, mock
 * client for tests) without callers having to wire a new module.
 */
@Module
@InstallIn(SingletonComponent::class)
object WebSocketModule
