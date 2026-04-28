package uz.hokimiyat.platform.navigation

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AdminPanelSettings
import androidx.compose.material.icons.outlined.BarChart
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.outlined.ChevronRight
import androidx.compose.material.icons.outlined.Dashboard
import androidx.compose.material.icons.outlined.ViewKanban
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * "More" hub. Always-visible items live in [staticItems]; module-gated items
 * (admin panel, manual messages) come from [DynamicModules] and only render
 * when the corresponding feature flag is enabled. Kept dumb / stateless so
 * a future Hilt-backed [MoreViewModel] can replace [DynamicModules.empty()].
 */
@Composable
fun MoreScreen(
    modules: DynamicModules,
    onOpen: (Route) -> Unit,
    modifier: Modifier = Modifier,
) {
    val sections = remember(modules) { buildSections(modules) }

    Surface(
        color = MaterialTheme.colorScheme.background,
        modifier = modifier.fillMaxSize(),
    ) {
        LazyColumn(
            contentPadding = PaddingValues(
                horizontal = 16.dp,
                vertical = 16.dp,
            ),
            verticalArrangement = Arrangement.spacedBy(20.dp),
            modifier = Modifier.fillMaxSize(),
        ) {
            item {
                Text(
                    text = stringResource(I18nR.string.more_title),
                    style = MaterialTheme.typography.headlineSmall,
                    fontWeight = FontWeight.SemiBold,
                )
            }
            sections.forEach { section ->
                item {
                    Text(
                        text = stringResource(section.titleRes),
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontWeight = FontWeight.Medium,
                    )
                }
                items(section.items, key = { it.route.hashCode() }) { entry ->
                    MoreRow(entry = entry, onClick = { onOpen(entry.route) })
                }
            }
        }
    }
}

@Composable
private fun MoreRow(entry: MoreEntry, onClick: () -> Unit) {
    Surface(
        onClick = onClick,
        shape = RoundedCornerShape(16.dp),
        color = MaterialTheme.colorScheme.surface,
        tonalElevation = 1.dp,
        shadowElevation = 1.dp,
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 14.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Box(
                modifier = Modifier
                    .size(40.dp)
                    .clip(CircleShape)
                    .background(MaterialTheme.colorScheme.primaryContainer),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = entry.icon,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.onPrimaryContainer,
                    modifier = Modifier.size(22.dp),
                )
            }
            Text(
                text = stringResource(entry.titleRes),
                style = MaterialTheme.typography.bodyLarge,
                fontWeight = FontWeight.Medium,
                modifier = Modifier.weight(1f),
            )
            Icon(
                imageVector = Icons.Outlined.ChevronRight,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.size(20.dp),
            )
        }
    }
}

private data class MoreEntry(
    val titleRes: Int,
    val icon: ImageVector,
    val route: Route,
)

private data class MoreSection(
    val titleRes: Int,
    val items: List<MoreEntry>,
)

/**
 * Module flags surfaced into the More hub. Wired up here as a plain data
 * class so future Hilt/DI plumbing can plug in without touching the screen.
 * `empty()` is the conservative default — only static items render.
 */
data class DynamicModules(
    val adminPanelEnabled: Boolean = false,
    val manualMessagesEnabled: Boolean = false,
) {
    companion object {
        fun empty(): DynamicModules = DynamicModules()
    }
}

private fun buildSections(modules: DynamicModules): List<MoreSection> {
    val core = listOf(
        MoreEntry(I18nR.string.more_dashboard, Icons.Outlined.Dashboard, Route.Dashboard),
        MoreEntry(I18nR.string.more_kanban, Icons.Outlined.ViewKanban, Route.Kanban),
        MoreEntry(I18nR.string.more_reports, Icons.Outlined.BarChart, Route.Reports),
    )
    val admin = buildList {
        if (modules.manualMessagesEnabled) {
            add(
                MoreEntry(
                    I18nR.string.more_messages,
                    Icons.Outlined.ChatBubbleOutline,
                    Route.Notifications,
                ),
            )
        }
        if (modules.adminPanelEnabled) {
            add(
                MoreEntry(
                    I18nR.string.more_admin_panel,
                    Icons.Outlined.AdminPanelSettings,
                    Route.Dashboard,
                ),
            )
        }
    }
    return buildList {
        add(MoreSection(I18nR.string.more_section_modules, core))
        if (admin.isNotEmpty()) {
            add(MoreSection(I18nR.string.more_section_admin, admin))
        }
    }
}
