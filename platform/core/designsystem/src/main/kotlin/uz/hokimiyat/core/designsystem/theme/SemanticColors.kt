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
    success = Palette.StatDoneLight,              // #059669
    onSuccess = Palette.White,
    successContainer = Palette.StatDoneContLight, // #D1FAE5
    warning = Palette.StatDelayedLight,           // #D97706
    onWarning = Palette.White,
    warningContainer = Palette.StatDelayedContLight, // #FEF3C7
    danger = Palette.StatBlokLight,               // #BE123C
    onDanger = Palette.White,
    dangerContainer = Palette.StatBlokContLight,  // #FFE4E6
)

// Dark-mode semantic ramp. Each role pairs a BRIGHT foreground (legible both as
// chip/badge text over its deep container AND as a text-button label on the dark
// app surface) with a DEEP, low-luminance container. The previous values placed
// foreground and container on adjacent mid-tones of the same hue (e.g. green text
// on a green container), which collapsed to unreadable in dark mode. `on*` stays
// dark for the inverse case — a bright role color used as a filled button fill.
internal val DarkSemanticColors = SemanticColors(
    success = Palette.StatDone,               // #4ADE80 — chip/button text
    onSuccess = Palette.Slate950,
    successContainer = Palette.StatDoneContDark, // rgba(74,222,128,.14)
    warning = Palette.StatDelayed,            // #FBBF24
    onWarning = Palette.Slate950,
    warningContainer = Palette.StatDelayedContDark, // rgba(251,191,36,.16)
    danger = Palette.StatBlok,                // #FB7185
    onDanger = Palette.Slate950,
    dangerContainer = Palette.StatBlokContDark,  // rgba(251,113,133,.16)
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
