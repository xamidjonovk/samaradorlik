package uz.hokimiyat.core.designsystem.theme

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Shapes
import androidx.compose.ui.unit.dp

/**
 * Notion Analysis radius scale mapped onto Material3 Shapes slots.
 *
 *   Notion token   → M3 slot       value   use
 *   xs   4 dp      → extraSmall    4 dp    form fields, small tags, inline chips
 *   sm   5 dp      → small         5 dp    menu items, list rows, status pills
 *   md   8 dp      → medium        8 dp    utility / nav buttons, smaller cards
 *   lg   12 dp     → large         12 dp   feature cards, illustration frames
 *   xl   16 dp     → extraLarge    16 dp   large containers, image wells
 *
 * Pill CTAs use RoundedCornerShape(percent=50) / CircleShape at call sites.
 * [Pill] is provided here as a convenience token alongside the Shapes scale.
 */
internal val HokimiyatShapes = Shapes(
    extraSmall = RoundedCornerShape(4.dp),   // xs — inputs, chips
    small      = RoundedCornerShape(5.dp),   // sm — menu items, rows
    medium     = RoundedCornerShape(8.dp),   // md — utility buttons
    large      = RoundedCornerShape(12.dp),  // lg — feature cards
    extraLarge = RoundedCornerShape(16.dp),  // xl — large containers
)

/**
 * Pill shape token — fully rounded (50 % of min side).
 * Use for marketing primary / secondary CTAs and badge pills per spec.
 * Do NOT apply to form fields — inputs stay tight at [HokimiyatShapes.extraSmall].
 */
val Pill = RoundedCornerShape(percent = 50)
