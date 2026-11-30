package uz.hokimiyat.feature.dashboard.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import java.time.Duration
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.component.DeadlineLabel
import uz.hokimiyat.core.designsystem.component.DeadlineUnit
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.ui.error.userMessage
import uz.hokimiyat.core.ui.state.LoadingState
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.ui.list.priorityLabel
import uz.hokimiyat.feature.tasks.ui.list.statusLabel
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * Stateless dashboard. Mirrors `mobile/app/dashboard.tsx`: greeting header,
 * 5-card KPI strip, status donut with legend, urgent-24h list, overdue list.
 * Tapping any task row hands the id back to the route via [onTaskClick].
 *
 * First-paint loading is the only spinner state; once we have a cached
 * snapshot a transient network failure renders as an inline banner above the
 * cards rather than blanking the screen.
 *
 * [now] is parameterised so previews and tests get deterministic
 * "minutes until deadline" labels.
 */
@Composable
fun DashboardScreen(
    state: DashboardUiState,
    onTaskClick: (String) -> Unit,
    modifier: Modifier = Modifier,
    now: () -> Instant = Instant::now,
) {
    Surface(
        color = MaterialTheme.colorScheme.background,
        modifier = modifier.fillMaxSize(),
    ) {
        val showInitialSpinner =
            state.isLoading && state.summary.total == 0 && state.error == null
        if (showInitialSpinner) {
            LoadingState()
        } else {
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(bottom = 96.dp),
            ) {
                item { Header(state.greetingName) }

                if (state.error != null) {
                    item { ErrorBanner(state.error.userMessage().orEmpty()) }
                }

                item { KpiStrip(state.summary) }

                item { DonutCard(state.summary) }

                item { UrgentCard(state.summary.urgent, now(), onTaskClick) }

                if (state.summary.overdueList.isNotEmpty()) {
                    item { OverdueCard(state.summary.overdueList, onTaskClick) }
                }
            }
        }
    }
}

