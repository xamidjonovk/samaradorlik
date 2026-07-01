package uz.hokimiyat.core.designsystem.theme

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

/**
 * Call-site helpers that fold the active [UiCustomization] into concrete values.
 * Screens use these instead of hardcoded `RoundedCornerShape(N.dp)` /
 * `FontWeight.X` / `BorderStroke(1.dp, ...)` so the Settings sliders actually
 * reach every component. All are cheap [ReadOnlyComposable]s reading
 * [LocalUiCustomization]; with the default customization they return the
 * original stock values, so the look is unchanged out of the box.
 */

/** A [RoundedCornerShape] whose corner is [corner] scaled by the radius setting. */
@Composable
@ReadOnlyComposable
fun scaledRadius(corner: Dp): RoundedCornerShape =
    RoundedCornerShape(corner * LocalUiCustomization.current.radiusScale)

/** Per-corner variant (e.g. the login hero band's rounded bottom). */
@Composable
@ReadOnlyComposable
fun scaledRadius(
    topStart: Dp = 0.dp,
    topEnd: Dp = 0.dp,
    bottomStart: Dp = 0.dp,
    bottomEnd: Dp = 0.dp,
): RoundedCornerShape {
    val r = LocalUiCustomization.current.radiusScale
    return RoundedCornerShape(topStart * r, topEnd * r, bottomStart * r, bottomEnd * r)
}

/**
 * Resolve an inline [base] weight to the user's per-role weight. The base's
 * magnitude picks the role: heavy (≥800)→headers, bold (≥600)→titles,
 * medium (≥500)→badges, normal→context. Screens that had hardcoded weights get
 * the right role automatically; use [roleWeight] directly when the role is known
 * (e.g. timestamps → [WeightRole.Times]).
 */
@Composable
@ReadOnlyComposable
fun biasedWeight(base: FontWeight): FontWeight {
    val role = when {
        base.weight >= FontWeight.W800.weight -> WeightRole.Headers
        base.weight >= FontWeight.SemiBold.weight -> WeightRole.Titles
        base.weight >= FontWeight.Medium.weight -> WeightRole.Badges
        else -> WeightRole.Context
    }
    return roleWeight(role)
}

/** The user-chosen [FontWeight] for a specific text [role]. */
@Composable
@ReadOnlyComposable
fun roleWeight(role: WeightRole): FontWeight {
    val w = LocalUiCustomization.current.weights
    return when (role) {
        WeightRole.Headers -> w.headers
        WeightRole.Titles -> w.titles
        WeightRole.Context -> w.context
        WeightRole.Badges -> w.badges
        WeightRole.Times -> w.times
    }.weight
}

/** The resolved border color for the active [BorderPreset] and theme. */
@Composable
@ReadOnlyComposable
fun customBorderColor(): Color {
    val c = LocalUiCustomization.current
    val dark = isSystemInDarkTheme()
    return when (c.border) {
        BorderPreset.None -> Color.Transparent
        BorderPreset.Hairline -> MaterialTheme.colorScheme.outlineVariant
        BorderPreset.Accent -> c.accentSolidFor(dark)
        BorderPreset.Strong -> MaterialTheme.colorScheme.onSurface.copy(alpha = 0.45f)
    }
}

/** Border width = [base] (default 1dp) scaled by the border-width setting. */
@Composable
@ReadOnlyComposable
fun customBorderWidth(base: Dp = 1.dp): Dp =
    base * LocalUiCustomization.current.borderScale

/**
 * A ready [BorderStroke] honoring the border color + width settings, or `null`
 * when the preset is None or width collapses to 0 (so callers can pass it
 * straight to `Surface(border = customBorder())`).
 */
@Composable
@ReadOnlyComposable
fun customBorder(base: Dp = 1.dp): BorderStroke? {
    val c = LocalUiCustomization.current
    if (c.border == BorderPreset.None) return null
    val width = base * c.borderScale
    if (width <= 0.dp) return null
    return BorderStroke(width, customBorderColor())
}

