package uz.hokimiyat.feature.tasks.ui.list

import androidx.compose.runtime.Composable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * Status / priority palette + label resolution. Mirrors
 * `mobile/src/lib/taskLabels.ts` + `mobile/src/lib/taskTransitions.ts` so the
 * same color encodes the same state on both clients.
 */
data class ChipColors(val background: Color, val foreground: Color)

@Composable
@ReadOnlyComposable
fun statusChipColors(status: TaskStatus): ChipColors {
    val sem = HokimiyatColors.semantic
    return when (status) {
        TaskStatus.Created -> ChipColors(SlateContainer, SlateOn)
        TaskStatus.Assigned -> ChipColors(IndigoContainer, IndigoOn)
        TaskStatus.InProgress -> ChipColors(sem.warningContainer, sem.warning)
        TaskStatus.Blocker -> ChipColors(sem.dangerContainer, sem.danger)
        TaskStatus.Review -> ChipColors(IndigoContainer, IndigoOn)
        TaskStatus.Overdue -> ChipColors(sem.dangerContainer, sem.danger)
        TaskStatus.Done -> ChipColors(sem.successContainer, sem.success)
        TaskStatus.Archived -> ChipColors(SlateContainer, SlateOn)
    }
}

@Composable
@ReadOnlyComposable
internal fun priorityChipColors(priority: TaskPriority): ChipColors {
    val sem = HokimiyatColors.semantic
    return when (priority) {
        TaskPriority.High -> ChipColors(sem.dangerContainer, sem.danger)
        TaskPriority.Medium -> ChipColors(sem.warningContainer, sem.warning)
        TaskPriority.Low -> ChipColors(sem.successContainer, sem.success)
    }
}

fun priorityStripeColor(priority: TaskPriority): Color = when (priority) {
    TaskPriority.High -> Palette.Rose500
    TaskPriority.Medium -> Palette.Amber500
    TaskPriority.Low -> Palette.Emerald500
}

@Composable
@ReadOnlyComposable
fun statusLabel(status: TaskStatus): String = stringResource(
    when (status) {
        TaskStatus.Created -> I18nR.string.task_status_created
        TaskStatus.Assigned -> I18nR.string.task_status_assigned
        TaskStatus.InProgress -> I18nR.string.task_status_in_progress
        TaskStatus.Blocker -> I18nR.string.task_status_blocker
        TaskStatus.Review -> I18nR.string.task_status_review
        TaskStatus.Overdue -> I18nR.string.task_status_overdue
        TaskStatus.Done -> I18nR.string.task_status_done
        TaskStatus.Archived -> I18nR.string.task_status_archived
    },
)

@Composable
@ReadOnlyComposable
fun priorityLabel(priority: TaskPriority): String = stringResource(
    when (priority) {
        TaskPriority.High -> I18nR.string.task_priority_high
        TaskPriority.Medium -> I18nR.string.task_priority_medium
        TaskPriority.Low -> I18nR.string.task_priority_low
    },
)

private val SlateContainer = Palette.Slate100
private val SlateOn = Palette.Slate700
private val IndigoContainer = Palette.Indigo100
private val IndigoOn = Palette.Indigo700
