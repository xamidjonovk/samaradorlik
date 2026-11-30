package uz.hokimiyat.core.designsystem.theme

import androidx.compose.ui.graphics.Color

/**
 * Voicely palette tokens for the Hokimiyat design system.
 *
 * Source of truth: the Voicely mobile design (Claude Design MCP project
 * `dfdd1ecd`, `Mobile.dc.html`). A purple, dark-first system — binafsha accent
 * `#7C5CFC`, deep `#0D0B1F` night surfaces, gradient avatars and a raised
 * gradient mic/add FAB.
 *
 * PUBLIC API STABILITY: the original Tailwind-named members (Slate*, Indigo*,
 * Rose*, Emerald*, Amber*, Sky*, Violet*, Orange*, Chart*) are preserved with
 * values RETUNED toward the Voicely palette where semantically appropriate.
 * They are still referenced by 12+ consumer files; renaming them would break
 * the build. Screens that predate the Voicely restyle inherit the new hues for
 * free through these aliases. New Voicely-named tokens are added below.
 *
 * Prefer MaterialTheme.colorScheme + [HokimiyatColors.semantic] over raw
 * Palette refs in screen code; reach for Palette only when a fixed brand
 * swatch is required regardless of light/dark mode.
 */
object Palette {

    // ─── Legacy Slate — retuned to the Voicely dark-ink / surface ramp ────────
    // Slate50 → lightest UI ink on dark ; Slate950 → deepest app background.
    val Slate50  = Color(0xFFF3F0FF) // dark text-hi (also light UI surfaces)
    val Slate100 = Color(0xFFE7E3F7)
    val Slate200 = Color(0xFFB8B2D8) // dark text-mid
    val Slate300 = Color(0xFF9A93C4) // dark text-muted
    val Slate400 = Color(0xFF7A72A0) // dark text-faint / placeholder
    val Slate500 = Color(0xFF6A6390) // inactive icon
    val Slate600 = Color(0xFF4A4470) // dashed border / disabled
    val Slate700 = Color(0xFF2A2542) // dark hairline border
    val Slate800 = Color(0xFF161327) // dark card-alt surface
    val Slate900 = Color(0xFF1A1730) // dark card surface
    val Slate950 = Color(0xFF0D0B1F) // dark app background

    // ─── Legacy Indigo — retuned to the Voicely purple accent ramp ────────────
    // Indigo600 is used as the primary brand color in Theme.kt.
    val Indigo50  = Color(0xFFEEEDFF) // light in-progress container
    val Indigo100 = Color(0xFFF3ECFF) // light review container
    val Indigo200 = Color(0xFFE4D6FA) // light purple border
    val Indigo400 = Color(0xFFB58BFF) // accent-light (dark-legible)
    val Indigo500 = Color(0xFF7C5CFC) // Voicely accent (primary)
    val Indigo600 = Color(0xFF7C5CFC) // Voicely accent — primary (Theme.kt compat)
    val Indigo700 = Color(0xFF6A4BE8) // accent pressed
    val Indigo800 = Color(0xFF5A3FD6) // accent deep

    // ─── Legacy Rose — danger / BLOK / overdue (Voicely rose) ─────────────────
    val Rose50  = Color(0xFFFFF1F2)
    val Rose100 = Color(0xFFFFE4E6) // light danger container
    val Rose200 = Color(0xFFFECDD3)
    val Rose500 = Color(0xFFFB7185) // dark danger foreground (bright rose)
    val Rose600 = Color(0xFFFB4E6D) // voice stop button
    val Rose700 = Color(0xFFBE123C) // light danger foreground
    val Rose800 = Color(0xFF9F1239)

    // ─── Legacy Emerald — success / done (Voicely green) ──────────────────────
    val Emerald100 = Color(0xFFD1FAE5) // light done container
    val Emerald500 = Color(0xFF4ADE80) // dark done foreground
    val Emerald600 = Color(0xFF059669) // light done foreground
    val Emerald700 = Color(0xFF047857)

