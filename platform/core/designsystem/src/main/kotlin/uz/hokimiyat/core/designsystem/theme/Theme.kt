package uz.hokimiyat.core.designsystem.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider

private val LightColorScheme = lightColorScheme(
    primary = Palette.Indigo600,
    onPrimary = Palette.White,
    primaryContainer = Palette.Indigo100,
    onPrimaryContainer = Palette.Indigo800,

    secondary = Palette.Slate600,
    onSecondary = Palette.White,
    secondaryContainer = Palette.Slate100,
    onSecondaryContainer = Palette.Slate800,

    tertiary = Palette.Indigo500,
    onTertiary = Palette.White,
    tertiaryContainer = Palette.Indigo50,
    onTertiaryContainer = Palette.Indigo700,

    error = Palette.Rose700,
    onError = Palette.White,
    errorContainer = Palette.Rose100,
    onErrorContainer = Palette.Rose700,

    background = Palette.Slate50,
    onBackground = Palette.Slate900,
    surface = Palette.White,
    onSurface = Palette.Slate900,
    surfaceVariant = Palette.Slate100,
    onSurfaceVariant = Palette.Slate700,
    surfaceTint = Palette.Indigo600,

    outline = Palette.Slate300,
    outlineVariant = Palette.Slate200,
    scrim = Palette.Black,
    inverseSurface = Palette.Slate900,
    inverseOnSurface = Palette.Slate100,
    inversePrimary = Palette.Indigo400,
)

private val DarkColorScheme = darkColorScheme(
    primary = Palette.Indigo400,
    onPrimary = Palette.Indigo800,
    primaryContainer = Palette.Indigo700,
    onPrimaryContainer = Palette.Indigo100,

    secondary = Palette.Slate400,
    onSecondary = Palette.Slate900,
    secondaryContainer = Palette.Slate700,
    onSecondaryContainer = Palette.Slate100,

    tertiary = Palette.Indigo400,
    onTertiary = Palette.Slate900,
    tertiaryContainer = Palette.Indigo700,
    onTertiaryContainer = Palette.Indigo100,

    error = Palette.Rose500,
    onError = Palette.Slate950,
    errorContainer = Palette.Rose700,
    onErrorContainer = Palette.Rose100,

    background = Palette.Slate950,
    onBackground = Palette.Slate100,
    surface = Palette.Slate900,
    onSurface = Palette.Slate100,
    surfaceVariant = Palette.Slate800,
    onSurfaceVariant = Palette.Slate300,
    surfaceTint = Palette.Indigo400,

    outline = Palette.Slate600,
    outlineVariant = Palette.Slate700,
    scrim = Palette.Black,
    inverseSurface = Palette.Slate100,
    inverseOnSurface = Palette.Slate900,
    inversePrimary = Palette.Indigo700,
)

/**
 * Root theme. Wrap the activity content + every preview in this. Dynamic color
 * (Material You) is intentionally disabled — gov branding requires the
 * indigo/slate palette regardless of device wallpaper.
 */
@Composable
fun HokimiyatTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    val colorScheme = if (darkTheme) DarkColorScheme else LightColorScheme
    val semantic = if (darkTheme) DarkSemanticColors else LightSemanticColors

    CompositionLocalProvider(LocalSemanticColors provides semantic) {
        MaterialTheme(
            colorScheme = colorScheme,
            typography = HokimiyatTypography,
            shapes = HokimiyatShapes,
            content = content,
        )
    }
}
