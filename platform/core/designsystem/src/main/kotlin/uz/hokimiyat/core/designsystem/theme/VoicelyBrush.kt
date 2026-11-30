package uz.hokimiyat.core.designsystem.theme

import androidx.compose.runtime.Composable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color

/**
 * Voicely gradient helpers. The design leans on 135° linear gradients for the
 * accent (FAB, CTAs, active chips) and for identity avatars. Kept here so every
 * screen paints the exact same brushes instead of re-deriving stops locally.
 */
object VoicelyBrush {

    /**
     * Static 135° accent gradient using the STOCK Voicely purple. Prefer the
     * composable [accent] below in screen code so the user's chosen accent
     * preset is honored; this is kept for non-composable / preview contexts.
     */
    val accent: Brush = diagonal135(Palette.Accent, Palette.AccentGradEnd)

    /** Pressed-state accent gradient — slightly darker. */
    val accentPressed: Brush = diagonal135(Palette.AccentPressed, Palette.AccentPressedEnd)

    /**
     * Live 135° accent gradient honoring the active [UiCustomization] accent AND
     * the current light/dark mode (dark uses the lifted accent tones).
     */
    @Composable
    @ReadOnlyComposable
    fun accent(): Brush {
        val c = LocalUiCustomization.current
        val dark = androidx.compose.foundation.isSystemInDarkTheme()
        return diagonal135(c.accentSolidFor(dark), c.accentGradientEndFor(dark))
    }

    /** 135° linear gradient across a top-left → bottom-right diagonal. */
    fun diagonal135(start: Color, end: Color): Brush = Brush.linearGradient(
        colors = listOf(start, end),
        start = Offset(0f, 0f),
        end = Offset.Infinite, // TL → BR ≈ 135° for square-ish bounds
    )

    /**
     * Deterministic identity-avatar gradient chosen from the Voicely avatar
     * palette by hashing [seed] (usually a name or initials). Same seed always
     * yields the same gradient so a person's avatar is stable across screens.
     */
    fun avatar(seed: String): Brush {
        val pairs = listOf(
            Palette.AvTealA to Palette.AvTealB,
            Palette.AvPinkA to Palette.AvPinkB,
            Palette.AvVioletA to Palette.AvVioletB,
            Palette.AvAmberA to Palette.AvAmberB,
            Palette.AvPurpleA to Palette.AvPurpleB,
            Palette.Accent to Palette.AccentLight,
        )
        val idx = (seed.fold(0) { acc, c -> acc * 31 + c.code } % pairs.size + pairs.size) % pairs.size
        val (a, b) = pairs[idx]
        return diagonal135(a, b)
    }
}
