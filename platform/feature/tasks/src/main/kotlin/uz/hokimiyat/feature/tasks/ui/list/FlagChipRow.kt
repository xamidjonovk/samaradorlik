package uz.hokimiyat.feature.tasks.ui.list

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import uz.hokimiyat.feature.tasks.domain.TaskFlag
import uz.hokimiyat.core.designsystem.theme.scaledRadius

/**
 * Sub-state flag chip row per TASK_FLOW.md §2.2 — non-blocking pills
 * (Delayed / Blocked / Escalated) rendered beneath the global status chip.
 * No-op when the flag list is empty so callers can drop it in unconditionally.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun FlagChipRow(
    flags: List<TaskFlag>,
    modifier: Modifier = Modifier,
) {
    if (flags.isEmpty()) return
    FlowRow(
        modifier = modifier,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        flags.forEach { flag ->
            val colors = flagChipColors(flag)
            Text(
                text = flagLabel(flag),
                style = MaterialTheme.typography.labelSmall,
                color = colors.foreground,
                modifier = Modifier
                    .clip(scaledRadius(6.dp))
                    .background(colors.background)
                    .padding(horizontal = 6.dp, vertical = 2.dp),
            )
        }
    }
}
