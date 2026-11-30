package uz.hokimiyat.core.designsystem.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider

/**
 * Light color scheme — Voicely (day).
 *
 *  - background = light bg (#F4F3FB) — soft lilac-tinted page
 *  - surface    = white (#FFFFFF) — cards / panels sit above the bg
 *  - primary    = accent (#7C5CFC) — the single structural accent
 *  - outline    = light hairline (#E9E5F5)
 */
private val LightColorScheme = lightColorScheme(
    primary              = Palette.Accent,
    onPrimary            = Palette.White,
    primaryContainer     = Palette.StatInProgressContLight, // #EEEDFF
    onPrimaryContainer   = Palette.AccentPressed,

    secondary            = Palette.AccentLight,
    onSecondary          = Palette.White,
    secondaryContainer   = Palette.StatReviewContLight,     // #F3ECFF
    onSecondaryContainer = Palette.StatReviewLight,

    tertiary             = Palette.AccentPressed,
    onTertiary           = Palette.White,
    tertiaryContainer    = Palette.StatInProgressContLight,
    onTertiaryContainer  = Palette.AccentPressed,

    error                = Palette.StatBlokLight,
    onError              = Palette.White,
    errorContainer       = Palette.StatBlokContLight,
    onErrorContainer     = Palette.StatBlokLight,

    background           = Palette.LightBg,
    onBackground         = Palette.LightTextHi,

    surface              = Palette.LightCard,
    onSurface            = Palette.LightTextHi,
    surfaceVariant       = Palette.LightBg,
    onSurfaceVariant     = Palette.LightTextMuted,
    surfaceTint          = Palette.Accent,

    outline              = Palette.LightBorder,
    outlineVariant       = Palette.LightBorder,
    scrim                = Palette.Black,
    inverseSurface       = Palette.DarkCard,
    inverseOnSurface     = Palette.DarkTextHi,
    inversePrimary       = Palette.AccentLight,
)

/**
 * Dark color scheme — Voicely (night). The primary, dark-first mode.
 * Deep #0D0B1F backgrounds, #1A1730 cards, purple accent that reads as
 * the lighter #B58BFF where it must sit on dark chrome.
 */
private val DarkColorScheme = darkColorScheme(
    primary              = Palette.Accent,       // #7C5CFC — gradient CTAs / FAB
    onPrimary            = Palette.White,
    primaryContainer     = Palette.AccentPressed,
    onPrimaryContainer   = Palette.AccentSoft,

    secondary            = Palette.AccentLight,  // #B58BFF — active tab / emphasis
    onSecondary          = Palette.DarkBg,
    secondaryContainer   = Palette.StatReviewContDark,
    onSecondaryContainer = Palette.AccentSoft,

    tertiary             = Palette.AccentLight,
    onTertiary           = Palette.DarkBg,
    tertiaryContainer    = Palette.AccentPressed,
    onTertiaryContainer  = Palette.AccentSoft,

    error                = Palette.StatBlok,
    onError              = Palette.DarkBg,
    errorContainer       = Palette.StatBlokContDark,
    onErrorContainer     = Palette.StatBlok,

    background           = Palette.DarkBg,
    onBackground         = Palette.DarkTextHi,

    surface              = Palette.DarkCard,
    onSurface            = Palette.DarkTextHi,
    surfaceVariant       = Palette.DarkCardAlt,
    onSurfaceVariant     = Palette.DarkTextMid,
    surfaceTint          = Palette.AccentLight,

    outline              = Palette.DarkBorder,
    outlineVariant       = Palette.DarkBorder,
    scrim                = Palette.Black,
    inverseSurface       = Palette.LightCard,
    inverseOnSurface     = Palette.LightTextHi,
    inversePrimary       = Palette.AccentPressed,
)

/**
 * Root theme. Wrap the activity content and every preview in this. Dynamic
 * color (Material You) is intentionally disabled — Voicely branding is fixed
 * regardless of device wallpaper. The app is dark-first by design.
 */
@Composable
fun HokimiyatTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    customization: UiCustomization = UiCustomization.Default,
    content: @Composable () -> Unit,
) {
    val c = customization.sanitized()
    val baseScheme = if (darkTheme) DarkColorScheme else LightColorScheme
    val colorScheme = baseScheme.customized(c, dark = darkTheme)
    val semantic    = if (darkTheme) DarkSemanticColors else LightSemanticColors
    val typography  = HokimiyatTypography.customized(c)
    val shapes      = HokimiyatShapes.customized(c)

    CompositionLocalProvider(
        LocalSemanticColors provides semantic,
        LocalUiCustomization provides c,
    ) {
        MaterialTheme(
            colorScheme = colorScheme,
            typography  = typography,
            shapes      = shapes,
            content     = content,
        )
    }
}
