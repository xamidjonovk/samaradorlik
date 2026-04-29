package uz.hokimiyat.core.designsystem.theme

import androidx.compose.ui.graphics.Color

/**
 * Tailwind palette tokens used by ./mobile. Names mirror Tailwind so designers
 * and frontend talk the same vocabulary. Material3 ColorScheme is composed
 * from these in [HokimiyatTheme].
 *
 * Public so feature modules reuse the single source of truth instead of
 * inlining hex literals — duplicate literals drift across screens and break
 * theme parity. Prefer MaterialTheme.colorScheme + [HokimiyatColors.semantic]
 * over raw Palette refs in screen code; reach for Palette only when a fixed
 * brand swatch (e.g. dark FloatingTabBar surface) is required regardless of
 * light/dark mode.
 */
object Palette {
    // Slate
    val Slate50 = Color(0xFFF8FAFC)
    val Slate100 = Color(0xFFF1F5F9)
    val Slate200 = Color(0xFFE2E8F0)
    val Slate300 = Color(0xFFCBD5E1)
    val Slate400 = Color(0xFF94A3B8)
    val Slate500 = Color(0xFF64748B)
    val Slate600 = Color(0xFF475569)
    val Slate700 = Color(0xFF334155)
    val Slate800 = Color(0xFF1E293B)
    val Slate900 = Color(0xFF0F172A)
    val Slate950 = Color(0xFF020617)

    // Indigo (primary)
    val Indigo50 = Color(0xFFEEF2FF)
    val Indigo100 = Color(0xFFE0E7FF)
    val Indigo200 = Color(0xFFC7D2FE)
    val Indigo400 = Color(0xFF818CF8)
    val Indigo500 = Color(0xFF6366F1)
    val Indigo600 = Color(0xFF4F46E5)
    val Indigo700 = Color(0xFF4338CA)
    val Indigo800 = Color(0xFF3730A3)

    // Rose (danger)
    val Rose50 = Color(0xFFFFF1F2)
    val Rose100 = Color(0xFFFFE4E6)
    val Rose200 = Color(0xFFFECDD3)
    val Rose500 = Color(0xFFF43F5E)
    val Rose600 = Color(0xFFE11D48)
    val Rose700 = Color(0xFFBE123C)
    val Rose800 = Color(0xFF9F1239)

    // Emerald (success)
    val Emerald100 = Color(0xFFD1FAE5)
    val Emerald500 = Color(0xFF10B981)
    val Emerald600 = Color(0xFF059669)
    val Emerald700 = Color(0xFF047857)

    // Amber (warning)
    val Amber100 = Color(0xFFFEF3C7)
    val Amber500 = Color(0xFFF59E0B)
    val Amber600 = Color(0xFFD97706)
    val Amber700 = Color(0xFFB45309)
    val Amber800 = Color(0xFF92400E)

    // Sky (info)
    val Sky100 = Color(0xFFE0F2FE)
    val Sky700 = Color(0xFF0369A1)

    // Violet (accent)
    val Violet100 = Color(0xFFEDE9FE)
    val Violet400 = Color(0xFFBC8CFF)
    val Violet700 = Color(0xFF6D28D9)

    // Orange (in-progress accent for charts)
    val Orange500 = Color(0xFFF0883E)

    // Chart-specific hues (GitHub-style swatches used for distinct chart slices
    // where Tailwind tokens collide on hue). Keep separate from the Tailwind
    // tokens so picking the wrong one in screen UI is obvious.
    val ChartRed = Color(0xFFFF7B72)
    val ChartGreen = Color(0xFF3FB950)
    val ChartPurple = Color(0xFFBC8CFF)
    val ChartRedDeep = Color(0xFFEF4444)

    val White = Color(0xFFFFFFFF)
    val Black = Color(0xFF000000)
}