@Composable
private fun Header(greetingName: String?) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .background(MaterialTheme.colorScheme.surface)
            .padding(horizontal = 20.dp, vertical = 18.dp),
    ) {
        Text(
            text = stringResource(I18nR.string.dashboard_title),
            style = MaterialTheme.typography.titleLarge,
            fontWeight = biasedWeight(FontWeight.Bold),
            color = MaterialTheme.colorScheme.onSurface,
        )
        if (greetingName != null) {
            Spacer(Modifier.height(2.dp))
            Text(
                text = stringResource(I18nR.string.dashboard_greeting)
                    .replace("{name}", greetingName),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun ErrorBanner(message: String) {
    val danger = HokimiyatColors.semantic.danger
    Surface(
        color = HokimiyatColors.semantic.dangerContainer,
        shape = scaledRadius(8.dp),
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 8.dp),
    ) {
        Text(
            text = message,
            style = MaterialTheme.typography.bodySmall,
            color = danger,
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
        )
    }
}

@Composable
private fun KpiStrip(summary: DashboardSummary) {
    val cards = listOf(
        KpiCardSpec(
            label = stringResource(I18nR.string.dashboard_total),
            value = summary.total,
            sub = null,
            accent = Palette.Slate400,
        ),
        KpiCardSpec(
            label = stringResource(I18nR.string.dashboard_in_progress),
            value = summary.inProgress,
            sub = null,
            accent = Palette.Indigo500,
        ),
        KpiCardSpec(
            label = stringResource(I18nR.string.dashboard_done),
            value = summary.done,
            sub = stringResource(I18nR.string.dashboard_completion_rate)
                .replace("{rate}", summary.completionRate.toString()),
            accent = Palette.Emerald500,
        ),
        KpiCardSpec(
            label = stringResource(I18nR.string.dashboard_overdue),
            value = summary.overdue,
            sub = null,
            accent = Palette.Rose500,
        ),
        KpiCardSpec(
            label = stringResource(I18nR.string.dashboard_blocker),
            value = summary.blocker,
            sub = null,
            accent = Palette.ChartPurple,
        ),
    )

    val rowSize = 3
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        cards.chunked(rowSize).forEach { row ->
            Row(
                // Row gets min-intrinsic height so the accent stripe can
                // fillMaxHeight() and match the tallest card in the row.
                modifier = Modifier
                    .fillMaxWidth()
                    .height(IntrinsicSize.Min),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                row.forEach { spec ->
                    KpiCard(
                        spec = spec,
                        modifier = Modifier
                            .weight(1f)
                            .fillMaxHeight(),
                    )
                }
                repeat(rowSize - row.size) {
                    Spacer(modifier = Modifier.weight(1f))
                }
            }
        }
    }
}

private data class KpiCardSpec(
    val label: String,
    val value: Int,
    val sub: String?,
    val accent: Color,
)

@Composable
private fun KpiCard(spec: KpiCardSpec, modifier: Modifier = Modifier) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = scaledRadius(12.dp),
        modifier = modifier.border(
            width = 1.dp,
            color = MaterialTheme.colorScheme.outlineVariant,
            shape = scaledRadius(12.dp),
        ),
    ) {
        Row(modifier = Modifier.fillMaxHeight()) {
            // 4-dp accent stripe — mirrors mobile's `border-l-4 border-l-*`.
            Box(
                modifier = Modifier
                    .width(4.dp)
                    .fillMaxHeight()
                    .background(spec.accent),
            )
            Column(modifier = Modifier.padding(12.dp)) {
                Text(
                    text = spec.label.uppercase(),
                    style = MaterialTheme.typography.labelSmall,
                    fontWeight = biasedWeight(FontWeight.SemiBold),
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Spacer(Modifier.height(4.dp))
                Text(
                    text = spec.value.toString(),
                    style = MaterialTheme.typography.headlineSmall,
                    fontWeight = biasedWeight(FontWeight.Bold),
                    color = MaterialTheme.colorScheme.onSurface,
                )
                if (spec.sub != null) {
                    Spacer(Modifier.height(2.dp))
                    Text(
                        text = spec.sub,
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }
        }
    }
}

@Composable
private fun DonutCard(summary: DashboardSummary) {
    SectionCard {
        Text(
            text = stringResource(I18nR.string.dashboard_status_distribution).uppercase(),
            style = MaterialTheme.typography.labelSmall,
            fontWeight = biasedWeight(FontWeight.SemiBold),
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(8.dp))

        if (summary.statusDistribution.isEmpty()) {
            Text(
                text = stringResource(I18nR.string.dashboard_no_data),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 32.dp),
            )
            return@SectionCard
        }

        Column(
            modifier = Modifier.fillMaxWidth(),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            StatusDonut(data = summary.statusDistribution, total = summary.total)
            Spacer(Modifier.height(12.dp))
            DonutLegend(summary.statusDistribution)
        }
    }
}

@Composable
private fun DonutLegend(data: List<StatusBucket>) {
    // 2-column wrap-grid; mobile flex-wraps the chips. Closest equivalent
    // here without bringing in Accompanist FlowRow is a fixed two-column grid.
    val rows = data.chunked(2)
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        rows.forEach { row ->
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                row.forEach { bucket ->
                    LegendChip(bucket, modifier = Modifier.weight(1f))
                }
                if (row.size == 1) Spacer(modifier = Modifier.weight(1f))
            }
        }
    }
}

@Composable
private fun LegendChip(bucket: StatusBucket, modifier: Modifier = Modifier) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        modifier = modifier,
    ) {
        Box(
            modifier = Modifier
                .size(10.dp)
                .clip(CircleShape)
                .background(donutColor(bucket.status)),
        )
        Text(
            text = "${statusLabel(bucket.status)} (${bucket.value})",
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
private fun UrgentCard(
    urgent: List<UrgentTask>,
    now: Instant,
    onTaskClick: (String) -> Unit,
) {
    SectionCard {
        Text(
            text = stringResource(I18nR.string.dashboard_urgent_24h).uppercase(),
            style = MaterialTheme.typography.labelSmall,
            fontWeight = biasedWeight(FontWeight.SemiBold),
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(8.dp))

        if (urgent.isEmpty()) {
            Text(
                text = stringResource(I18nR.string.dashboard_no_urgent),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 16.dp),
            )
            return@SectionCard
        }

        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            urgent.forEach { task ->
                UrgentRow(task = task, now = now, onClick = { onTaskClick(task.id) })
            }
        }
    }
}

