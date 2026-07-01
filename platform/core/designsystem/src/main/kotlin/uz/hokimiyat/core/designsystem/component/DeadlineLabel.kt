package uz.hokimiyat.core.designsystem.component

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CalendarMonth
import androidx.compose.material.icons.outlined.Schedule
import androidx.compose.material3.Icon
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp

/**
 * Which time unit a deadline label is expressed in — drives the leading icon.
 * `Hours`/`Minutes` show a clock, `Days` and an absolute `Date` show a calendar.
 * Kept unit-only (no formatting) so each feature owns its own i18n + thresholds
 * while the icon+row presentation stays consistent app-wide.
 */
enum class DeadlineUnit { Minutes, Hours, Days, Date }

private val DeadlineUnit.icon: ImageVector
    get() = when (this) {
        DeadlineUnit.Minutes, DeadlineUnit.Hours -> Icons.Outlined.Schedule
        DeadlineUnit.Days, DeadlineUnit.Date -> Icons.Outlined.CalendarMonth
    }

/**
 * A deadline / time-left label: a leading clock (hours/minutes) or calendar
 * (days/date) icon followed by the already-formatted [text] (e.g. "2 hours",
 * "3 days left"). Formatting and pluralization are resolved by the caller; this
 * only owns the icon choice and the icon↔text layout so every screen renders
 * deadlines identically.
 */
@Composable
fun DeadlineLabel(
    text: String,
    unit: DeadlineUnit,
    modifier: Modifier = Modifier,
    color: Color = LocalContentColor.current,
    textStyle: TextStyle = MaterialTheme.typography.labelSmall,
    fontWeight: FontWeight? = null,
) {
    Row(
        modifier = modifier,
        horizontalArrangement = Arrangement.spacedBy(4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(
            imageVector = unit.icon,
            contentDescription = null,
            tint = color,
            modifier = Modifier.size(14.dp),
        )
        Text(
            text = text,
            style = textStyle,
            color = color,
            fontWeight = fontWeight,
        )
    }
}