    // ─── Legacy Amber — warning / delayed (Voicely amber) ─────────────────────
    val Amber100 = Color(0xFFFEF3C7) // light delayed container
    val Amber500 = Color(0xFFFBBF24) // dark delayed foreground
    val Amber600 = Color(0xFFD97706) // light delayed foreground
    val Amber700 = Color(0xFFB45309)
    val Amber800 = Color(0xFF92400E)

    // ─── Legacy Sky — info (retuned to Voicely in-progress blue) ──────────────
    val Sky100 = Color(0xFFEEEDFF)
    val Sky700 = Color(0xFF1814F3)

    // ─── Legacy Violet — decorative purple (avatar / illustration) ────────────
    val Violet100 = Color(0xFFF3ECFF)
    val Violet400 = Color(0xFFD6B6F6) // avatar violet
    val Violet700 = Color(0xFF391C57)

    // ─── Legacy Orange — avatar-orange endpoint ───────────────────────────────
    val Orange500 = Color(0xFFDD5B00)

    // ─── Legacy Chart swatches (kept for chart consumers) ─────────────────────
    val ChartRed      = Color(0xFFFB7185)
    val ChartGreen    = Color(0xFF4ADE80)
    val ChartPurple   = Color(0xFFB58BFF) // → Voicely accent-light
    val ChartRedDeep  = Color(0xFFFB4E6D)

    val White = Color(0xFFFFFFFF)
    val Black = Color(0xFF000000)

    // =========================================================================
    // Voicely design tokens — new canonical names.
    // Prefer these in new/restyled screen code over the legacy aliases above.
    // =========================================================================

    // ─── Accent · binafsha ────────────────────────────────────────────────────
    /** Primary accent — FAB, active chip, CTA, focus ring. */
    val Accent        = Color(0xFF7C5CFC)
    /** Gradient end for the purple accent (135°: [Accent] → [AccentGradEnd]). */
    val AccentGradEnd = Color(0xFF9D6DFF)
    /** Dark-legible accent — active tab icon, secondary emphasis text. */
    val AccentLight   = Color(0xFFB58BFF)
    /** Soft accent — subtle fills. */
    val AccentSoft    = Color(0xFFC4B0FF)
    /** Pressed accent gradient endpoints. */
    val AccentPressed    = Color(0xFF6A4BE8)
    val AccentPressedEnd = Color(0xFF8A5CF0)

    // ─── Dark surfaces ────────────────────────────────────────────────────────
    /** App background (night). */
    val DarkBg      = Color(0xFF0D0B1F)
    /** Card / panel surface on dark. */
    val DarkCard    = Color(0xFF1A1730)
    /** Alternate (read/dimmed) card surface on dark. */
    val DarkCardAlt = Color(0xFF161327)
    /** 1 dp hairline border / divider on dark. */
    val DarkBorder  = Color(0xFF2A2542)

    // ─── Dark text ink ramp ───────────────────────────────────────────────────
    val DarkTextHi    = Color(0xFFF3F0FF) // headings, primary
    val DarkTextMid   = Color(0xFFB8B2D8) // secondary body
    val DarkTextMuted = Color(0xFF9A93C4) // captions, metadata
    val DarkTextFaint = Color(0xFF7A72A0) // placeholder, labels
    val DarkIconIdle  = Color(0xFF6A6390) // inactive nav icon

    // ─── Light surfaces ───────────────────────────────────────────────────────
    /** App background (day). */
    val LightBg     = Color(0xFFF4F3FB)
    /** Card / panel surface on light. */
    val LightCard   = Color(0xFFFFFFFF)
    /** 1 dp hairline border / divider on light. */
    val LightBorder = Color(0xFFE9E5F5)

    // ─── Light text ink ramp ──────────────────────────────────────────────────
    val LightTextHi    = Color(0xFF1B1830) // headings, primary
    val LightTextMid   = Color(0xFF5A557A) // body
    val LightTextMuted = Color(0xFF8A83AE) // captions, metadata
    val LightTextFaint = Color(0xFFA79FC4) // placeholder, labels

    // ─── Status foregrounds · dark ────────────────────────────────────────────
    val StatInProgress = Color(0xFF7C90FF)
    val StatReview     = Color(0xFFC4B0FF)
    val StatDone       = Color(0xFF4ADE80)
    val StatDelayed    = Color(0xFFFBBF24)
    val StatBlok       = Color(0xFFFB7185)

