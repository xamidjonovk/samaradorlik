package uz.hokimiyat.core.designsystem.theme

import androidx.compose.ui.graphics.Color

/**
 * Tailwind palette tokens used by ./mobile. Names mirror Tailwind so designers
 * and frontend talk the same vocabulary. Material3 ColorScheme is composed
 * from these in [HokimiyatTheme].
 */
internal object Palette {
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
    val Indigo400 = Color(0xFF818CF8)
    val Indigo500 = Color(0xFF6366F1)
    val Indigo600 = Color(0xFF4F46E5)
    val Indigo700 = Color(0xFF4338CA)
    val Indigo800 = Color(0xFF3730A3)

    // Rose (danger)
    val Rose500 = Color(0xFFF43F5E)
    val Rose600 = Color(0xFFE11D48)
    val Rose700 = Color(0xFFBE123C) // matches mobile/src/components/ScreenStatus.tsx
    val Rose100 = Color(0xFFFFE4E6)

    // Emerald (success)
    val Emerald500 = Color(0xFF10B981)
    val Emerald600 = Color(0xFF059669)
    val Emerald100 = Color(0xFFD1FAE5)

    // Amber (warning)
    val Amber500 = Color(0xFFF59E0B)
    val Amber600 = Color(0xFFD97706)
    val Amber100 = Color(0xFFFEF3C7)

    val White = Color(0xFFFFFFFF)
    val Black = Color(0xFF000000)
}
