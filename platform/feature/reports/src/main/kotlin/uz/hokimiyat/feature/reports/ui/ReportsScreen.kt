package uz.hokimiyat.feature.reports.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import java.time.LocalDate
import java.util.Locale
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.ui.error.userMessage
import uz.hokimiyat.core.ui.state.ErrorState
import uz.hokimiyat.core.ui.state.LoadingState
import uz.hokimiyat.core.i18n.R as I18nR

private val PRESETS = listOf(7L, 30L, 90L)

/**
 * Stateless Reports screen. Mirrors `mobile/app/reports.tsx`: header,
 * range/dept chip strips, export CTA, KPI cards, top-10 bar chart, and the
 * per-employee list with YoY deltas. The route layer drives the export
 * Share intent off [ReportsUiState.exportEvent].
 */
@Composable
fun ReportsScreen(
    state: ReportsUiState,
    onPreset: (Long) -> Unit,
    onDepartmentSelect: (String?) -> Unit,
    onExport: () -> Unit,
    onRetry: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Surface(
        color = MaterialTheme.colorScheme.background,
        modifier = modifier.fillMaxSize(),
    ) {
        when {
            !state.canView -> ForbiddenState()
            state.isLoading && state.summary == null && state.error == null -> LoadingState()
            state.error != null && state.summary == null ->
                ErrorState(detail = state.error.userMessage(), onRetry = onRetry)
            else -> Loaded(
                state = state,
                onPreset = onPreset,
                onDepartmentSelect = onDepartmentSelect,
                onExport = onExport,
            )
        }
    }
}

@Composable
private fun Loaded(
    state: ReportsUiState,
    onPreset: (Long) -> Unit,
    onDepartmentSelect: (String?) -> Unit,
    onExport: () -> Unit,
) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(bottom = 96.dp),
    ) {
        item { Header() }
        item {
            FilterCard(
                state = state,
                onPreset = onPreset,
                onDepartmentSelect = onDepartmentSelect,
            )
        }
        item {
            ExportButton(
                isExporting = state.isExporting,
                enabled = state.summary != null && !state.isLoading,
                onClick = onExport,
            )
        }
        if (state.error != null) {
            item { ErrorBanner(state.error.userMessage().orEmpty()) }
        }

        val summary = state.summary
        when {
            summary == null || summary.assigned == 0 -> item { EmptyCard() }
            else -> {
                item { KpiStrip(summary) }
                item { TopPerformersCard(state.topRows) }
                item {
                    EmployeeListCard(rows = state.allRows, yoyById = state.yoyByUserId)
                }
            }
        }
    }
}

@Composable
private fun ForbiddenState() {
    Box(modifier = Modifier.fillMaxSize().padding(24.dp), contentAlignment = Alignment.Center) {
        Text(
            text = stringResource(I18nR.string.reports_forbidden),
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center,
        )
    }
}