@Composable
private fun UrgentRow(task: UrgentTask, now: Instant, onClick: () -> Unit) {
    val accent = Palette.Indigo600
    Surface(
        color = Palette.Indigo50,
        shape = scaledRadius(8.dp),
        modifier = Modifier
            .fillMaxWidth()
            .border(1.dp, Palette.Indigo200, scaledRadius(8.dp))
            .clickable(onClick = onClick),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Box(
                modifier = Modifier
                    .size(8.dp)
                    .clip(CircleShape)
                    .background(accent),
            )
            Column(modifier = Modifier.weight(1f, fill = true)) {
                Text(
                    text = task.title,
                    style = MaterialTheme.typography.bodyMedium,
                    fontWeight = biasedWeight(FontWeight.Medium),
                    color = MaterialTheme.colorScheme.onSurface,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    text = task.primaryAssigneeName ?: "—",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            val (timeLeft, unit) = formatTimeLeft(now, task.deadline)
            DeadlineLabel(
                text = timeLeft,
                unit = unit,
                color = Palette.Indigo700,
                textStyle = MaterialTheme.typography.labelMedium,
                fontWeight = biasedWeight(FontWeight.SemiBold),
            )
        }
    }
}

@Composable
private fun OverdueCard(items: List<OverdueTask>, onTaskClick: (String) -> Unit) {
    val danger = HokimiyatColors.semantic.danger
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = scaledRadius(12.dp),
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 6.dp)
            .border(1.dp, Palette.Rose200, scaledRadius(12.dp)),
    ) {
        Column(modifier = Modifier.padding(12.dp)) {
            Text(
                text = stringResource(I18nR.string.dashboard_overdue_title).uppercase(),
                style = MaterialTheme.typography.labelSmall,
                fontWeight = biasedWeight(FontWeight.SemiBold),
                color = danger,
            )
            Spacer(Modifier.height(8.dp))
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items.forEach { item ->
                    OverdueRow(item = item, onClick = { onTaskClick(item.id) })
                }
            }
        }
    }
}

@Composable
private fun OverdueRow(item: OverdueTask, onClick: () -> Unit) {
    Surface(
        color = Palette.Rose50,
        shape = scaledRadius(8.dp),
        modifier = Modifier
            .fillMaxWidth()
            .border(1.dp, Palette.Rose200, scaledRadius(8.dp))
            .clickable(onClick = onClick),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp),
            verticalAlignment = Alignment.Top,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Column(modifier = Modifier.weight(1f, fill = true)) {
                Text(
                    text = item.title,
                    style = MaterialTheme.typography.bodyMedium,
                    fontWeight = biasedWeight(FontWeight.Medium),
                    color = MaterialTheme.colorScheme.onSurface,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
                Spacer(Modifier.height(2.dp))
                Text(
                    text = item.assigneeNamesJoined.ifBlank { "—" },
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            Column(horizontalAlignment = Alignment.End) {
                Text(
                    text = DATE_FMT.format(item.deadline.atZone(ZoneId.systemDefault())),
                    style = MaterialTheme.typography.labelSmall,
                    fontWeight = biasedWeight(FontWeight.SemiBold),
                    color = Palette.Rose700,
                )
                Spacer(Modifier.height(4.dp))
                PriorityChip(item.priority)
            }
        }
    }
}

@Composable
private fun PriorityChip(priority: TaskPriority) {
    // Mirrors the rose/amber/emerald container+foreground pairs from
    // mobile's `PRIORITY_STYLE`, expressed via semantic tokens so dark mode
    // recolors them in lockstep.
    val sem = HokimiyatColors.semantic
    val (bg, fg) = when (priority) {
        TaskPriority.High -> sem.dangerContainer to sem.danger
        TaskPriority.Medium -> sem.warningContainer to sem.warning
        TaskPriority.Low -> sem.successContainer to sem.success
    }
    Surface(color = bg, shape = scaledRadius(8.dp)) {
        Text(
            text = priorityLabel(priority),
            style = MaterialTheme.typography.labelSmall,
            color = fg,
            modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp),
        )
    }
}

