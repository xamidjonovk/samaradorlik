package uz.hokimiyat.core.designsystem.theme

import androidx.compose.material3.Typography
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import uz.hokimiyat.core.designsystem.R // generated from res/font/inter_variable.ttf

/**
 * Notion Analysis type scale — Inter variable font.
 *
 * Font source: Inter[opsz,wght].ttf (variable font, Google Fonts)
 *   https://github.com/google/fonts/raw/main/ofl/inter/Inter%5Bopsz,wght%5D.ttf
 * File placed at: core/designsystem/src/main/res/font/inter_variable.ttf
 *
 * The scale maps Notion's 11-step hierarchy onto Material3 Typography slots:
 *
 *   Notion token     → M3 slot           size  wt   lh    tracking
 *   display-1        → displayLarge       64sp  700  64sp  −2.125sp
 *   display-2        → displayMedium      54sp  700  56sp  −1.875sp
 *   heading-1        → headlineLarge      40sp  700  44sp  −1.00sp
 *   heading-2        → headlineMedium     26sp  700  32sp  −0.625sp
 *   heading-3        → headlineSmall      22sp  700  28sp  −0.25sp
 *   title            → titleLarge         20sp  600  28sp  −0.125sp
 *   body-md          → bodyLarge          16sp  400  24sp   0sp
 *   body-sm          → bodyMedium         15sp  400  20sp   0sp
 *   caption          → bodySmall          14sp  400  20sp   0sp
 *   button           → labelLarge         16sp  500  24sp   0sp
 *   eyebrow          → labelSmall         12sp  600  16sp  +0.125sp
 *
 * Negative letter-spacing values are applied explicitly — Inter at default
 * tracking reads looser than NotionInter; the negative offsets are essential
 * to match the spec's "tight, heavy, quiet-confident" display voice.
 *
 * The variable font is registered once per weight using the stable Font(resId, weight)
 * overload — Compose resolves the correct axis slice at render time.
 */

/** Inter variable font, loaded from res/font/inter_variable.ttf. */
private val InterVariable = FontFamily(
    Font(resId = R.font.inter_variable, weight = FontWeight.W100),
    Font(resId = R.font.inter_variable, weight = FontWeight.W200),
    Font(resId = R.font.inter_variable, weight = FontWeight.W300),
    Font(resId = R.font.inter_variable, weight = FontWeight.Normal),   // 400
    Font(resId = R.font.inter_variable, weight = FontWeight.W500),
    Font(resId = R.font.inter_variable, weight = FontWeight.SemiBold), // 600
    Font(resId = R.font.inter_variable, weight = FontWeight.Bold),     // 700
    Font(resId = R.font.inter_variable, weight = FontWeight.W800),
    Font(resId = R.font.inter_variable, weight = FontWeight.W900),
)

