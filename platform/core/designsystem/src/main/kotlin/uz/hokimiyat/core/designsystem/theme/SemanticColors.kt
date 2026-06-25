package uz.hokimiyat.core.designsystem.theme

import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.ui.graphics.Color

/**
 * Status colors that don't fit Material3's role taxonomy (success, warning,
 * info). Mirrors mobile's NativeWind tokens so screen-level styling stays
 * portable between platforms.
 */
@Immutable
data class SemanticColors(
    val success: Color,
    val onSuccess: Color,
    val successContainer: Color,
    val warning: Color,
    val onWarning: Color,
    val warningContainer: Color,
    val danger: Color,
    val onDanger: Color,
    val dangerContainer: Color,
)

internal val LightSemanticColors = SemanticColors(
    success = Palette.Emerald600,
    onSuccess = Palette.White,
    successContainer = Palette.Emerald100,
    warning = Palette.Amber600,
    onWarning = Palette.White,
    warningContainer = Palette.Amber100,
    danger = Palette.Rose700,
    onDanger = Palette.White,
    dangerContainer = Palette.Rose100,
)

// Dark-mode semantic ramp. Each role pairs a BRIGHT foreground (legible both as
// chip/badge text over its deep container AND as a text-button label on the dark
// app surface) with a DEEP, low-luminance container. The previous values placed
// foreground and container on adjacent mid-tones of the same hue (e.g. green text
// on a green container), which collapsed to unreadable in dark mode. `on*` stays
// dark for the inverse case — a bright role color used as a filled button fill.
internal val DarkSemanticColors = SemanticColors(
    success = Color(0xFF4ADE80),          // bright green — chip/button text
    onSuccess = Palette.Slate950,
    successContainer = Color(0xFF14331F), // deep green — chip/banner background
    warning = Color(0xFFFBBF24),          // bright amber
    onWarning = Palette.Slate950,
    warningContainer = Color(0xFF3D2D08), // deep amber
    danger = Color(0xFFFB7185),           // bright rose
    onDanger = Palette.Slate950,
    dangerContainer = Color(0xFF4A1421),  // deep rose
)

internal val LocalSemanticColors = compositionLocalOf<SemanticColors> {
    error("SemanticColors not provided — wrap UI in HokimiyatTheme")
}

object HokimiyatColors {
    val semantic: SemanticColors
        @Composable
        @ReadOnlyComposable
        get() = LocalSemanticColors.current
}
