package uz.hokimiyat.feature.tasks.ui.create

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SelectableDates
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TimePicker
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.material3.rememberTimePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.ui.error.userMessage
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.ui.list.priorityChipColors
import uz.hokimiyat.feature.tasks.ui.list.priorityLabel
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * Stateless task-create form. Mirrors `mobile/app/tasks/new.tsx`: title,
 * description, priority chips, deadline preset chips, assignee picker
 * (searchable, multi-select). Submit button sits in a sticky footer above
 * the keyboard so it's always reachable; the screen wraps `imePadding` so
 * the footer floats above the IME.
 */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun TaskNewScreen(
    state: TaskNewUiState,
    onBack: () -> Unit,
    onTitleChanged: (String) -> Unit,
    onDescriptionChanged: (String) -> Unit,
    onPriorityChanged: (TaskPriority) -> Unit,
    onDeadlinePresetChanged: (DeadlinePreset) -> Unit,
    onDeadlineCustomChanged: (java.time.Instant) -> Unit,
    onAssigneeSearchChanged: (String) -> Unit,
    onAssigneeToggled: (String) -> Unit,
    onRetryLoadUsers: () -> Unit,
    onSubmit: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Surface(
        color = MaterialTheme.colorScheme.background,
        modifier = modifier.fillMaxSize(),
    ) {
        Column(modifier = Modifier.fillMaxSize().imePadding()) {
            TopAppBar(
                title = { Text(stringResource(I18nR.string.tasks_new_title)) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(
                            imageVector = Icons.AutoMirrored.Outlined.ArrowBack,
                            contentDescription = stringResource(I18nR.string.common_go_back),
                        )
                    }
                },
            )

            if (state.forbidden) {
                ForbiddenPanel(onBack = onBack)
            } else {
                FormBody(
                    state = state,
                    onTitleChanged = onTitleChanged,
                    onDescriptionChanged = onDescriptionChanged,
                    onPriorityChanged = onPriorityChanged,
                    onDeadlinePresetChanged = onDeadlinePresetChanged,
                    onDeadlineCustomChanged = onDeadlineCustomChanged,
                    onAssigneeSearchChanged = onAssigneeSearchChanged,
                    onAssigneeToggled = onAssigneeToggled,
                    onRetryLoadUsers = onRetryLoadUsers,
                    onSubmit = onSubmit,
                    onBack = onBack,
                )
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun FormBody(
    state: TaskNewUiState,
    onTitleChanged: (String) -> Unit,
    onDescriptionChanged: (String) -> Unit,
    onPriorityChanged: (TaskPriority) -> Unit,
    onDeadlinePresetChanged: (DeadlinePreset) -> Unit,
    onDeadlineCustomChanged: (java.time.Instant) -> Unit,
    onAssigneeSearchChanged: (String) -> Unit,
    onAssigneeToggled: (String) -> Unit,
    onRetryLoadUsers: () -> Unit,
    onSubmit: () -> Unit,
    onBack: () -> Unit,
) {
    Box(modifier = Modifier.fillMaxSize()) {
        val scroll = rememberScrollState()
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(scroll)
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(20.dp),
        ) {
            TitleCard(
                value = state.title,
                error = state.titleError,
                onChanged = onTitleChanged,
            )
            DescriptionCard(
                value = state.description,
                onChanged = onDescriptionChanged,
            )
            PriorityCard(
                selected = state.priority,
                onSelected = onPriorityChanged,
            )
            DeadlineCard(
                preset = state.deadlinePreset,
                deadline = state.deadline,
                deadlineError = state.deadlineError,
                onSelected = onDeadlinePresetChanged,
                onCustomSelected = onDeadlineCustomChanged,
            )
            AssigneesCard(
                state = state,
                onSearchChanged = onAssigneeSearchChanged,
                onToggled = onAssigneeToggled,
                onRetry = onRetryLoadUsers,
            )

            if (state.submitError != null) {
                val fallback = stringResource(I18nR.string.common_unexpected_error)
                ErrorBanner(message = state.submitError.userMessage() ?: fallback)
            }

            Spacer(Modifier.height(96.dp)) // breathing room above sticky footer
        }

        SubmitFooter(
            isSubmitting = state.isSubmitting,
            onSubmit = onSubmit,
            onBack = onBack,
            modifier = Modifier.align(Alignment.BottomCenter),
        )
    }
}

@Composable
private fun TitleCard(value: String, error: TitleError?, onChanged: (String) -> Unit) {
    SectionCard(
        title = stringResource(I18nR.string.tasks_new_title_field) + " *",
    ) {
        OutlinedTextField(
            value = value,
            onValueChange = onChanged,
            placeholder = { Text(stringResource(I18nR.string.tasks_new_title_placeholder)) },
            singleLine = true,
            shape = scaledRadius(10.dp),
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 48.dp),
        )
        if (error == TitleError.TooShort) {
            ErrorText(stringResource(I18nR.string.tasks_new_error_title_min))
        }
    }
}

@Composable
private fun DescriptionCard(value: String, onChanged: (String) -> Unit) {
    SectionCard(title = stringResource(I18nR.string.tasks_new_description)) {
        OutlinedTextField(
            value = value,
            onValueChange = onChanged,
            placeholder = { Text(stringResource(I18nR.string.tasks_new_description_placeholder)) },
            shape = scaledRadius(10.dp),
            minLines = 3,
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 96.dp),
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun PriorityCard(selected: TaskPriority, onSelected: (TaskPriority) -> Unit) {
    SectionCard(title = stringResource(I18nR.string.tasks_new_priority)) {
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            PRIORITY_ORDER.forEach { priority ->
                val active = selected == priority
                val activeColors = priorityChipColors(priority)
                Chip(
                    label = priorityLabel(priority),
                    active = active,
                    activeBg = activeColors.background,
                    activeFg = activeColors.foreground,
                    onClick = { onSelected(priority) },
                )
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class, ExperimentalMaterial3Api::class)
@Composable
private fun DeadlineCard(
    preset: DeadlinePreset,
    deadline: Instant?,
    deadlineError: DeadlineError?,
    onSelected: (DeadlinePreset) -> Unit,
    onCustomSelected: (Instant) -> Unit,
) {
    // Two-step custom flow: pick a date, then a time. `pendingDate` holds the
    // chosen LocalDate between the two dialogs. Both dialogs inherit theme
    // colors from MaterialTheme.colorScheme (primary = #7C5CFC accent).
    var showDatePicker by remember { mutableStateOf(false) }
    var pendingDate by remember { mutableStateOf<LocalDate?>(null) }
    val zone = ZoneId.systemDefault()

    SectionCard(title = stringResource(I18nR.string.tasks_new_deadline)) {
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            DEADLINE_ORDER.forEach { p ->
                Chip(
                    label = deadlineLabel(p),
                    active = preset == p,
                    onClick = { onSelected(p) },
                )
            }
            Chip(
                label = stringResource(I18nR.string.tasks_new_deadline_custom),
                active = preset == DeadlinePreset.Custom,
                onClick = { showDatePicker = true },
            )
        }
        if (deadline != null) {
            Text(
                text = stringResource(I18nR.string.tasks_new_deadline_preview)
                    .replace("{value}", formatLongDateTime(deadline)),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        if (deadlineError == DeadlineError.ExceedsParent) {
            ErrorText(stringResource(I18nR.string.tasks_new_deadline_clamped))
        }
    }

    if (showDatePicker) {
        // Seed from the current selection if it is already a custom instant.
        val seedMillis = deadline?.toEpochMilli()
        val dateState = rememberDatePickerState(
            initialSelectedDateMillis = seedMillis,
            selectableDates = FutureSelectableDates,
        )
        DatePickerDialog(
            onDismissRequest = { showDatePicker = false },
            confirmButton = {
                TextButton(
                    enabled = dateState.selectedDateMillis != null,
                    onClick = {
                        val millis = dateState.selectedDateMillis
                        if (millis != null) {
                            // DatePicker reports UTC-midnight millis; take the
                            // calendar date only, time comes from the next step.
                            pendingDate = Instant.ofEpochMilli(millis)
                                .atZone(ZoneId.of("UTC")).toLocalDate()
                        }
                        showDatePicker = false
                    },
                ) { Text(stringResource(I18nR.string.common_confirm)) }
            },
            dismissButton = {
                TextButton(onClick = { showDatePicker = false }) {
                    Text(stringResource(I18nR.string.common_cancel))
                }
            },
        ) {
            DatePicker(state = dateState)
        }
    }

    val date = pendingDate
    if (date != null) {
        val seedTime = deadline?.atZone(zone)?.toLocalTime() ?: LocalTime.of(18, 0)
        TimePickerDialog(
            initialHour = seedTime.hour,
            initialMinute = seedTime.minute,
            onDismiss = { pendingDate = null },
            onConfirm = { hour, minute ->
                val instant = date.atTime(hour, minute).atZone(zone).toInstant()
                onCustomSelected(instant)
                pendingDate = null
            },
        )
    }
}

/** Blocks past calendar dates in the date picker. */
@OptIn(ExperimentalMaterial3Api::class)
private object FutureSelectableDates : SelectableDates {
    override fun isSelectableDate(utcTimeMillis: Long): Boolean {
        val today = LocalDate.now(ZoneId.of("UTC"))
            .atStartOfDay(ZoneId.of("UTC")).toInstant().toEpochMilli()
        return utcTimeMillis >= today
    }
}

/**
 * M3 has no bundled TimePicker dialog scaffold — wrap [TimePicker] in an
 * [AlertDialog] so the clock inherits theme colors and the confirm/cancel
 * actions match the date dialog.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun TimePickerDialog(
    initialHour: Int,
    initialMinute: Int,
    onDismiss: () -> Unit,
    onConfirm: (hour: Int, minute: Int) -> Unit,
) {
    val timeState = rememberTimePickerState(
        initialHour = initialHour,
        initialMinute = initialMinute,
        is24Hour = true,
    )
    AlertDialog(
        onDismissRequest = onDismiss,
        confirmButton = {
            TextButton(onClick = { onConfirm(timeState.hour, timeState.minute) }) {
                Text(stringResource(I18nR.string.common_confirm))
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text(stringResource(I18nR.string.common_cancel))
            }
        },
        text = {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                TimePicker(state = timeState)
            }
        },
    )
}

@Composable
private fun AssigneesCard(
    state: TaskNewUiState,
    onSearchChanged: (String) -> Unit,
    onToggled: (String) -> Unit,
    onRetry: () -> Unit,
) {
    SectionCard(
        title = stringResource(I18nR.string.tasks_new_assignees) + " *",
        trailingTitle = if (state.selectedAssigneeIds.isNotEmpty()) {
            stringResource(I18nR.string.tasks_new_assignees_selected)
                .replace("{count}", state.selectedAssigneeIds.size.toString())
        } else null,
    ) {
        OutlinedTextField(
            value = state.assigneeSearch,
            onValueChange = onSearchChanged,
            placeholder = { Text(stringResource(I18nR.string.tasks_new_assignees_search)) },
            singleLine = true,
            shape = scaledRadius(10.dp),
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 44.dp),
        )

        when {
            state.isLoadingUsers -> {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = 24.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    CircularProgressIndicator(strokeWidth = 2.dp, modifier = Modifier.size(20.dp))
                }
            }
            state.usersError != null -> {
                val fallback = stringResource(I18nR.string.common_unexpected_error)
                ErrorBannerInline(
                    message = state.usersError.userMessage() ?: fallback,
                    onRetry = onRetry,
                )
            }
            state.visibleAssignees.isEmpty() -> {
                Text(
                    text = stringResource(I18nR.string.tasks_new_assignees_empty),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(vertical = 12.dp),
                )
            }
            else -> {
                Surface(
                    color = MaterialTheme.colorScheme.surface,
                    shape = scaledRadius(10.dp),
                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Column {
                        state.visibleAssignees.forEachIndexed { index, item ->
                            val checked = state.selectedAssigneeIds.contains(item.id)
                            AssigneeRow(
                                item = item,
                                checked = checked,
                                showDivider = index > 0,
                                onClick = { onToggled(item.id) },
                            )
                        }
                    }
                }
            }
        }

        if (state.assigneeError == AssigneeError.Empty) {
            ErrorText(stringResource(I18nR.string.tasks_new_error_assignee_min))
        }
    }
}

@Composable
private fun AssigneeRow(
    item: UserPickerItem,
    checked: Boolean,
    showDivider: Boolean,
    onClick: () -> Unit,
) {
    Column {
        if (showDivider) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(1.dp)
                    .background(MaterialTheme.colorScheme.outlineVariant),
            )
        }
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 52.dp)
                .clickable(onClick = onClick)
                .padding(horizontal = 12.dp, vertical = 8.dp),
        ) {
            Box(
                modifier = Modifier
                    .size(20.dp)
                    .clip(scaledRadius(4.dp))
                    .background(
                        if (checked) MaterialTheme.colorScheme.primary
                        else MaterialTheme.colorScheme.surface,
                    ),
                contentAlignment = Alignment.Center,
            ) {
                if (checked) {
                    Text(
                        text = "✓",
                        style = MaterialTheme.typography.labelSmall,
                        fontWeight = biasedWeight(FontWeight.Bold),
                        color = MaterialTheme.colorScheme.onPrimary,
                    )
                }
            }
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = item.fullName,
                    style = MaterialTheme.typography.bodyMedium,
                    fontWeight = biasedWeight(FontWeight.Medium),
                    color = MaterialTheme.colorScheme.onSurface,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    text = item.email,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            Text(
                text = item.role.uppercase(Locale.getDefault()),
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun SectionCard(
    title: String,
    trailingTitle: String? = null,
    content: @Composable () -> Unit,
) {
    Column(
        modifier = Modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                text = title,
                style = MaterialTheme.typography.labelMedium,
                fontWeight = biasedWeight(FontWeight.SemiBold),
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.weight(1f),
            )
            if (trailingTitle != null) {
                Text(
                    text = trailingTitle,
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
        content()
    }
}

@Composable
private fun Chip(
    label: String,
    active: Boolean,
    onClick: () -> Unit,
    activeBg: Color = MaterialTheme.colorScheme.primary,
    activeFg: Color = MaterialTheme.colorScheme.onPrimary,
) {
    val bg = if (active) activeBg else MaterialTheme.colorScheme.surface
    val fg = if (active) activeFg else MaterialTheme.colorScheme.onSurfaceVariant
    val borderColor = if (active) Color.Transparent else MaterialTheme.colorScheme.outlineVariant
    Surface(
        color = bg,
        contentColor = fg,
        shape = RoundedCornerShape(50),
        border = BorderStroke(1.dp, borderColor),
        modifier = Modifier.clickable(onClick = onClick),
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            fontWeight = biasedWeight(FontWeight.Medium),
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
        )
    }
}

@Composable
private fun SubmitFooter(
    isSubmitting: Boolean,
    onSubmit: () -> Unit,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        tonalElevation = 2.dp,
        modifier = modifier
            .fillMaxWidth()
            .navigationBarsPadding(),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 12.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            OutlinedButton(
                onClick = onBack,
                enabled = !isSubmitting,
                shape = scaledRadius(10.dp),
                modifier = Modifier
                    .weight(1f)
                    .heightIn(min = 48.dp),
            ) {
                Text(
                    text = stringResource(I18nR.string.common_cancel),
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = biasedWeight(FontWeight.SemiBold),
                )
            }
            Button(
                onClick = onSubmit,
                enabled = !isSubmitting,
                shape = scaledRadius(10.dp),
                modifier = Modifier
                    .weight(1f)
                    .heightIn(min = 48.dp),
            ) {
                if (isSubmitting) {
                    CircularProgressIndicator(
                        strokeWidth = 2.dp,
                        color = MaterialTheme.colorScheme.onPrimary,
                        modifier = Modifier.size(20.dp),
                    )
                } else {
                    Text(
                        text = stringResource(I18nR.string.tasks_new_submit),
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = biasedWeight(FontWeight.SemiBold),
                    )
                }
            }
        }
    }
}

@Composable
private fun ForbiddenPanel(onBack: () -> Unit) {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .windowInsetsPadding(WindowInsets.navigationBars)
            .padding(24.dp),
        contentAlignment = Alignment.Center,
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            Box(
                modifier = Modifier
                    .size(56.dp)
                    .clip(CircleShape)
                    .background(MaterialTheme.colorScheme.surfaceVariant),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = "🔒",
                    style = MaterialTheme.typography.titleLarge,
                )
            }
            Text(
                text = stringResource(I18nR.string.tasks_new_forbidden),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurface,
            )
            Button(
                onClick = onBack,
                shape = scaledRadius(10.dp),
                modifier = Modifier.heightIn(min = 44.dp),
            ) {
                Text(
                    text = stringResource(I18nR.string.common_cancel),
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = biasedWeight(FontWeight.SemiBold),
                )
            }
        }
    }
}

@Composable
private fun ErrorBanner(message: String) {
    val sem = HokimiyatColors.semantic
    Surface(
        color = sem.dangerContainer,
        contentColor = sem.danger,
        modifier = Modifier.fillMaxWidth(),
        shape = scaledRadius(10.dp),
    ) {
        Text(
            text = message,
            style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
        )
    }
}

@Composable
private fun ErrorBannerInline(message: String, onRetry: () -> Unit) {
    val sem = HokimiyatColors.semantic
    Surface(
        color = sem.dangerContainer,
        contentColor = sem.danger,
        shape = scaledRadius(10.dp),
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onRetry),
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
        ) {
            Text(
                text = message,
                style = MaterialTheme.typography.bodySmall,
                modifier = Modifier.weight(1f),
            )
            Text(
                text = stringResource(I18nR.string.common_retry),
                style = MaterialTheme.typography.labelSmall,
                fontWeight = biasedWeight(FontWeight.SemiBold),
            )
        }
    }
}

@Composable
private fun ErrorText(message: String) {
    Text(
        text = message,
        style = MaterialTheme.typography.labelSmall,
        color = HokimiyatColors.semantic.danger,
    )
}

@Composable
private fun deadlineLabel(preset: DeadlinePreset): String = when (preset) {
    DeadlinePreset.None -> stringResource(I18nR.string.tasks_new_deadline_none)
    DeadlinePreset.Today -> stringResource(I18nR.string.tasks_new_deadline_today)
    DeadlinePreset.Tomorrow -> stringResource(I18nR.string.tasks_new_deadline_tomorrow)
    DeadlinePreset.Plus3 -> stringResource(I18nR.string.tasks_new_deadline_plus)
        .replace("{count}", "3")
    DeadlinePreset.Plus7 -> stringResource(I18nR.string.tasks_new_deadline_plus)
        .replace("{count}", "7")
    DeadlinePreset.Custom -> stringResource(I18nR.string.tasks_new_deadline_custom)
}

private fun formatLongDateTime(instant: java.time.Instant): String =
    instant.atZone(ZoneId.systemDefault()).format(LONG_DT_FMT)

private val LONG_DT_FMT: DateTimeFormatter =
    DateTimeFormatter.ofPattern("dd MMM yyyy, HH:mm", Locale.getDefault())

private val PRIORITY_ORDER: List<TaskPriority> = listOf(
    TaskPriority.High, TaskPriority.Medium, TaskPriority.Low,
)

private val DEADLINE_ORDER: List<DeadlinePreset> = listOf(
    DeadlinePreset.None,
    DeadlinePreset.Today,
    DeadlinePreset.Tomorrow,
    DeadlinePreset.Plus3,
    DeadlinePreset.Plus7,
)

@Preview(showBackground = true)
@Composable
private fun TaskNewScreenPreview() {
    HokimiyatTheme {
        TaskNewScreen(
            state = TaskNewUiState(
                title = "Sentyabr hisobot",
                description = "Bo'lim faoliyati",
                priority = TaskPriority.High,
                deadlinePreset = DeadlinePreset.Plus3,
                deadline = java.time.Instant.now().plusSeconds(3 * 86400),
                isLoadingUsers = false,
                assignees = listOf(
                    UserPickerItem("u1", "Anvar Karimov", "anvar@hokimiyat.uz", "ijrochi"),
                    UserPickerItem("u2", "Bobur Yusupov", "bobur@hokimiyat.uz", "rahbar"),
                ),
                selectedAssigneeIds = setOf("u1"),
            ),
            onBack = {},
            onTitleChanged = {},
            onDescriptionChanged = {},
            onPriorityChanged = {},
            onDeadlinePresetChanged = {},
            onDeadlineCustomChanged = {},
            onAssigneeSearchChanged = {},
            onAssigneeToggled = {},
            onRetryLoadUsers = {},
            onSubmit = {},
        )
    }
}

@Preview(showBackground = true)
@Composable
private fun TaskNewScreenForbiddenPreview() {
    HokimiyatTheme {
        TaskNewScreen(
            state = TaskNewUiState(forbidden = true, isLoadingUsers = false),
            onBack = {},
            onTitleChanged = {},
            onDescriptionChanged = {},
            onPriorityChanged = {},
            onDeadlinePresetChanged = {},
            onDeadlineCustomChanged = {},
            onAssigneeSearchChanged = {},
            onAssigneeToggled = {},
            onRetryLoadUsers = {},
            onSubmit = {},
        )
    }
}
