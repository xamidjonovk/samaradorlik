package uz.hokimiyat.feature.tasks.ui.list

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.feature.tasks.domain.TaskFlag
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * Status / priority palette + label resolution. Status colors track
 * TASK_FLOW.md §2.1 lifecycle; sub-state flags (Blocked / Delayed /
 * Escalated) render in a separate chip row, not here.
 */
data class ChipColors(val background: Color, val foreground: Color)

@Composable
@ReadOnlyComposable
fun statusChipColors(status: TaskStatus): ChipColors {
    val sem = HokimiyatColors.semantic
    // Voicely status ramp (Mobile.dc.html M1/M2): Jarayonda = blue, Ko'rikda =
    // purple — theme-aware pairs from Palette.Stat*, not the semantic roles.
    val dark = isSystemInDarkTheme()
    return when (status) {
        TaskStatus.Created -> ChipColors(SlateContainer, SlateOn)
        TaskStatus.Locked -> ChipColors(SlateContainer, SlateOn)
        TaskStatus.Assigned -> ChipColors(IndigoContainer, IndigoOn)
        TaskStatus.InProgress ->
            if (dark) ChipColors(Palette.StatInProgressContDark, Palette.StatInProgress)
            else ChipColors(Palette.StatInProgressContLight, Palette.StatInProgressLight)
        TaskStatus.Blocked -> ChipColors(sem.dangerContainer, sem.danger)
        TaskStatus.InReview ->
            if (dark) ChipColors(Palette.StatReviewContDark, Palette.StatReview)
            else ChipColors(Palette.StatReviewContLight, Palette.StatReviewLight)
        TaskStatus.Completed -> ChipColors(sem.successContainer, sem.success)
        TaskStatus.Cancelled -> ChipColors(sem.dangerContainer, sem.danger)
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

/**
 * Card left-edge priority stripe. Theme-aware to match the Voicely design:
 * dark mode uses the bright ramp (rose #FB7185 / amber #FBBF24 / green #4ADE80),
 * light mode the deep ramp (#BE123C / #D97706 / #059669). Driven off the
 * semantic role colors so it always tracks the active theme.
 */
@Composable
@ReadOnlyComposable
fun priorityStripeColor(priority: TaskPriority): Color {
    val sem = HokimiyatColors.semantic
    return when (priority) {
        TaskPriority.High -> sem.danger
        TaskPriority.Medium -> sem.warning
        TaskPriority.Low -> sem.success
    }
}

@Composable
@ReadOnlyComposable
fun statusLabel(status: TaskStatus): String = stringResource(
    when (status) {
        TaskStatus.Created -> I18nR.string.task_status_created
        TaskStatus.Locked -> I18nR.string.task_status_locked
        TaskStatus.Assigned -> I18nR.string.task_status_assigned
        TaskStatus.InProgress -> I18nR.string.task_status_in_progress
        TaskStatus.Blocked -> I18nR.string.task_status_blocked
        TaskStatus.InReview -> I18nR.string.task_status_in_review
        TaskStatus.Completed -> I18nR.string.task_status_completed
        TaskStatus.Cancelled -> I18nR.string.task_status_cancelled
        TaskStatus.Archived -> I18nR.string.task_status_archived
    },
)

@Composable
@ReadOnlyComposable
fun flagChipColors(flag: TaskFlag): ChipColors {
    val sem = HokimiyatColors.semantic
    // Flag overlays per design system §06: DELAYED = amber (warning),
    // BLOCKED = red (danger), ESCALATED = its own pink — theme-aware so it
    // never collapses into the red BLOCKED chip.
    return when (flag) {
        TaskFlag.Delayed -> ChipColors(sem.warningContainer, sem.warning)
        TaskFlag.Blocked -> ChipColors(sem.dangerContainer, sem.danger)
        TaskFlag.Escalated ->
            if (isSystemInDarkTheme()) {
                ChipColors(Palette.StatEscalatedContDark, Palette.StatEscalated)
            } else {
                ChipColors(Palette.StatEscalatedContLight, Palette.StatEscalated)
            }
    }
}

@Composable
@ReadOnlyComposable
fun flagLabel(flag: TaskFlag): String = stringResource(
    when (flag) {
        TaskFlag.Delayed -> I18nR.string.task_flag_delayed
        TaskFlag.Blocked -> I18nR.string.task_flag_blocked
        TaskFlag.Escalated -> I18nR.string.task_flag_escalated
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
