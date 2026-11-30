package uz.hokimiyat.platform.navigation

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.EmojiEvents
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.Verified
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.network.api.PerformanceDto

/**
 * Read-only performance content rendered inside the profile tabs. Mirrors the
 * web PerformanceTab: KPI tiles, department comparison, a score-history line
 * chart (custom [Canvas], no chart dependency) and milestone badges derived
 * client-side from the raw counts.
 */
@Composable
fun PerformanceContent(
    state: PerformanceUiState,
    modifier: Modifier = Modifier,
) {
    when {
        state.loading -> Box(
            modifier.fillMaxSize().padding(32.dp),
            contentAlignment = Alignment.Center,
        ) { CircularProgressIndicator() }

        state.data == null -> Box(
            modifier.fillMaxSize().padding(32.dp),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = state.error ?: "Maʼlumot yo'q",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }

        else -> PerformanceBody(state.data, modifier)
    }
}

@Composable
private fun PerformanceBody(perf: PerformanceDto, modifier: Modifier) {
    val earned = MILESTONES.count { it.earned(perf) }
    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        // KPI row (2x2)
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp), modifier = Modifier.fillMaxWidth()) {
            KpiCard("Ball", perf.score.toString(), "Daraja ${perf.level}", Palette.Indigo500, Modifier.weight(1f))
            KpiCard(
                "Bajarish",
                "${fmt(perf.completionPct)}%",
                "${perf.totalTasksDone}/${perf.totalTasksAssigned} vazifa",
                Palette.Emerald500,
                Modifier.weight(1f),
            )
        }
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp), modifier = Modifier.fillMaxWidth()) {
            val rank = perf.deptRank
            val pct = perf.deptPercentile
            KpiCard(
                "Bo'limdagi o'rin",
                if (perf.deptSize > 0 && rank != null) "$rank/${perf.deptSize}" else "—",
                if (perf.deptSize > 0 && pct != null) "Reyting ${fmt(pct)}%" else "Bo'lim yo'q",
                Palette.Amber500,
                Modifier.weight(1f),
            )
            KpiCard(
                "Kechikkan",
                perf.totalTasksOverdue.toString(),
                "${perf.totalBlockersCreated} to'siq",
                if (perf.totalTasksOverdue > 0) Palette.Rose500 else Palette.Slate400,
                Modifier.weight(1f),
            )
        }

        // Department comparison
        if (perf.deptSize > 0) {
            SectionCard(title = "Bo'lim bilan taqqoslash") {
                Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    StatBlock("Sizning balingiz", perf.score.toString())
                    StatBlock("Bo'lim o'rtacha", fmt(perf.deptAvgScore))
                    StatBlock("O'rtacha bajarish", "${fmt(perf.deptAvgCompletionPct)}%")
                }
            }
        }

        // Score history
        SectionCard(title = "Ball tarixi") {
            val points = perf.scoreHistory.map { it.scoreAfter }
            if (points.size > 1) {
                ScoreHistoryChart(
                    points = points,
                    lineColor = MaterialTheme.colorScheme.primary,
                    modifier = Modifier.fillMaxWidth().height(160.dp),
                )
            } else {
                Text(
                    text = "Ball o'zgarishi tarixi hali yetarli emas.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(vertical = 16.dp),
                )
            }
        }

        // Milestone badges
        SectionCard(title = "Yutuqlar ($earned/${MILESTONES.size})") {
            LazyVerticalGrid(
                columns = GridCells.Fixed(1),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.fillMaxWidth().height((MILESTONES.size * 64).dp),
                userScrollEnabled = false,
            ) {
                items(MILESTONES, key = { it.label }) { m ->
                    MilestoneRow(m, m.earned(perf))
                }
            }
        }
    }
}

