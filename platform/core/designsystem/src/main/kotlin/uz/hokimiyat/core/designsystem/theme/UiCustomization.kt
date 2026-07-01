package uz.hokimiyat.core.designsystem.theme

import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight

/**
 * User-tunable UI/theme knobs applied at runtime by [HokimiyatTheme]. Persisted
 * in datastore (see AppPreferences) and surfaced in Settings. Everything here is
 * bounded to on-brand, always-legible ranges — there is no free hex/size input,
 * so no combination can produce an unreadable screen.
 *
 * [Default] reproduces the stock Voicely look exactly, so an untouched install
 * (and every preview) renders identically to before this feature existed.
 */
@Immutable
data class UiCustomization(
    /** Global font-size multiplier, clamped to [MIN_FONT_SCALE]..[MAX_FONT_SCALE]. */
    val fontScale: Float = 1f,
    /** Per-role text weights (headers/titles/context/badges/times). */
    val weights: RoleWeights = RoleWeights(),
    /** Corner-radius multiplier, clamped to [MIN_RADIUS_SCALE]..[MAX_RADIUS_SCALE]. */
    val radiusScale: Float = 1f,
    /** Accent (primary) color preset. */
    val accent: AccentPreset = AccentPreset.Purple,
    /** Foreground/background surface tint preset (kept theme-legible). */
    val surface: SurfacePreset = SurfacePreset.Voicely,
    /** Component border-width multiplier applied to the base 1dp hairline. */
    val borderScale: Float = 1f,
    /** Component border color preset. */
    val border: BorderPreset = BorderPreset.Hairline,
) {
    fun sanitized(): UiCustomization = copy(
        fontScale = fontScale.coerceIn(MIN_FONT_SCALE, MAX_FONT_SCALE),
        radiusScale = radiusScale.coerceIn(MIN_RADIUS_SCALE, MAX_RADIUS_SCALE),
        borderScale = borderScale.coerceIn(MIN_BORDER_SCALE, MAX_BORDER_SCALE),
    )

    /** Accent solid/gradient/light tuned for the active [dark] mode. */
    fun accentSolidFor(dark: Boolean): Color = if (dark) accent.solidDark else accent.solid
    fun accentGradientEndFor(dark: Boolean): Color = if (dark) accent.gradientEndDark else accent.gradientEnd
    fun accentLightFor(dark: Boolean): Color = accent.light

    /** Light-mode accent tones (kept for non-mode-aware callers/previews). */
    val accentSolid: Color get() = accent.solid
    val accentGradientEnd: Color get() = accent.gradientEnd
    val accentLight: Color get() = accent.light

    companion object {
        val Default = UiCustomization()

        const val MIN_FONT_SCALE = 0.85f
        const val MAX_FONT_SCALE = 1.30f
        const val MIN_RADIUS_SCALE = 0f      // 0 = square, 1 = design, up to 1.6×
        const val MAX_RADIUS_SCALE = 1.6f
        const val MIN_BORDER_SCALE = 0f      // 0 = no border, up to 3× the 1dp hairline
        const val MAX_BORDER_SCALE = 3f
    }
}

/**
 * A discrete text-weight choice offered per role. Maps to a registered Jakarta
 * axis so each renders distinctly (W200 / 400 / 700 / 800).
 */
enum class WeightOption(val tag: String, val weight: FontWeight) {
    Thin("thin", FontWeight.W200),
    Normal("normal", FontWeight.Normal),
    Bold("bold", FontWeight.Bold),
    ExtraBold("extrabold", FontWeight.W800),
    ;

    companion object {
        fun fromTag(tag: String?, fallback: WeightOption): WeightOption =
            entries.firstOrNull { it.tag == tag } ?: fallback
    }
}

/**
 * Weight chosen for each text role. Defaults reproduce the stock Voicely
 * hierarchy (heavy headers/titles, regular body, bold badges/times).
 *  - [headers]  display + headline styles (screen titles, hero numerals)
 *  - [titles]   title styles (card/list/detail titles)
 *  - [context]  body styles (descriptions, secondary copy)
 *  - [badges]   labels/chips (status pills, eyebrows)
 *  - [times]    deadlines/timestamps (caption + mono time text)
 */
@Immutable
data class RoleWeights(
    val headers: WeightOption = WeightOption.ExtraBold,
    val titles: WeightOption = WeightOption.Bold,
    val context: WeightOption = WeightOption.Normal,
    val badges: WeightOption = WeightOption.Bold,
    val times: WeightOption = WeightOption.Bold,
)

/** Text-weight role used to resolve an inline weight at a call site. */
enum class WeightRole { Headers, Titles, Context, Badges, Times }

/**
 * Component border color preset. Resolved against the active theme so each keeps
 * legible contrast on both surfaces. `None` yields a transparent border (width
 * is then irrelevant).
 */
