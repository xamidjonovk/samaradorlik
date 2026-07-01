package uz.hokimiyat.feature.dashboard.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.size
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.core.i18n.R as I18nR

private const val DONUT_SIZE_DP = 180
private const val DONUT_STROKE_DP = 28

/**
 * Compose [Canvas] donut. Each [StatusBucket] becomes one arc whose sweep is
 * proportional to its share of [total]; the unused track sits underneath as a
 * full circle so a near-empty dashboard still reads as a chart, not a gap.
 *
 * Colors mirror `STATUS_COLORS` in `mobile/app/dashboard.tsx` literally so a
 * given state always reads with the same hue across platforms.
 */
@Composable
fun StatusDonut(
    data: List<StatusBucket>,
    total: Int,
    modifier: Modifier = Modifier,
) {
    val trackColor = Palette.Slate200
    Box(
        modifier = modifier.size(DONUT_SIZE_DP.dp),
        contentAlignment = Alignment.Center,
    ) {
        Canvas(modifier = Modifier.size(DONUT_SIZE_DP.dp)) {
            val stroke = Stroke(width = DONUT_STROKE_DP.dp.toPx())
            val inset = stroke.width / 2f
            val arcSize = Size(size.width - stroke.width, size.height - stroke.width)
            val topLeft = Offset(inset, inset)

            drawArc(
                color = trackColor,
                startAngle = 0f,
                sweepAngle = 360f,
                useCenter = false,
                topLeft = topLeft,
                size = arcSize,
                style = stroke,
            )

            if (total <= 0) return@Canvas

            // Mobile starts the first slice at 12-o'clock (rotation -90) and
            // walks clockwise. Do the same here so the eye lands on the same
            // bucket on both clients.
            var cursor = -90f
            for (bucket in data) {
                val sweep = bucket.value.toFloat() / total * 360f
                drawArc(
                    color = donutColor(bucket.status),
                    startAngle = cursor,
                    sweepAngle = sweep,
                    useCenter = false,
                    topLeft = topLeft,
                    size = arcSize,
                    style = stroke,
                )
                cursor += sweep
            }
        }

        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(
                text = total.toString(),
                style = MaterialTheme.typography.headlineMedium,
                fontWeight = biasedWeight(FontWeight.Bold),
                color = MaterialTheme.colorScheme.onSurface,
            )
            Text(
                text = stringResource(I18nR.string.dashboard_total_label).uppercase(),
                style = MaterialTheme.typography.labelSmall,
                fontWeight = biasedWeight(FontWeight.SemiBold),
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

/**
 * Status hex matches `STATUS_COLORS` in `mobile/app/dashboard.tsx`. Kept inline
 * rather than reusing [uz.hokimiyat.feature.tasks.ui.list.statusChipColors]
 * because chip colors are container/foreground pairs designed for text — the
 * donut needs a single saturated stroke per slice.
 */
internal fun donutColor(status: TaskStatus): Color = when (status) {
    TaskStatus.Created -> Palette.Slate300
    TaskStatus.Locked -> Palette.Slate400
    TaskStatus.Assigned -> Palette.Slate400
    TaskStatus.InProgress -> Palette.Orange500
    TaskStatus.Blocked -> Palette.ChartRed
    TaskStatus.InReview -> Palette.ChartPurple
    TaskStatus.Completed -> Palette.ChartGreen
    TaskStatus.Cancelled -> Palette.ChartRedDeep
    TaskStatus.Archived -> Palette.Slate300
}
