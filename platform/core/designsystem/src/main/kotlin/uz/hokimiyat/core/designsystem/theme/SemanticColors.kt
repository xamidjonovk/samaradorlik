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

internal val DarkSemanticColors = SemanticColors(
    success = Palette.Emerald500,
    onSuccess = Palette.Slate950,
    successContainer = Palette.Emerald600,
    warning = Palette.Amber500,
    onWarning = Palette.Slate950,
    warningContainer = Palette.Amber600,
    danger = Palette.Rose500,
    onDanger = Palette.Slate950,
    dangerContainer = Palette.Rose600,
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
