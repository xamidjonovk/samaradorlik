package uz.hokimiyat.core.designsystem.theme

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.isUnspecified

/**
 * Runtime transforms that fold a [UiCustomization] into the Material3 theme
 * building blocks. Kept out of Theme.kt so the base scheme definitions stay
 * readable. Every transform is a no-op when the customization equals
 * [UiCustomization.Default], so the stock look is byte-identical.
 */

private fun TextStyle.customize(fontScale: Float, weight: FontWeight): TextStyle = copy(
    fontSize = if (fontSize.isUnspecified) fontSize else fontSize * fontScale,
    lineHeight = if (lineHeight.isUnspecified) lineHeight else lineHeight * fontScale,
    fontWeight = weight,
)

/**
 * Apply the font scale and per-role weights to every slot in the base
 * [Typography]. Slot→role map: display/headline→headers, title→titles,
 * body→context, label→badges. ("times" has no dedicated M3 slot — call sites
 * use [roleWeight] for timestamps.)
 */
fun Typography.customized(c: UiCustomization): Typography {
    val s = c.fontScale
    val w = c.weights
    val headers = w.headers.weight
    val titles = w.titles.weight
    val context = w.context.weight
    val badges = w.badges.weight
    return copy(
        displayLarge = displayLarge.customize(s, headers),
        displayMedium = displayMedium.customize(s, headers),
        displaySmall = displaySmall.customize(s, headers),
        headlineLarge = headlineLarge.customize(s, headers),
        headlineMedium = headlineMedium.customize(s, headers),
        headlineSmall = headlineSmall.customize(s, headers),
        titleLarge = titleLarge.customize(s, titles),
        titleMedium = titleMedium.customize(s, titles),
        titleSmall = titleSmall.customize(s, titles),
        bodyLarge = bodyLarge.customize(s, context),
        bodyMedium = bodyMedium.customize(s, context),
        bodySmall = bodySmall.customize(s, context),
        labelLarge = labelLarge.customize(s, badges),
        labelMedium = labelMedium.customize(s, badges),
        labelSmall = labelSmall.customize(s, badges),
    )
}

/** Scale every corner radius in the base [Shapes] by [UiCustomization.radiusScale]. */
fun Shapes.customized(c: UiCustomization): Shapes {
    if (c.radiusScale == 1f) return this
    val r = c.radiusScale
    return Shapes(
        extraSmall = RoundedCornerShape((10.dp * r)),
        small = RoundedCornerShape((12.dp * r)),
        medium = RoundedCornerShape((14.dp * r)),
        large = RoundedCornerShape((16.dp * r)),
        extraLarge = RoundedCornerShape((20.dp * r)),
    )
}

/**
 * Overlay the accent + surface presets onto a base [ColorScheme]. Only the
 * primary/accent roles and the background/surface/onSurface families are
 * replaced; the status and structural roles keep their base values so the
 * semantic system is untouched. [dark] selects which half of the surface preset
 * applies.
 */
fun ColorScheme.customized(c: UiCustomization, dark: Boolean): ColorScheme {
    val accentSolid = c.accentSolidFor(dark)
    val accentLight = c.accentLightFor(dark)
    val surf = c.surface
    val bg = if (dark) surf.darkBg else surf.lightBg
    val card = if (dark) surf.darkCard else surf.lightCard
    val text = if (dark) surf.darkText else surf.lightText
    // Border preset feeds outline/outlineVariant so components reading the
    // colorScheme outline (and the customBorder() helper) stay consistent.
    val outline = when (c.border) {
        BorderPreset.None -> Color_White.copy(alpha = 0f)
        BorderPreset.Accent -> accentSolid
        BorderPreset.Strong -> text.copy(alpha = 0.45f)
        BorderPreset.Hairline -> outlineVariant
    }
    return copy(
        primary = accentSolid,
        onPrimary = Color_White,
        secondary = accentLight,
        tertiary = accentLight,
        surfaceTint = if (dark) accentLight else accentSolid,
        inversePrimary = accentLight,
        background = bg,
        onBackground = text,
        surface = card,
        onSurface = text,
        surfaceVariant = if (dark) surf.darkBg else surf.lightBg,
        outline = outline,
        outlineVariant = outline,
    )
}

private val Color_White = androidx.compose.ui.graphics.Color(0xFFFFFFFF)