@Composable
private fun SectionCard(content: @Composable ColumnScope.() -> Unit) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = scaledRadius(12.dp),
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 6.dp)
            .border(
                1.dp,
                MaterialTheme.colorScheme.outlineVariant,
                scaledRadius(12.dp),
            ),
    ) {
        Column(modifier = Modifier.padding(12.dp), content = content)
    }
}

/**
 * Time remaining until [deadline], rolled up to the largest natural unit
 * (days ≥ 1d, else hours ≥ 1h, else minutes) and rendered as a pluralized word
 * ("2 hours", "45 minutes"). Clamped at 0 so a just-passed deadline reads
 * "0 minutes" rather than a negative value. Pairs with the unit for icon choice.
 */
@Composable
private fun formatTimeLeft(now: Instant, deadline: Instant): Pair<String, DeadlineUnit> {
    val diff = Duration.between(now, deadline)
    val abs = if (diff.isNegative) Duration.ZERO else diff
    return when {
        abs.toDays() >= 1 -> {
            val days = abs.toDays().toInt()
            pluralStringResource(I18nR.plurals.common_dur_day, days, days) to DeadlineUnit.Days
        }
        abs.toHours() >= 1 -> {
            val hours = abs.toHours().toInt()
            pluralStringResource(I18nR.plurals.common_dur_hour, hours, hours) to DeadlineUnit.Hours
        }
        else -> {
            val mins = abs.toMinutes().toInt()
            pluralStringResource(I18nR.plurals.common_dur_min, mins, mins) to DeadlineUnit.Minutes
        }
    }
}

private val DATE_FMT: DateTimeFormatter =
    DateTimeFormatter.ofPattern("dd MMM", Locale.getDefault())

@Preview(showBackground = true)
@Composable
private fun DashboardScreenEmptyPreview() {
    HokimiyatTheme {
        DashboardScreen(
            state = DashboardUiState(isLoading = false),
            onTaskClick = {},
            now = { Instant.parse("2026-04-28T10:00:00Z") },
        )
    }
}

@Preview(showBackground = true, heightDp = 1400)
@Composable
private fun DashboardScreenLoadedPreview() {
    val now = Instant.parse("2026-04-28T10:00:00Z")
    HokimiyatTheme {
        DashboardScreen(
            state = DashboardUiState(
                greetingName = "Akmal Karimov",
                summary = DashboardSummary(
                    total = 18,
                    inProgress = 6,
                    overdue = 3,
                    done = 7,
                    blocker = 1,
                    completionRate = 39,
                    statusDistribution = listOf(
                        StatusBucket(TaskStatus.Completed, 7),
                        StatusBucket(TaskStatus.InProgress, 6),
                        StatusBucket(TaskStatus.Cancelled, 3),
                        StatusBucket(TaskStatus.Blocked, 1),
                        StatusBucket(TaskStatus.InReview, 1),
                    ),
                    urgent = listOf(
                        UrgentTask(
                            id = "t-1",
                            title = "Hisobotni tayyorlash",
                            deadline = now.plus(Duration.ofMinutes(45)),
                            primaryAssigneeName = "Sherzod Aliyev",
                        ),
                        UrgentTask(
                            id = "t-2",
                            title = "Bayonni imzolatib qaytarish",
                            deadline = now.plus(Duration.ofHours(6)),
                            primaryAssigneeName = "Madina Yo'ldosheva",
                        ),
                    ),
                    overdueList = listOf(
                        OverdueTask(
                            id = "t-9",
                            title = "Soliq inspektsiyasiga javob xatini yuborish",
                            priority = TaskPriority.High,
                            deadline = now.minus(Duration.ofHours(20)),
                            assigneeNamesJoined = "Otabek Yusupov",
                        ),
                    ),
                ),
                isLoading = false,
            ),
            onTaskClick = {},
            now = { now },
        )
    }
}
