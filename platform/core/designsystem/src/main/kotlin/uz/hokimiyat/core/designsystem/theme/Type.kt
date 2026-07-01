package uz.hokimiyat.core.designsystem.theme

import androidx.compose.material3.Typography
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import uz.hokimiyat.core.designsystem.R // generated from res/font/plus_jakarta_sans_variable.ttf

/**
 * Voicely type scale — Plus Jakarta Sans (variable).
 *
 * Font source: PlusJakartaSans[wght].ttf (variable, Google Fonts)
 *   https://github.com/google/fonts/raw/main/ofl/plusjakartasans/PlusJakartaSans%5Bwght%5D.ttf
 * File placed at: core/designsystem/src/main/res/font/plus_jakarta_sans_variable.ttf
 *
 * Scale mapped from the Voicely design (Mobile.dc.html) onto M3 Typography slots.
 * Jakarta is used for all UI text; JetBrains Mono (call-site) covers timers/times.
 *
 *   Voicely token   → M3 slot           size   wt   lh     tracking
 *   screen-title     → headlineSmall     24sp   800  25sp   −0.6sp   ("Vazifalar")
 *   detail-title     → titleLarge        22sp   800  27.5sp −0.6sp
 *   section-lg       → headlineMedium    26sp   800  27sp   −1.0sp   (report stat 26/800)
 *   card-title       → titleMedium       15.5sp 700  20sp   0sp
 *   list-title       → titleSmall        14sp   700  20sp   0sp
 *   body-md          → bodyLarge         14sp   400  21sp   0sp
 *   body-sm          → bodyMedium        13.5sp 400  21.6sp 0sp      (descriptions)
 *   caption          → bodySmall         12sp   400  18sp   0sp
 *   button           → labelLarge        15sp   700  22sp   0sp
 *   label            → labelMedium       13sp   600  18sp   0sp
 *   chip / eyebrow   → labelSmall        11sp   700  15sp   +0.3sp
 *
 * Jakarta's default metrics read slightly wide at display sizes; the negative
 * tracking on titles matches the design's tight, heavy headings.
 */

/**
 * A [Font] for one weight of the Plus Jakarta Sans *variable* file. The `weight`
 * param only tells Compose which registered font to *match* for a requested
 * weight — it does NOT drive the file's `wght` axis. Without the explicit
 * [FontVariation.Settings] below, every entry would render the file's default
 * instance (400), so Thin/Bold/ExtraBold would look identical. The variation
 * settings actually pin the axis, so each weight renders distinctly.
 */
@OptIn(androidx.compose.ui.text.ExperimentalTextApi::class)
private fun jakartaFont(weight: FontWeight): Font = Font(
    resId = R.font.plus_jakarta_sans_variable,
    weight = weight,
    variationSettings = FontVariation.Settings(FontVariation.weight(weight.weight)),
)

/** Plus Jakarta Sans variable font, from res/font/plus_jakarta_sans_variable.ttf. */
private val Jakarta = FontFamily(
    jakartaFont(FontWeight.W200),     // 200 — Thin
    jakartaFont(FontWeight.Light),    // 300
    jakartaFont(FontWeight.Normal),   // 400
    jakartaFont(FontWeight.Medium),   // 500
    jakartaFont(FontWeight.SemiBold), // 600
    jakartaFont(FontWeight.Bold),     // 700
    jakartaFont(FontWeight.W800),     // 800 — Extra Bold
)

/** Public font-family handle for call sites that set weights explicitly. */
val JakartaFamily: FontFamily = Jakarta

internal val HokimiyatTypography = Typography(
    // ── display slots — reserved for large hero numerals (rarely used) ────────
    displayLarge = TextStyle(
        fontFamily = Jakarta, fontWeight = FontWeight.W800,
        fontSize = 46.sp, lineHeight = 48.sp, letterSpacing = (-1.8).sp,
    ),
    displayMedium = TextStyle(
        fontFamily = Jakarta, fontWeight = FontWeight.W800,
        fontSize = 34.sp, lineHeight = 38.sp, letterSpacing = (-1.2).sp,
    ),
    displaySmall = TextStyle(
        fontFamily = Jakarta, fontWeight = FontWeight.W800,
        fontSize = 28.sp, lineHeight = 32.sp, letterSpacing = (-1.0).sp,
    ),
    // ── section-lg: 26sp / 800 — report stat numerals, big section heads ──────
    headlineMedium = TextStyle(
        fontFamily = Jakarta, fontWeight = FontWeight.W800,
        fontSize = 26.sp, lineHeight = 27.sp, letterSpacing = (-1.0).sp,
    ),
    // ── screen-title: 24sp / 800 ("Vazifalar", "Bildirishnomalar") ────────────
    headlineSmall = TextStyle(
        fontFamily = Jakarta, fontWeight = FontWeight.W800,
        fontSize = 24.sp, lineHeight = 25.sp, letterSpacing = (-0.6).sp,
    ),
    // ── detail-title: 22sp / 800 (task detail headline) ───────────────────────
    titleLarge = TextStyle(
        fontFamily = Jakarta, fontWeight = FontWeight.W800,
        fontSize = 22.sp, lineHeight = 27.5.sp, letterSpacing = (-0.6).sp,
    ),
    // ── card-title: 15.5sp / 700 (task-card title) ────────────────────────────
    titleMedium = TextStyle(
        fontFamily = Jakarta, fontWeight = FontWeight.Bold,
        fontSize = 15.5.sp, lineHeight = 20.sp, letterSpacing = 0.sp,
    ),
    // ── list-title: 14sp / 700 (list rows, nav labels) ────────────────────────
    titleSmall = TextStyle(
        fontFamily = Jakarta, fontWeight = FontWeight.Bold,
        fontSize = 14.sp, lineHeight = 20.sp, letterSpacing = 0.sp,
    ),
    // ── body-md: 14sp / 400 ───────────────────────────────────────────────────
    bodyLarge = TextStyle(
        fontFamily = Jakarta, fontWeight = FontWeight.Normal,
        fontSize = 14.sp, lineHeight = 21.sp, letterSpacing = 0.sp,
    ),
    // ── body-sm: 13.5sp / 400 (descriptions, secondary copy) ──────────────────
    bodyMedium = TextStyle(
        fontFamily = Jakarta, fontWeight = FontWeight.Normal,
        fontSize = 13.5.sp, lineHeight = 21.6.sp, letterSpacing = 0.sp,
    ),
    // ── caption: 12sp / 400 (metadata, timestamps) ────────────────────────────
    bodySmall = TextStyle(
        fontFamily = Jakarta, fontWeight = FontWeight.Normal,
        fontSize = 12.sp, lineHeight = 18.sp, letterSpacing = 0.sp,
    ),
    // ── button: 15sp / 700 (CTA labels) ───────────────────────────────────────
    labelLarge = TextStyle(
        fontFamily = Jakarta, fontWeight = FontWeight.Bold,
        fontSize = 15.sp, lineHeight = 22.sp, letterSpacing = 0.sp,
    ),
    // ── label: 13sp / 600 ─────────────────────────────────────────────────────
    labelMedium = TextStyle(
        fontFamily = Jakarta, fontWeight = FontWeight.SemiBold,
        fontSize = 13.sp, lineHeight = 18.sp, letterSpacing = 0.sp,
    ),
    // ── chip / eyebrow: 11sp / 700 / +0.3 tracking ────────────────────────────
    labelSmall = TextStyle(
        fontFamily = Jakarta, fontWeight = FontWeight.Bold,
        fontSize = 11.sp, lineHeight = 15.sp, letterSpacing = 0.3.sp,
    ),
)
