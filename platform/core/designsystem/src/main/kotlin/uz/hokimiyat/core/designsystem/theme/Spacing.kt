package uz.hokimiyat.core.designsystem.theme

import androidx.compose.ui.unit.dp

/**
 * Notion Analysis 8 dp spacing system.
 *
 *   Token   Value   Typical use
 *   xxs     4 dp    icon padding, tight internal gaps
 *   xs      8 dp    component internal padding, small gaps
 *   sm      12 dp   list-item padding, compact cards
 *   md      16 dp   default content padding, nav bar
 *   lg      24 dp   card interior padding, section gaps
 *   xl      28 dp   large section gaps
 *   xxl     32 dp   section-level vertical rhythm, hero padding
 *
 * Use these tokens instead of inlining dp literals in screen code so the
 * spacing system stays consistent with the design spec.
 */
object Spacing {
    val xxs = 4.dp
    val xs  = 8.dp
    val sm  = 12.dp
    val md  = 16.dp
    val lg  = 24.dp
    val xl  = 28.dp
    val xxl = 32.dp
}