@Composable
private fun KpiCard(label: String, value: String, sub: String, accent: androidx.compose.ui.graphics.Color, modifier: Modifier) {
    Surface(
        shape = scaledRadius(16.dp),
        color = MaterialTheme.colorScheme.surface,
        tonalElevation = 1.dp,
        shadowElevation = 1.dp,
        modifier = modifier,
    ) {
        Row(Modifier.fillMaxWidth()) {
            Box(Modifier.width(4.dp).height(72.dp).background(accent))
            Column(Modifier.padding(12.dp)) {
                Text(label, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text(value, fontSize = 22.sp, fontWeight = biasedWeight(FontWeight.SemiBold))
                Text(sub, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

@Composable
private fun StatBlock(label: String, value: String) {
    Column {
        Text(label, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(value, style = MaterialTheme.typography.titleMedium, fontWeight = biasedWeight(FontWeight.SemiBold))
    }
}

@Composable
private fun SectionCard(title: String, content: @Composable () -> Unit) {
    Surface(
        shape = scaledRadius(20.dp),
        color = MaterialTheme.colorScheme.surface,
        tonalElevation = 1.dp,
        shadowElevation = 1.dp,
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(title, style = MaterialTheme.typography.titleSmall, fontWeight = biasedWeight(FontWeight.SemiBold))
            content()
        }
    }
}

@Composable
private fun MilestoneRow(m: Milestone, earned: Boolean) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Box(
            modifier = Modifier
                .size(40.dp)
                .clip(CircleShape)
                .background(
                    if (earned) MaterialTheme.colorScheme.primaryContainer
                    else MaterialTheme.colorScheme.surfaceVariant,
                ),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                imageVector = if (earned) m.icon else Icons.Outlined.Lock,
                contentDescription = null,
                tint = if (earned) MaterialTheme.colorScheme.onPrimaryContainer
                else MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.size(20.dp),
            )
        }
        Column(Modifier.weight(1f)) {
            Text(
                m.label,
                style = MaterialTheme.typography.bodyMedium,
                fontWeight = biasedWeight(FontWeight.Medium),
                color = if (earned) MaterialTheme.colorScheme.onSurface
                else MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Text(m.desc, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

/** Minimal sparkline of [points] (chronological), auto-scaled to min..max. */
@Composable
private fun ScoreHistoryChart(
    points: List<Int>,
    lineColor: androidx.compose.ui.graphics.Color,
    modifier: Modifier = Modifier,
) {
    val gridColor = Palette.Slate200
    Canvas(modifier = modifier) {
        val min = points.min()
        val max = points.max()
        val span = (max - min).coerceAtLeast(1).toFloat()
        val padX = 8f
        val padY = 12f
        val w = size.width - padX * 2
        val h = size.height - padY * 2

        // baseline
        drawLine(
            color = gridColor,
            start = Offset(padX, size.height - padY),
            end = Offset(size.width - padX, size.height - padY),
            strokeWidth = 2f,
        )

        val stepX = if (points.size > 1) w / (points.size - 1) else 0f
        fun pt(i: Int): Offset {
            val x = padX + stepX * i
            val norm = (points[i] - min) / span
            val y = padY + (1f - norm) * h
            return Offset(x, y)
        }

        val path = Path().apply {
            moveTo(pt(0).x, pt(0).y)
            for (i in 1 until points.size) lineTo(pt(i).x, pt(i).y)
        }
        drawPath(path, color = lineColor, style = Stroke(width = 4f))
        for (i in points.indices) drawCircle(lineColor, radius = 4f, center = pt(i))
    }
}

private fun fmt(v: Double): String =
    if (v % 1.0 == 0.0) v.toInt().toString() else ((v * 10).toLong() / 10.0).toString()

// ---------------------------------------------------------------------------
// Milestones — derived from raw metrics, mirror the web PerformanceTab list.
// ---------------------------------------------------------------------------

private class Milestone(
    val label: String,
    val desc: String,
    val icon: androidx.compose.ui.graphics.vector.ImageVector,
    val earned: (PerformanceDto) -> Boolean,
)

private val MILESTONES = listOf(
    Milestone("Birinchi qadam", "1 ta vazifa bajarildi", Icons.Outlined.Verified) { it.totalTasksDone >= 1 },
    Milestone("10 vazifa", "10 ta vazifa bajarildi", Icons.Outlined.Verified) { it.totalTasksDone >= 10 },
    Milestone("50 vazifa", "50 ta vazifa bajarildi", Icons.Outlined.Verified) { it.totalTasksDone >= 50 },
    Milestone("100 vazifa", "100 ta vazifa bajarildi", Icons.Outlined.EmojiEvents) { it.totalTasksDone >= 100 },
    Milestone("Toza rekord", "Kechikkan vazifa yo'q", Icons.Outlined.Verified) { it.totalTasksAssigned > 0 && it.totalTasksOverdue == 0 },
    Milestone("Yuqori ball", "Ball 150 dan oshdi", Icons.Outlined.EmojiEvents) { it.score >= 150 },
    Milestone("Bo'lim yetakchisi", "Bo'limda 1-o'rin", Icons.Outlined.EmojiEvents) { it.deptSize > 1 && it.deptRank == 1 },
    Milestone("Top 10%", "Bo'limning eng yaxshi 10%", Icons.Outlined.EmojiEvents) { (it.deptPercentile ?: 0.0) >= 90 },
    Milestone("Muammo hal qiluvchi", "5 ta to'siq qayd etildi", Icons.Outlined.Verified) { it.totalBlockersCreated >= 5 },
)
