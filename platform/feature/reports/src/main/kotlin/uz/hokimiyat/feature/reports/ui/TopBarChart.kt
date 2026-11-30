package uz.hokimiyat.feature.reports.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.core.designsystem.theme.biasedWeight

/**
 * Compose-Canvas equivalent of mobile's `react-native-svg` top-10 bar chart.
 * Renders one row per [KpiRow]: name on the left (truncated), bar in the
 * middle scaled to `completionPct / 100`, percent label on the right. Layout
 * matches the SVG version (label width = 110, right pad = 36, bar height =
 * 16) so the two clients produce visually identical screenshots.
 */
private const val ROW_HEIGHT_DP = 28
private const val LABEL_WIDTH_DP = 110
private const val RIGHT_PAD_DP = 36
private const val BAR_HEIGHT_DP = 16
private const val MAX_NAME_CHARS = 14

@Composable
fun TopBarChart(rows: List<KpiRow>, modifier: Modifier = Modifier) {
    val measurer = rememberTextMeasurer()
    val barColor = Palette.Indigo600
    val gridColor = Palette.Slate200
    val nameColor = MaterialTheme.colorScheme.onSurfaceVariant
    val pctColor = MaterialTheme.colorScheme.onSurface

    val nameStyle = remember(nameColor) {
        TextStyle(color = nameColor, fontSize = 11.sp)
    }
    val pctWeight = biasedWeight(FontWeight.Medium)
    val pctStyle = remember(pctColor, pctWeight) {
        TextStyle(color = pctColor, fontSize = 10.sp, fontWeight = pctWeight)
    }

    val totalHeightDp = ROW_HEIGHT_DP * rows.size + 8

    Canvas(
        modifier = modifier
            .fillMaxWidth()
            .height(totalHeightDp.dp),
    ) {
        val rowH = ROW_HEIGHT_DP.dp.toPx()
        val labelW = LABEL_WIDTH_DP.dp.toPx()
        val padR = RIGHT_PAD_DP.dp.toPx()
        val barH = BAR_HEIGHT_DP.dp.toPx()
        val barTrackW = (size.width - labelW - padR).coerceAtLeast(0f)

        // 0% gridline at the start of the bar track. Mirrors the mobile SVG
        // baseline so a zero-completion row still has an anchor visible.
        drawLine(
            color = gridColor,
            start = Offset(labelW, 0f),
            end = Offset(labelW, size.height),
            strokeWidth = 1.dp.toPx(),
        )

        rows.forEachIndexed { i, row ->
            val rowTop = i * rowH + 4f
            val barY = rowTop + (rowH - barH) / 2f
            val barW = (row.completionPct.coerceIn(0.0, 100.0) / 100.0 * barTrackW)
                .toFloat()
                .coerceAtLeast(2f)

            drawName(
                measurer = measurer,
                text = row.fullName.truncate(MAX_NAME_CHARS),
                style = nameStyle,
                rightX = labelW - 6f,
                centerY = rowTop + rowH / 2f,
            )

            drawRoundRect(
                color = barColor,
                topLeft = Offset(labelW, barY),
                size = Size(barW, barH),
                cornerRadius = CornerRadius(3.dp.toPx()),
            )

            val pctText = "${row.completionPct.toInt()}%"
            val pctLayout = measurer.measure(text = pctText, style = pctStyle)
            drawText(
                textLayoutResult = pctLayout,
                topLeft = Offset(
                    x = labelW + barW + 4f,
                    y = rowTop + rowH / 2f - pctLayout.size.height / 2f,
                ),
            )
        }
    }
}

private fun DrawScope.drawName(
    measurer: TextMeasurer,
    text: String,
    style: TextStyle,
    rightX: Float,
    centerY: Float,
) {
    val layout: TextLayoutResult = measurer.measure(
        text = text,
        style = style.copy(textAlign = TextAlign.End),
    )
    drawText(
        textLayoutResult = layout,
        topLeft = Offset(
            x = rightX - layout.size.width,
            y = centerY - layout.size.height / 2f,
        ),
    )
}

private fun String.truncate(max: Int): String =
    if (length <= max) this else "${take(max - 1)}…"
