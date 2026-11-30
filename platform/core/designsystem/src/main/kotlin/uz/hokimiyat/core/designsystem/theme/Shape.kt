package uz.hokimiyat.core.designsystem.theme

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Shapes
import androidx.compose.ui.unit.dp

/**
 * Voicely radius scale mapped onto Material3 Shapes slots.
 *
 *   Voicely token → M3 slot       value   use
 *   xs  10 dp     → extraSmall    10 dp   inline mini chips, tight tags
 *   sm  12 dp     → small         12 dp   calendar cells, mini cards, list rows
 *   md  14 dp     → medium        14 dp   form fields, utility buttons, exec rows
 *   lg  16 dp     → large         16 dp   detail cards, search bar, CTAs
 *   xl  20 dp     → extraLarge    20 dp   task cards, feature panels
 *
 * Larger containers use call-site RoundedCornerShape (34 dp tab bar, 30 dp
 * hero-band bottom corners). Pill CTAs / chips use [Pill].
 */
internal val HokimiyatShapes = Shapes(
    extraSmall = RoundedCornerShape(10.dp), // xs — mini chips, tags
    small      = RoundedCornerShape(12.dp), // sm — calendar cells, mini cards
    medium     = RoundedCornerShape(14.dp), // md — fields, utility buttons
    large      = RoundedCornerShape(16.dp), // lg — detail cards, search, CTAs
    extraLarge = RoundedCornerShape(20.dp), // xl — task cards, panels
)

/** Fully-rounded pill — status chips, filter chips, marketing CTAs. */
val Pill = RoundedCornerShape(percent = 50)

/** Task/feature card radius — the Voicely signature 20 dp. */
val CardShape = RoundedCornerShape(20.dp)

/** Detail-card / search-bar radius — 16 dp. */
val PanelShape = RoundedCornerShape(16.dp)

/** Field / utility-button radius — 14 dp. */
val FieldShape = RoundedCornerShape(14.dp)

/** Floating bottom-nav bar radius — 34 dp. */
val TabBarShape = RoundedCornerShape(34.dp)
