package uz.hokimiyat.core.network.config

/**
 * Runtime network configuration. Provided by app-level Hilt module so the
 * library remains agnostic to BuildConfig flavors.
 *
 * @property baseUrl absolute API root, e.g. "https://hokimiyat.uz/api/v1/" or
 *   "http://10.0.2.2/api/v1/" for the emulator. Trailing slash required —
 *   Retrofit refuses URLs without it.
 * @property isDebug toggles HttpLoggingInterceptor body-level logs.
 */
data class NetworkConfig(
    val baseUrl: String,
    val isDebug: Boolean,
)