    // ─── Status foregrounds · light ───────────────────────────────────────────
    val StatInProgressLight = Color(0xFF1814F3)
    val StatReviewLight     = Color(0xFF8B5CF6)
    val StatDoneLight       = Color(0xFF059669)
    val StatDelayedLight    = Color(0xFFD97706)
    val StatBlokLight       = Color(0xFFBE123C)

    // ─── Status containers · light (solid) ────────────────────────────────────
    val StatInProgressContLight = Color(0xFFEEEDFF)
    val StatReviewContLight     = Color(0xFFF3ECFF)
    val StatDoneContLight       = Color(0xFFD1FAE5)
    val StatDelayedContLight    = Color(0xFFFEF3C7)
    val StatBlokContLight       = Color(0xFFFFE4E6)

    // ─── Status containers · dark (translucent tints over dark card) ──────────
    val StatInProgressContDark = Color(0x331447E6) // rgba(20,71,230,.2)
    val StatReviewContDark     = Color(0x2EA78BFA) // rgba(167,139,250,.18)
    val StatDoneContDark       = Color(0x244ADE80) // rgba(74,222,128,.14)
    val StatDelayedContDark    = Color(0x29FBBF24) // rgba(251,191,36,.16)
    val StatBlokContDark       = Color(0x29FB7185) // rgba(251,113,133,.16)

    // ─── ESCALATED flag · pink (design system §06 "Status & priority map") ─────
    // Distinct from BLOCKED (red) — escalation is its own hue. Foreground stays
    // the bright pink #FF64C8 in both themes; the container flips light↔dark.
    val StatEscalated        = Color(0xFFFF64C8) // fg (light + dark)
    val StatEscalatedContLight = Color(0xFFFFE6F5) // light container
    val StatEscalatedContDark  = Color(0x29FF64C8) // rgba(255,100,200,.16) over dark card

    // ─── Avatar gradient endpoints (deterministic per initials) ───────────────
    val AvTealA   = Color(0xFF16DBCC); val AvTealB   = Color(0xFF396AFF)
    val AvPinkA   = Color(0xFFFF64C8); val AvPinkB   = Color(0xFFDD5B00)
    val AvVioletA = Color(0xFF8B5CF6); val AvVioletB = Color(0xFF62AEF0)
    val AvAmberA  = Color(0xFFFFBB38); val AvAmberB  = Color(0xFFDD5B00)
    val AvPurpleA = Color(0xFFD6B6F6); val AvPurpleB = Color(0xFF8B5CF6)

    // ─── Legacy Notion-named tokens — kept as aliases, retuned to Voicely ─────
    // (still referenced by a handful of consumers)
    val Canvas     = Color(0xFFFFFFFF) // light card
    val CanvasSoft = Color(0xFFF4F3FB) // light app background
    val Ink          = Color(0xFF1B1830) // light text-hi
    val InkSecondary = Color(0xFF5A557A) // light text-mid
    val InkMuted     = Color(0xFF8A83AE) // light text-muted
    val InkFaint     = Color(0xFFA79FC4) // light text-faint
    val Hairline = Color(0xFFE9E5F5) // light hairline
    val NotionBlue       = Color(0xFF7C5CFC) // → Voicely accent
    val NotionBlueActive = Color(0xFF6A4BE8) // → accent pressed
    val DeepIndigo       = Color(0xFF5A3FD6) // → accent deep

    // ─── Decorative accents (icons/dots/illustration) — retained ──────────────
    val AccentSky        = Color(0xFF7C90FF)
    val AccentPurple     = Color(0xFFB58BFF)
    val AccentPurpleDeep = Color(0xFF391C57)
    val AccentPink       = Color(0xFFFF64C8)
    val AccentOrange     = Color(0xFFDD5B00)
    val AccentOrangeDeep = Color(0xFF793400)
    val AccentTeal       = Color(0xFF2A9D99)
    val AccentGreen      = Color(0xFF4ADE80)
    val AccentBrown      = Color(0xFF523410)
}
