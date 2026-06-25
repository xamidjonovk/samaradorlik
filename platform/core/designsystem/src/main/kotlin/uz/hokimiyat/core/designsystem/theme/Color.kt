package uz.hokimiyat.core.designsystem.theme

import androidx.compose.ui.graphics.Color

/**
 * Notion Analysis palette tokens used by the Hokimiyat design system.
 * Values mirror the "Notion Analysis" spec (PLATFORM_DESIGN.md) — a warm
 * paper canvas, near-black Inter type, and a single confident blue, with a
 * decorative sticker palette for personality.
 *
 * PUBLIC API STABILITY: the original Tailwind-named members (Slate*, Indigo*,
 * Rose*, Emerald*, Amber*, Sky*, Violet*, Orange*, Chart*) are preserved with
 * values retuned toward the Notion palette where semantically appropriate.
 * They are still referenced by 12+ consumer files; renaming them would break
 * the build. New Notion-named tokens are added below the legacy block.
 *
 * Prefer MaterialTheme.colorScheme + [HokimiyatColors.semantic] over raw
 * Palette refs in screen code; reach for Palette only when a fixed brand
 * swatch is required regardless of light/dark mode.
 */
object Palette {

    // ─── Legacy Slate — retuned to warm paper-ink ramp ───────────────────────
    // Slate50 → canvas-soft (warm off-white page background)
    val Slate50  = Color(0xFFF6F5F4) // canvas-soft
    val Slate100 = Color(0xFFEEECEA)
    val Slate200 = Color(0xFFE6E6E6) // hairline
    val Slate300 = Color(0xFFD0CBC6)
    val Slate400 = Color(0xFFA39E98) // ink-faint
    val Slate500 = Color(0xFF615D59) // ink-muted
    val Slate600 = Color(0xFF4A4643)
    val Slate700 = Color(0xFF31302E) // ink-secondary
    val Slate800 = Color(0xFF1A1918)
    val Slate900 = Color(0xFF0D0C0C)
    val Slate950 = Color(0xFF050505)

    // ─── Legacy Indigo — retuned to Notion primary/secondary blue ─────────────
    // Indigo600 is used as the primary brand color in Theme.kt
    val Indigo50  = Color(0xFFE8F1FC)
    val Indigo100 = Color(0xFFCCE0F8)
    val Indigo200 = Color(0xFF99C2F1)
    val Indigo400 = Color(0xFF62AEF0) // accent-sky
    val Indigo500 = Color(0xFF0075DE) // NotionBlue (primary CTA)
    val Indigo600 = Color(0xFF0075DE) // NotionBlue — primary (kept as Indigo600 for Theme.kt compat)
    val Indigo700 = Color(0xFF005BAB) // primary-active
    val Indigo800 = Color(0xFF213183) // deep indigo (secondary / hero band)

    // ─── Legacy Rose — danger (unchanged semantics, values preserved) ─────────
    val Rose50  = Color(0xFFFFF1F2)
    val Rose100 = Color(0xFFFFE4E6)
    val Rose200 = Color(0xFFFECDD3)
    val Rose500 = Color(0xFFF43F5E)
    val Rose600 = Color(0xFFE11D48)
    val Rose700 = Color(0xFFBE123C)
    val Rose800 = Color(0xFF9F1239)

    // ─── Legacy Emerald — success (unchanged semantics, values preserved) ─────
    val Emerald100 = Color(0xFFD1FAE5)
    val Emerald500 = Color(0xFF1AAE39) // retuned → accent-green
    val Emerald600 = Color(0xFF059669)
    val Emerald700 = Color(0xFF047857)

    // ─── Legacy Amber — warning (unchanged semantics, values preserved) ───────
    val Amber100 = Color(0xFFFEF3C7)
    val Amber500 = Color(0xFFF59E0B)
    val Amber600 = Color(0xFFD97706)
    val Amber700 = Color(0xFFB45309)
    val Amber800 = Color(0xFF92400E)

    // ─── Legacy Sky — info (retuned to Notion sticker-sky) ───────────────────
    val Sky100 = Color(0xFFE0F2FE)
    val Sky700 = Color(0xFF0369A1)

    // ─── Legacy Violet — accent (retuned to sticker palette) ─────────────────
    val Violet100 = Color(0xFFF3EAFD)
    val Violet400 = Color(0xFFD6B6F6) // accent-purple
    val Violet700 = Color(0xFF391C57) // accent-purple-deep

    // ─── Legacy Orange — chart/in-progress (retuned to sticker-orange) ───────
    val Orange500 = Color(0xFFDD5B00) // accent-orange

    // ─── Legacy Chart swatches (kept for chart consumers) ─────────────────────
    val ChartRed      = Color(0xFFFF7B72)
    val ChartGreen    = Color(0xFF3FB950)
    val ChartPurple   = Color(0xFFD6B6F6) // retuned → sticker-purple
    val ChartRedDeep  = Color(0xFFEF4444)

    val White = Color(0xFFFFFFFF)
    val Black = Color(0xFF000000)

    // =========================================================================
    // Notion Analysis design tokens — new canonical names
    // Prefer these in new screen code over the legacy Slate/Indigo aliases above
    // =========================================================================

    // ─── Surface ──────────────────────────────────────────────────────────────
    /** Page canvas — warm paper-soft off-white. The dominant background. */
    val Canvas     = Color(0xFFFFFFFF) // pure white (card / panel surface)
    /** Signature warm off-white page background. NOT clinical white. */
    val CanvasSoft = Color(0xFFF6F5F4)

    // ─── Text ink ramp ────────────────────────────────────────────────────────
    /** Primary headings and body text (~95% alpha in practice). */
    val Ink          = Color(0xFF000000)
    /** Secondary body copy, footer text. */
    val InkSecondary = Color(0xFF31302E)
    /** Supporting / muted copy. */
    val InkMuted     = Color(0xFF615D59)
    /** Captions, metadata, placeholder text. */
    val InkFaint     = Color(0xFFA39E98)

    // ─── Structural border ────────────────────────────────────────────────────
    /** 1 dp hairline card borders and dividers. Black-at-10%-on-white blend. */
    val Hairline = Color(0xFFE6E6E6)

    // ─── Brand blue — the ONLY structural accent ──────────────────────────────
    /** Primary CTA fill, inline links, active-tab / focus signal. */
    val NotionBlue       = Color(0xFF0075DE)
    /** Pressed / active state of the primary CTA. */
    val NotionBlueActive = Color(0xFF005BAB)
    /** Deep indigo hero "night" band. Use for a SINGLE hero moment only. */
    val DeepIndigo       = Color(0xFF213183)

    // ─── Decorative sticker palette — for illustrations/icons/dots ONLY ───────
    // Never use these as CTA fills or structural layout colors.
    val AccentSky        = Color(0xFF62AEF0)
    val AccentPurple     = Color(0xFFD6B6F6)
    val AccentPurpleDeep = Color(0xFF391C57)
    val AccentPink       = Color(0xFFFF64C8)
    val AccentOrange     = Color(0xFFDD5B00)
    val AccentOrangeDeep = Color(0xFF793400)
    val AccentTeal       = Color(0xFF2A9D99)
    val AccentGreen      = Color(0xFF1AAE39)
    val AccentBrown      = Color(0xFF523410)
}