@Composable
private fun Header() {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .background(MaterialTheme.colorScheme.surface)
            .padding(horizontal = 20.dp, vertical = 18.dp),
    ) {
        Text(
            text = stringResource(I18nR.string.reports_title),
            style = MaterialTheme.typography.titleLarge,
            fontWeight = biasedWeight(FontWeight.Bold),
        )
        Spacer(Modifier.height(2.dp))
        Text(
            text = stringResource(I18nR.string.reports_subtitle),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun FilterCard(
    state: ReportsUiState,
    onPreset: (Long) -> Unit,
    onDepartmentSelect: (String?) -> Unit,
) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = scaledRadius(12.dp),
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 6.dp)
            .border(1.dp, MaterialTheme.colorScheme.outlineVariant, scaledRadius(12.dp)),
    ) {
        Column(modifier = Modifier.padding(12.dp)) {
            Text(
                text = stringResource(I18nR.string.reports_range).uppercase(),
                style = MaterialTheme.typography.labelSmall,
                fontWeight = biasedWeight(FontWeight.SemiBold),
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                PRESETS.forEach { days ->
                    val active = state.range.matchesPreset(days)
                    PillChip(
                        label = "${days}d",
                        active = active,
                        onClick = { onPreset(days) },
                    )
                }
            }
            Spacer(Modifier.height(8.dp))
            Text(
                text = "${state.range.from} → ${state.range.to}",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )

            if (state.canScopeDept) {
                Spacer(Modifier.height(12.dp))
                Text(
                    text = stringResource(I18nR.string.reports_department).uppercase(),
                    style = MaterialTheme.typography.labelSmall,
                    fontWeight = biasedWeight(FontWeight.SemiBold),
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Spacer(Modifier.height(8.dp))
                Row(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                ) {
                    PillChip(
                        label = stringResource(I18nR.string.reports_all_depts),
                        active = state.departmentId == null,
                        onClick = { onDepartmentSelect(null) },
                    )
                    state.departments.forEach { dept ->
                        PillChip(
                            label = dept.name,
                            active = state.departmentId == dept.id,
                            onClick = { onDepartmentSelect(dept.id) },
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun PillChip(label: String, active: Boolean, onClick: () -> Unit) {
    val bg = if (active) Palette.Indigo600 else MaterialTheme.colorScheme.surface
    val fg = if (active) Color.White else MaterialTheme.colorScheme.onSurfaceVariant
    val borderColor =
        if (active) Palette.Indigo600 else MaterialTheme.colorScheme.outlineVariant
    Surface(
        color = bg,
        shape = scaledRadius(999.dp),
        modifier = Modifier
            .border(1.dp, borderColor, scaledRadius(999.dp))
            .clickable(onClick = onClick),
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            fontWeight = biasedWeight(FontWeight.SemiBold),
            color = fg,
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
        )
    }
}

@Composable
private fun ExportButton(isExporting: Boolean, enabled: Boolean, onClick: () -> Unit) {
    val active = enabled && !isExporting
    val bg = if (active) Palette.Indigo600 else Palette.Indigo400
    Surface(
        color = bg,
        shape = scaledRadius(12.dp),
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 6.dp)
            .height(48.dp)
            .clickable(enabled = active, onClick = onClick),
    ) {
        Box(contentAlignment = Alignment.Center) {
            Text(
                text = stringResource(
                    if (isExporting) I18nR.string.reports_exporting
                    else I18nR.string.reports_export_xlsx
                ),
                style = MaterialTheme.typography.labelLarge,
                fontWeight = biasedWeight(FontWeight.SemiBold),
                color = Color.White,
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
private fun EmptyCard() {
    SectionCard {
        Text(
            text = stringResource(I18nR.string.reports_empty),
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center,
            modifier = Modifier.fillMaxWidth().padding(vertical = 24.dp),
        )
    }
}

@Composable
private fun KpiStrip(summary: ReportSummary) {
    val cards = listOf(
        KpiCardSpec(
            label = stringResource(I18nR.string.reports_people),
            value = summary.peopleCount.toString(),
            sub = null,
            subColor = null,
            accent = Palette.Slate400,
        ),
        KpiCardSpec(
            label = stringResource(I18nR.string.reports_completion_pct),
            value = String.format(Locale.getDefault(), "%.1f%%", summary.completionPct),
            sub = stringResource(I18nR.string.reports_yoy_delta).replace(
                "{value}",
                String.format(
                    Locale.getDefault(),
                    if (summary.deltaCompletionPct >= 0) "+%.1f" else "%.1f",
                    summary.deltaCompletionPct,
                ),
            ),
            subColor = if (summary.deltaCompletionPct >= 0)
                HokimiyatColors.semantic.success
            else HokimiyatColors.semantic.danger,
            accent = Palette.Emerald500,
        ),
        KpiCardSpec(
            label = stringResource(I18nR.string.reports_avg_delay),
            value = String.format(Locale.getDefault(), "%.1f", summary.avgDelayHours),
            sub = stringResource(I18nR.string.reports_hours),
            subColor = null,
            accent = Palette.Amber500,
        ),
        KpiCardSpec(
            label = stringResource(I18nR.string.reports_blockers),
            value = summary.blockers.toString(),
            sub = stringResource(I18nR.string.reports_of_assigned)
                .replace("{count}", summary.assigned.toString()),
            subColor = null,
            accent = Palette.Rose500,
        ),
    )
    Column(
        modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        cards.chunked(2).forEach { row ->
            Row(
                modifier = Modifier.fillMaxWidth().height(IntrinsicSize.Min),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                row.forEach { spec ->
                    KpiCard(spec = spec, modifier = Modifier.weight(1f).fillMaxHeight())
                }
                if (row.size == 1) Spacer(Modifier.weight(1f))
            }
        }
    }
}

private data class KpiCardSpec(
    val label: String,
    val value: String,
    val sub: String?,
    val subColor: Color?,
    val accent: Color,
)

@Composable
private fun KpiCard(spec: KpiCardSpec, modifier: Modifier = Modifier) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = scaledRadius(12.dp),
        modifier = modifier.border(
            1.dp,
            MaterialTheme.colorScheme.outlineVariant,
            scaledRadius(12.dp),
        ),
    ) {
        Row(modifier = Modifier.fillMaxHeight()) {
            Box(
                modifier = Modifier.width(4.dp).fillMaxHeight().background(spec.accent),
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
                    text = spec.value,
                    style = MaterialTheme.typography.headlineSmall,
                    fontWeight = biasedWeight(FontWeight.Bold),
                )
                if (spec.sub != null) {
                    Spacer(Modifier.height(2.dp))
                    Text(
                        text = spec.sub,
                        style = MaterialTheme.typography.labelSmall,
                        color = spec.subColor ?: MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }
        }
    }
}

@Composable
private fun TopPerformersCard(rows: List<KpiRow>) {
    SectionCard {
        Text(
            text = stringResource(I18nR.string.reports_top_performers).uppercase(),
            style = MaterialTheme.typography.labelSmall,
            fontWeight = biasedWeight(FontWeight.SemiBold),
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(8.dp))
        if (rows.isEmpty()) {
            Text(
                text = stringResource(I18nR.string.reports_empty),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
                modifier = Modifier.fillMaxWidth().padding(vertical = 16.dp),
            )
        } else {
            TopBarChart(rows = rows)
        }
    }
}

@Composable
private fun EmployeeListCard(rows: List<KpiRow>, yoyById: Map<String, KpiRow>) {
    SectionCard {
        Text(
            text = stringResource(I18nR.string.reports_by_employee).uppercase(),
            style = MaterialTheme.typography.labelSmall,
            fontWeight = biasedWeight(FontWeight.SemiBold),
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(8.dp))
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            rows.forEach { row ->
                EmployeeRow(row = row, yoy = yoyById[row.userId])
            }
        }
    }
}

@Composable
private fun EmployeeRow(row: KpiRow, yoy: KpiRow?) {
    Surface(
        // surfaceVariant (not a fixed Slate50) so the per-employee row follows
        // light/dark mode — warm paper in light, deep ink in dark — instead of
        // staying clinical white when dark mode is active.
        color = MaterialTheme.colorScheme.surfaceVariant,
        shape = scaledRadius(10.dp),
        modifier = Modifier
            .fillMaxWidth()
            .border(1.dp, MaterialTheme.colorScheme.outlineVariant, scaledRadius(10.dp)),
    ) {
        Column(modifier = Modifier.padding(12.dp)) {
            Text(
                text = row.fullName,
                style = MaterialTheme.typography.bodyMedium,
                fontWeight = biasedWeight(FontWeight.SemiBold),
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Text(
                text = row.email,
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Spacer(Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Stat(
                    label = stringResource(I18nR.string.reports_assigned),
                    value = row.assigned.toString(),
                )
                Stat(
                    label = stringResource(I18nR.string.reports_done),
                    value = row.done.toString(),
                )
                Stat(
                    label = stringResource(I18nR.string.reports_completion_pct),
                    value = String.format(Locale.getDefault(), "%.1f%%", row.completionPct),
                )
                Stat(
                    label = stringResource(I18nR.string.reports_avg_delay),
                    value = String.format(Locale.getDefault(), "%.1f", row.avgDelayHours),
                )
            }
            Spacer(Modifier.height(4.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Stat(
                    label = stringResource(I18nR.string.reports_blockers),
                    value = row.blockers.toString(),
                )
                Stat(
                    label = stringResource(I18nR.string.reports_score),
                    value = row.score.toInt().toString(),
                )
            }
            if (yoy != null) {
                Spacer(Modifier.height(6.dp))
                val dComp = row.completionPct - yoy.completionPct
                val dDelay = row.avgDelayHours - yoy.avgDelayHours
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Text(
                        text = String.format(
                            Locale.getDefault(),
                            if (dComp >= 0) "Δ%% +%.1f" else "Δ%% %.1f",
                            dComp,
                        ),
                        style = MaterialTheme.typography.labelSmall,
                        color = if (dComp >= 0)
                            HokimiyatColors.semantic.success
                        else HokimiyatColors.semantic.danger,
                    )
                    Text(
                        text = String.format(
                            Locale.getDefault(),
                            if (dDelay >= 0) "Δh +%.1f" else "Δh %.1f",
                            dDelay,
                        ),
                        style = MaterialTheme.typography.labelSmall,
                        color = if (dDelay <= 0)
                            HokimiyatColors.semantic.success
                        else HokimiyatColors.semantic.danger,
                    )
                }
            }
        }
    }
}

@Composable
private fun Stat(label: String, value: String) {
    Column {
        Text(
            text = label.uppercase(),
            style = MaterialTheme.typography.labelSmall,
            fontWeight = biasedWeight(FontWeight.SemiBold),
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Text(
            text = value,
            style = MaterialTheme.typography.bodySmall,
            fontWeight = biasedWeight(FontWeight.Medium),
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
            .border(1.dp, MaterialTheme.colorScheme.outlineVariant, scaledRadius(12.dp)),
    ) {
        Column(modifier = Modifier.padding(12.dp), content = content)
    }
}

private fun ReportRange.matchesPreset(days: Long): Boolean {
    val today = LocalDate.now()
    return to == today && from == today.minusDays(days)
}

@Preview(showBackground = true, heightDp = 1500)
@Composable
private fun ReportsScreenLoadedPreview() {
    val rows = (1..10).map { i ->
        KpiRow(
            userId = "u-$i",
            fullName = "Xodim $i",
            email = "x$i@gov.uz",
            departmentId = null,
            assigned = 20 - i,
            done = (20 - i) - i / 2,
            completionPct = 100.0 - i * 7,
            avgDelayHours = i * 0.7,
            blockers = i % 3,
            score = (100.0 - i * 5),
        )
    }
    HokimiyatTheme {
        ReportsScreen(
            state = ReportsUiState(
                isLoading = false,
                summary = ReportSummary.from(current = rows, yoy = rows.drop(2)),
                topRows = rows,
                allRows = rows,
                yoyByUserId = rows.drop(2).associateBy { it.userId },
            ),
            onPreset = {},
            onDepartmentSelect = {},
            onExport = {},
            onRetry = {},
        )
    }
}
