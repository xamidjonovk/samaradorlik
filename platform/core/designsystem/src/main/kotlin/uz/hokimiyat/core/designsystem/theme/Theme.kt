package uz.hokimiyat.core.designsystem.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider

/**
 * Light color scheme — Notion Analysis spec.
 *
 * Discipline:
 *  - background = canvas-soft (#f6f5f4) — warm paper, never clinical white
 *  - surface     = white (#ffffff) — cards and panels sit above the canvas
 *  - primary     = NotionBlue (#0075de) — the SINGLE structural accent
 *  - secondary   = DeepIndigo (#213183) — hero band only, not repeated fills
 *  - outline / outlineVariant = hairline (#e6e6e6) — hairline elevation
 *  - Sticker accents (AccentSky/Purple/Pink/Orange/Teal/Green) are NOT wired
 *    into primary/secondary/tertiary — they are decorative only.
 */
private val LightColorScheme = lightColorScheme(
    primary             = Palette.NotionBlue,
    onPrimary           = Palette.White,
    primaryContainer    = Palette.Indigo100,         // soft blue tint for containers
    onPrimaryContainer  = Palette.NotionBlueActive,

    secondary           = Palette.DeepIndigo,
    onSecondary         = Palette.White,
    secondaryContainer  = Palette.Indigo50,
    onSecondaryContainer = Palette.DeepIndigo,

    tertiary            = Palette.NotionBlueActive,
    onTertiary          = Palette.White,
    tertiaryContainer   = Palette.Indigo100,
    onTertiaryContainer = Palette.DeepIndigo,

    error               = Palette.Rose700,
    onError             = Palette.White,
    errorContainer      = Palette.Rose100,
    onErrorContainer    = Palette.Rose700,

    background          = Palette.CanvasSoft,        // warm paper canvas
    onBackground        = Palette.Ink,

    surface             = Palette.Canvas,            // white card / panel surface
    onSurface           = Palette.Ink,
    surfaceVariant      = Palette.CanvasSoft,
    onSurfaceVariant    = Palette.InkMuted,
    surfaceTint         = Palette.NotionBlue,

    outline             = Palette.Hairline,          // hairline borders
    outlineVariant      = Palette.Hairline,
    scrim               = Palette.Black,
    inverseSurface      = Palette.InkSecondary,
    inverseOnSurface    = Palette.CanvasSoft,
    inversePrimary      = Palette.AccentSky,
)

/**
 * Dark color scheme — mirrors Notion's night-mode sensibility.
 * The warm-canvas discipline inverts: deep ink backgrounds, lighter type,
 * and the same single structural blue for actions.
 */
private val DarkColorScheme = darkColorScheme(
    primary             = Palette.AccentSky,         // lighter blue legible on dark
    onPrimary           = Palette.Ink,
    primaryContainer    = Palette.NotionBlueActive,
    onPrimaryContainer  = Palette.Indigo100,

    secondary           = Palette.Indigo400,         // softened indigo on dark
    onSecondary         = Palette.Ink,
    secondaryContainer  = Palette.DeepIndigo,
    onSecondaryContainer = Palette.Indigo100,

    tertiary            = Palette.AccentSky,
    onTertiary          = Palette.Ink,
    tertiaryContainer   = Palette.NotionBlueActive,
    onTertiaryContainer = Palette.Indigo100,

    error               = Palette.Rose500,
    onError             = Palette.Slate950,
    errorContainer      = Palette.Rose700,
    onErrorContainer    = Palette.Rose100,

    background          = Palette.Slate950,
    onBackground        = Palette.Slate100,

    surface             = Palette.Slate900,
    onSurface           = Palette.Slate100,
    surfaceVariant      = Palette.Slate800,
    onSurfaceVariant    = Palette.Slate300,
    surfaceTint         = Palette.AccentSky,

    outline             = Palette.Slate600,
    outlineVariant      = Palette.Slate700,
    scrim               = Palette.Black,
    inverseSurface      = Palette.Slate100,
    inverseOnSurface    = Palette.Slate900,
    inversePrimary      = Palette.NotionBlueActive,
)

/**
 * Root theme. Wrap the activity content and every preview in this. Dynamic
 * color (Material You) is intentionally disabled — gov branding requires the
 * Notion Analysis palette regardless of device wallpaper.
 */
@Composable
fun HokimiyatTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    val colorScheme = if (darkTheme) DarkColorScheme else LightColorScheme
    val semantic    = if (darkTheme) DarkSemanticColors else LightSemanticColors

    CompositionLocalProvider(LocalSemanticColors provides semantic) {
        MaterialTheme(
            colorScheme = colorScheme,
            typography  = HokimiyatTypography,
            shapes      = HokimiyatShapes,
            content     = content,
        )
    }
}