internal val HokimiyatTypography = Typography(
    // ── display-1: 64sp / 700 / lh=1.0 / tracking=−2.125sp ──────────────────
    displayLarge = TextStyle(
        fontFamily    = InterVariable,
        fontWeight    = FontWeight.Bold,
        fontSize      = 64.sp,
        lineHeight    = 64.sp,
        letterSpacing = (-2.125).sp,
    ),
    // ── display-2: 54sp / 700 / lh=1.04 / tracking=−1.875sp ─────────────────
    displayMedium = TextStyle(
        fontFamily    = InterVariable,
        fontWeight    = FontWeight.Bold,
        fontSize      = 54.sp,
        lineHeight    = 56.16.sp,
        letterSpacing = (-1.875).sp,
    ),
    // ── display-3 utility slot — heading-1 size, kept for compat ─────────────
    displaySmall = TextStyle(
        fontFamily    = InterVariable,
        fontWeight    = FontWeight.Bold,
        fontSize      = 40.sp,
        lineHeight    = 44.sp,
        letterSpacing = (-1.0).sp,
    ),
    // ── heading-1: 40sp / 700 / lh=1.1 / tracking=−1sp ──────────────────────
    headlineLarge = TextStyle(
        fontFamily    = InterVariable,
        fontWeight    = FontWeight.Bold,
        fontSize      = 40.sp,
        lineHeight    = 44.sp,
        letterSpacing = (-1.0).sp,
    ),
    // ── heading-2: 26sp / 700 / lh=1.23 / tracking=−0.625sp ─────────────────
    headlineMedium = TextStyle(
        fontFamily    = InterVariable,
        fontWeight    = FontWeight.Bold,
        fontSize      = 26.sp,
        lineHeight    = 31.98.sp,
        letterSpacing = (-0.625).sp,
    ),
    // ── heading-3: 22sp / 700 / lh=1.27 / tracking=−0.25sp ──────────────────
    headlineSmall = TextStyle(
        fontFamily    = InterVariable,
        fontWeight    = FontWeight.Bold,
        fontSize      = 22.sp,
        lineHeight    = 27.94.sp,
        letterSpacing = (-0.25).sp,
    ),
    // ── title: 20sp / 600 / lh=1.4 / tracking=−0.125sp ──────────────────────
    titleLarge = TextStyle(
        fontFamily    = InterVariable,
        fontWeight    = FontWeight.SemiBold,
        fontSize      = 20.sp,
        lineHeight    = 28.sp,
        letterSpacing = (-0.125).sp,
    ),
    // ── utility title medium (dense dashboard labels) ─────────────────────────
    titleMedium = TextStyle(
        fontFamily    = InterVariable,
        fontWeight    = FontWeight.Medium,
        fontSize      = 16.sp,
        lineHeight    = 22.sp,
        letterSpacing = 0.sp,
    ),
    // ── utility title small ───────────────────────────────────────────────────
    titleSmall = TextStyle(
        fontFamily    = InterVariable,
        fontWeight    = FontWeight.Medium,
        fontSize      = 14.sp,
        lineHeight    = 20.sp,
        letterSpacing = 0.sp,
    ),
    // ── body-md: 16sp / 400 / lh=1.5 / tracking=0 ───────────────────────────
    bodyLarge = TextStyle(
        fontFamily    = InterVariable,
        fontWeight    = FontWeight.Normal,
        fontSize      = 16.sp,
        lineHeight    = 24.sp,
        letterSpacing = 0.sp,
    ),
    // ── body-sm: 15sp / 400 / lh=1.33 / tracking=0 ──────────────────────────
    bodyMedium = TextStyle(
        fontFamily    = InterVariable,
        fontWeight    = FontWeight.Normal,
        fontSize      = 15.sp,
        lineHeight    = 19.95.sp,
        letterSpacing = 0.sp,
    ),
    // ── caption: 14sp / 400 / lh=1.43 / tracking=0 ──────────────────────────
    bodySmall = TextStyle(
        fontFamily    = InterVariable,
        fontWeight    = FontWeight.Normal,
        fontSize      = 14.sp,
        lineHeight    = 20.02.sp,
        letterSpacing = 0.sp,
    ),
    // ── button: 16sp / 500 / lh=1.5 / tracking=0 ────────────────────────────
    labelLarge = TextStyle(
        fontFamily    = InterVariable,
        fontWeight    = FontWeight.Medium,
        fontSize      = 16.sp,
        lineHeight    = 24.sp,
        letterSpacing = 0.sp,
    ),
    // ── utility label ─────────────────────────────────────────────────────────
    labelMedium = TextStyle(
        fontFamily    = InterVariable,
        fontWeight    = FontWeight.Medium,
        fontSize      = 12.sp,
        lineHeight    = 16.sp,
        letterSpacing = 0.sp,
    ),
    // ── eyebrow: 12sp / 600 / lh=1.33 / tracking=+0.125sp ───────────────────
    labelSmall = TextStyle(
        fontFamily    = InterVariable,
        fontWeight    = FontWeight.SemiBold,
        fontSize      = 12.sp,
        lineHeight    = 15.96.sp,
        letterSpacing = 0.125.sp,
    ),
)
