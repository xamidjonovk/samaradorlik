package uz.hokimiyat.core.network.serialization

import kotlinx.serialization.json.Json

/**
 * Single Json instance shared by the converter factory and any manual
 * decoding (error body parse in core:common, websocket frames in core:websocket).
 *
 * - ignoreUnknownKeys: backend may add fields ahead of mobile.
 * - explicitNulls = false: omit nulls on encode so PATCH bodies stay minimal.
 * - coerceInputValues: tolerate `null` where defaults are defined.
 */
val NetworkJson: Json = Json {
    ignoreUnknownKeys = true
    isLenient = true
    explicitNulls = false
    coerceInputValues = true
}