enum class BorderPreset(val tag: String) {
    None("none"),
    Hairline("hairline"),  // the theme outlineVariant — default
    Accent("accent"),      // the active accent color
    Strong("strong"),      // high-contrast onSurface tint
    ;

    companion object {
        fun fromTag(tag: String?): BorderPreset =
            entries.firstOrNull { it.tag == tag } ?: Hairline
    }
}

/**
 * Accent (primary) color presets. Each carries a solid tone plus a lighter
 * gradient endpoint so the gradient FAB/CTA/avatars stay coherent per accent.
 * All are mid-saturation hues that read on both the dark and light Voicely
 * surfaces, so switching accent never breaks contrast.
 */
enum class AccentPreset(
    val tag: String,
    // Light-mode tones
    val solid: Color,
    val gradientEnd: Color,
    val light: Color,
    // Dark-mode tones — slightly brighter/lifted so the accent reads on deep bg
    val solidDark: Color,
    val gradientEndDark: Color,
) {
    Purple("purple",
        Color(0xFF7C5CFC), Color(0xFF9D6DFF), Color(0xFFB58BFF),
        Color(0xFF8B6DFF), Color(0xFFB58BFF)),
    Blue("blue",
        Color(0xFF3B6EF6), Color(0xFF5B8CFF), Color(0xFF8FB0FF),
        Color(0xFF5B8CFF), Color(0xFF8FB0FF)),
    Teal("teal",
        Color(0xFF12B5A8), Color(0xFF23D3C4), Color(0xFF7FE3DA),
        Color(0xFF23D3C4), Color(0xFF5FE0D4)),
    Green("green",
        Color(0xFF2FA85F), Color(0xFF43C878), Color(0xFF86E0A8),
        Color(0xFF43C878), Color(0xFF6BDD97)),
    Rose("rose",
        Color(0xFFF6497C), Color(0xFFFF6E97), Color(0xFFFF9DB8),
        Color(0xFFFF6E97), Color(0xFFFF9DB8)),
    Amber("amber",
        Color(0xFFE08A16), Color(0xFFF5A83A), Color(0xFFFFC97A),
        Color(0xFFF5A83A), Color(0xFFFFC97A)),
    ;

    companion object {
        fun fromTag(tag: String?): AccentPreset =
            entries.firstOrNull { it.tag == tag } ?: Purple
    }
}

/**
 * Foreground/background surface preset. Each defines the dark- and light-mode
 * background + card + high-emphasis text so the pair is always chosen together
 * (a legible fg/bg match), never mixed into an unreadable combo. The active
 * light/dark mode still selects which half applies.
 */
enum class SurfacePreset(
    val tag: String,
    // Dark half
    val darkBg: Color,
    val darkCard: Color,
    val darkText: Color,
    // Light half
    val lightBg: Color,
    val lightCard: Color,
    val lightText: Color,
) {
    /** Stock Voicely — deep indigo night / soft lilac day. */
    Voicely(
        "voicely",
        darkBg = Color(0xFF0D0B1F), darkCard = Color(0xFF1A1730), darkText = Color(0xFFF3F0FF),
        lightBg = Color(0xFFF4F3FB), lightCard = Color(0xFFFFFFFF), lightText = Color(0xFF1B1830),
    ),
    /** Neutral slate — desaturated greys for a calmer surface. */
    Slate(
        "slate",
        darkBg = Color(0xFF0E1116), darkCard = Color(0xFF181D25), darkText = Color(0xFFEDF1F7),
        lightBg = Color(0xFFF3F5F8), lightCard = Color(0xFFFFFFFF), lightText = Color(0xFF161C24),
    ),
    /** Warm sand — warm off-white day / warm-brown night. */
    Warm(
        "warm",
        darkBg = Color(0xFF15110D), darkCard = Color(0xFF221B14), darkText = Color(0xFFF6EFE6),
        lightBg = Color(0xFFF7F3EC), lightCard = Color(0xFFFFFDF9), lightText = Color(0xFF201A12),
    ),
    /** True black — OLED-friendly pure black night (day falls back to Voicely). */
    Midnight(
        "midnight",
        darkBg = Color(0xFF000000), darkCard = Color(0xFF121016), darkText = Color(0xFFF3F0FF),
        lightBg = Color(0xFFF4F3FB), lightCard = Color(0xFFFFFFFF), lightText = Color(0xFF1B1830),
    ),
    ;

    companion object {
        fun fromTag(tag: String?): SurfacePreset =
            entries.firstOrNull { it.tag == tag } ?: Voicely
    }
}

/**
 * The active [UiCustomization] for the current composition subtree. Provided by
 * [HokimiyatTheme]; defaults to [UiCustomization.Default] outside it (e.g. bare
 * previews). Read it via [uz.hokimiyat.core.designsystem.theme.LocalUiCustomization.current]
 * for accent-aware brushes.
 */
val LocalUiCustomization = staticCompositionLocalOf { UiCustomization.Default }
