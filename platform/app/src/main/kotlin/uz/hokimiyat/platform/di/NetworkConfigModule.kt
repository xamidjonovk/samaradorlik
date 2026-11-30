package uz.hokimiyat.platform.di

import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton
import uz.hokimiyat.core.network.config.NetworkConfig
import uz.hokimiyat.core.websocket.config.WsConfig
import uz.hokimiyat.platform.BuildConfig

/**
 * App-owned network config. BuildConfig.API_BASE_URL is supplied by
 * `./platform/build-android.sh` (projects-yjc.14) — matching the
 * EXPO_PUBLIC_API_URL flow on mobile. Default falls back to the emulator
 * loopback so a clean checkout still builds without env overrides.
 */
@Module
@InstallIn(SingletonComponent::class)
object NetworkConfigModule {

    @Provides
    @Singleton
    fun provideNetworkConfig(): NetworkConfig = NetworkConfig(
        baseUrl = resolveBaseUrl(),
        isDebug = BuildConfig.DEBUG,
    )

    @Provides
    @Singleton
    fun provideWsConfig(): WsConfig = WsConfig(baseUrl = resolveWsBaseUrl())

    private fun resolveBaseUrl(): String {
        val configured = BuildConfig.API_BASE_URL
        return if (configured.isNotBlank()) configured else DEFAULT_EMULATOR_BASE_URL
    }

    private fun resolveWsBaseUrl(): String {
        val configured = BuildConfig.WS_BASE_URL
        return if (configured.isNotBlank()) configured else DEFAULT_EMULATOR_WS_URL
    }

    // 10.0.2.2 is the Android emulator's alias for the host loopback.
    private const val DEFAULT_EMULATOR_BASE_URL = "https://xn--nv8h.uz/api/v1/"
    private const val DEFAULT_EMULATOR_WS_URL = "wss://xn--nv8h.uz/ws"
}
