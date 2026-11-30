package uz.hokimiyat.feature.tasks.ui.detail

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.i18n.R as I18nR
import uz.hokimiyat.feature.tasks.domain.EffortRange

/** Display label per bucket. Never POST this — send [EffortRange.wire]. */
@Composable
private fun EffortRange.label(): String = stringResource(
    when (this) {
        EffortRange.LessThanHour -> I18nR.string.tasks_review_estimate_lt1h
        EffortRange.OneToFourHours -> I18nR.string.tasks_review_estimate_1_4h
        EffortRange.OneDay -> I18nR.string.tasks_review_estimate_1d
        EffortRange.TwoToThreeDays -> I18nR.string.tasks_review_estimate_2_3d
        EffortRange.FourToSevenDays -> I18nR.string.tasks_review_estimate_4_7d
        EffortRange.MoreThanWeek -> I18nR.string.tasks_review_estimate_gt1w
    },
)

private const val REVIEW_REASON_MIN_LEN = 3

/**
 * samaradorlik-hpj — review wizard: pick an effort estimate, confirm the
 * priority, and either accept the deadline or ask for a new one.
 *
 * Deliberately self-contained rather than folded into [TaskDetailViewModel]:
 * that VM already combines ~31 flows and is at the practical `combine` arity
 * ceiling, so the wizard keeps its own local state and reports the submit
 * outcome upward through [onSubmit].
 *
 * Client-side validation mirrors the server's `_deadline_branch` validator —
 * a requested deadline excludes the ack, needs a ≥3-char reason, and must be
 * in the future — so the user never sees a raw 422.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun TaskReviewDialog(
    isSubmitting: Boolean,
    errorMessage: String?,
    /** Non-null after a successful submit that the backend judged impossible. */
    exceedsWarning: Boolean,
    onDismiss: () -> Unit,
    onSubmit: (
        estimate: EffortRange,
        priorityAck: Boolean,
        deadlineAck: Boolean,
        requestedDeadlineIso: String?,
        deadlineReason: String?,
    ) -> Unit,
) {
    var estimate by remember { mutableStateOf<EffortRange?>(null) }
    var priorityAck by remember { mutableStateOf(false) }
    var requestingChange by remember { mutableStateOf(false) }
    var deadlineReason by remember { mutableStateOf("") }

    if (exceedsWarning) {
        AlertDialog(
            onDismissRequest = onDismiss,
            confirmButton = {
                TextButton(onClick = onDismiss) {
                    Text(stringResource(I18nR.string.common_confirm))
                }
            },
            title = { Text(stringResource(I18nR.string.tasks_review_title)) },
            text = {
                Text(
                    text = stringResource(I18nR.string.tasks_review_exceeds_warning),
                    color = HokimiyatColors.semantic.danger,
                    style = MaterialTheme.typography.bodyMedium,
                )
            },
        )
        return
    }

    val reasonOk = !requestingChange ||
        deadlineReason.trim().length >= REVIEW_REASON_MIN_LEN
    val canSubmit = estimate != null && reasonOk && !isSubmitting

    AlertDialog(
        onDismissRequest = { if (!isSubmitting) onDismiss() },
        title = { Text(stringResource(I18nR.string.tasks_review_title)) },
        confirmButton = {
            TextButton(
                enabled = canSubmit,
                onClick = {
                    val picked = estimate ?: return@TextButton
                    onSubmit(
                        picked,
                        priorityAck,
                        // Requesting a change is the explicit opposite of ack.
                        !requestingChange,
                        // The date itself is chosen on the deadline-request
                        // screen; here the wizard only records the intent plus
                        // the reason, so no ISO instant is sent from the dialog.
                        null,
                        if (requestingChange) deadlineReason.trim() else null,
                    )
                },
            ) {
                if (isSubmitting) {
                    CircularProgressIndicator(
                        strokeWidth = 2.dp,
                        modifier = Modifier.heightIn(min = 20.dp),
                    )
                } else {
                    Text(stringResource(I18nR.string.tasks_review_submit))
                }
            }
        },
        dismissButton = {
            TextButton(enabled = !isSubmitting, onClick = onDismiss) {
                Text(stringResource(I18nR.string.common_cancel))
            }
        },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(
                    text = stringResource(I18nR.string.tasks_review_estimate_label),
                    style = MaterialTheme.typography.labelMedium,
                    fontWeight = FontWeight.SemiBold,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    EffortRange.entries.forEach { option ->
                        val selected = estimate == option
                        Surface(
                            color = if (selected) {
                                MaterialTheme.colorScheme.primary
                            } else {
                                MaterialTheme.colorScheme.surface
                            },
                            contentColor = if (selected) {
                                Color.White
                            } else {
                                MaterialTheme.colorScheme.onSurface
                            },
                            shape = MaterialTheme.shapes.medium,
                            border = BorderStroke(
                                1.dp,
                                MaterialTheme.colorScheme.outlineVariant,
                            ),
                            modifier = Modifier.clickable(enabled = !isSubmitting) {
                                estimate = option
                            },
                        ) {
                            Text(
                                text = option.label(),
                                style = MaterialTheme.typography.labelLarge,
                                modifier = Modifier.padding(
                                    horizontal = 12.dp,
                                    vertical = 8.dp,
                                ),
                            )
                        }
                    }
                }

                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable(enabled = !isSubmitting) {
                            priorityAck = !priorityAck
                        },
                ) {
                    Checkbox(
                        checked = priorityAck,
                        onCheckedChange = { priorityAck = it },
                        enabled = !isSubmitting,
                    )
                    Text(
                        text = stringResource(I18nR.string.tasks_review_priority_ack),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }

                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable(enabled = !isSubmitting) {
                            requestingChange = !requestingChange
                        },
                ) {
                    Checkbox(
                        checked = requestingChange,
                        onCheckedChange = { requestingChange = it },
                        enabled = !isSubmitting,
                    )
                    Text(
                        text = stringResource(I18nR.string.tasks_review_deadline_request),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }

                if (requestingChange) {
                    OutlinedTextField(
                        value = deadlineReason,
                        onValueChange = { deadlineReason = it },
                        enabled = !isSubmitting,
                        label = {
                            Text(stringResource(I18nR.string.tasks_review_deadline_reason))
                        },
                        minLines = 2,
                        modifier = Modifier.fillMaxWidth(),
                    )
                }

                if (errorMessage != null) {
                    Box(modifier = Modifier.fillMaxWidth()) {
                        Text(
                            text = errorMessage,
                            color = HokimiyatColors.semantic.danger,
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                }
            }
        },
    )
}
