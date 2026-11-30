package uz.hokimiyat.platform.navigation

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBars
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
import androidx.compose.material.icons.outlined.Lightbulb
import androidx.compose.material.icons.automirrored.outlined.Logout
import androidx.compose.material.icons.outlined.MoreVert
import androidx.compose.material.icons.outlined.Person
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material.icons.outlined.SpaceDashboard
import androidx.compose.material.icons.outlined.ViewKanban
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import uz.hokimiyat.core.common.permission.canViewInitiative
import uz.hokimiyat.core.network.api.AuthUser
import uz.hokimiyat.core.i18n.R as I18nR
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.theme.biasedWeight

/**
 * "More" hub. Profile header, then non-tab modules (Kanban, Reports, Settings)
 * plus optional admin items. Tab-reachable destinations (Dashboard, Tasks,
 * Calendar, Notifications) are intentionally excluded — they live in the
 * floating tab bar / center FAB.
 *
 * Sign-out lives in the top-right overflow menu.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MoreScreen(
    modules: DynamicModules,
    onOpen: (Route) -> Unit,
    onEditProfile: () -> Unit,
    onSignOut: () -> Unit,
    modifier: Modifier = Modifier,
    permissions: Set<String> = emptySet(),
    viewModel: MoreViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val sections = remember(modules, permissions) { buildSections(modules, permissions) }
    var menuOpen by remember { mutableStateOf(false) }
    var confirmOpen by remember { mutableStateOf(false) }

    Scaffold(
        modifier = modifier.fillMaxSize(),
        containerColor = MaterialTheme.colorScheme.background,
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        text = stringResource(I18nR.string.more_title),
                        fontWeight = biasedWeight(FontWeight.SemiBold),
                    )
                },
                actions = {
                    Box {
                        IconButton(onClick = { menuOpen = true }) {
                            Icon(
                                imageVector = Icons.Outlined.MoreVert,
                                contentDescription = stringResource(I18nR.string.more_menu),
                            )
                        }
                        DropdownMenu(
                            expanded = menuOpen,
                            onDismissRequest = { menuOpen = false },
                        ) {
                            DropdownMenuItem(
                                text = { Text(stringResource(I18nR.string.more_signout)) },
                                onClick = {
                                    menuOpen = false
                                    confirmOpen = true
                                },
                                leadingIcon = {
                                    Icon(
                                        imageVector = Icons.AutoMirrored.Outlined.Logout,
                                        contentDescription = null,
                                    )
                                },
                            )
                        }
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background,
                ),
                // Status bar inset is already consumed by the NavHost root, so
                // the bar should not re-pad the top.
                windowInsets = androidx.compose.foundation.layout.WindowInsets(0),
            )
        },
    ) { padding ->
        // Bottom padding clears the floating tab bar (120dp gutter, matching the
        // task list) PLUS the system nav-bar inset, so the last row is never
        // hidden behind the bar.
        val navBottom = WindowInsets.navigationBars
            .asPaddingValues()
            .calculateBottomPadding()
        LazyColumn(
            contentPadding = PaddingValues(
                start = 16.dp,
                end = 16.dp,
                top = 8.dp,
                bottom = 120.dp + navBottom,
            ),
            verticalArrangement = Arrangement.spacedBy(16.dp),
            modifier = Modifier
                .fillMaxSize()
                .padding(padding),
        ) {
            item { ProfileCard(user = state.user, onClick = onEditProfile) }

            sections.forEach { section ->
                item {
                    Text(
                        text = stringResource(section.titleRes),
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontWeight = biasedWeight(FontWeight.Medium),
                    )
                }
                items(section.items, key = { it.route.hashCode() }) { entry ->
                    MoreRow(entry = entry, onClick = { onOpen(entry.route) })
                }
            }
        }
    }

    if (confirmOpen) {
        AlertDialog(
            onDismissRequest = { confirmOpen = false },
            title = { Text(stringResource(I18nR.string.more_signout_title)) },
            text = { Text(stringResource(I18nR.string.more_signout_message)) },
            confirmButton = {
                TextButton(
                    onClick = {
                        confirmOpen = false
                        viewModel.signOut(onComplete = onSignOut)
                    },
                ) { Text(stringResource(I18nR.string.more_signout)) }
            },
            dismissButton = {
                TextButton(onClick = { confirmOpen = false }) {
                    Text(stringResource(I18nR.string.common_cancel))
                }
            },
        )
    }
}

@Composable
private fun ProfileCard(user: AuthUser?, onClick: () -> Unit) {
    Surface(
        onClick = onClick,
        shape = scaledRadius(20.dp),
        color = MaterialTheme.colorScheme.surface,
        tonalElevation = 1.dp,
        shadowElevation = 1.dp,
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Box(
                modifier = Modifier
                    .size(56.dp)
                    .clip(CircleShape)
                    .background(MaterialTheme.colorScheme.primaryContainer),
                contentAlignment = Alignment.Center,
            ) {
                val avatarUrl = user?.avatarUrl
                val initials = user?.fullName?.initials()
                when {
                    avatarUrl != null -> coil.compose.AsyncImage(
                        model = avatarUrl,
                        contentDescription = null,
                        contentScale = androidx.compose.ui.layout.ContentScale.Crop,
                        modifier = Modifier.size(56.dp).clip(CircleShape),
                    )
                    initials != null -> Text(
                        text = initials,
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = biasedWeight(FontWeight.SemiBold),
                        color = MaterialTheme.colorScheme.onPrimaryContainer,
                    )
                    else -> Icon(
                        imageVector = Icons.Outlined.Person,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.onPrimaryContainer,
                    )
                }
            }
            androidx.compose.foundation.layout.Column(
                modifier = Modifier.weight(1f),
                verticalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                Text(
                    text = user?.fullName ?: stringResource(I18nR.string.more_profile_unknown),
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = biasedWeight(FontWeight.SemiBold),
                )
                user?.let { u ->
                    Text(
                        text = "@${u.username} · ${u.email}",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                user?.role?.let {
                    Text(
                        text = stringResource(roleLabel(it)),
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.primary,
                        fontWeight = biasedWeight(FontWeight.Medium),
                    )
                }
            }
            Icon(
                imageVector = Icons.Outlined.ChevronRight,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun MoreRow(entry: MoreEntry, onClick: () -> Unit) {
    Surface(
        onClick = onClick,
        shape = scaledRadius(16.dp),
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
                fontWeight = biasedWeight(FontWeight.Medium),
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

private fun buildSections(
    modules: DynamicModules,
    permissions: Set<String>,
): List<MoreSection> {
    // Tab-reachable destinations (Dashboard, Tasks, Calendar, Notifications)
    // are excluded — they live in the floating tab bar / center FAB.
    // Initiative is also tab-reachable but surfaced here too on request;
    // gated on INITIATIVE_VIEW so ungranted users never see the row.
    val core = buildList {
        add(MoreEntry(I18nR.string.more_dashboard, Icons.Outlined.SpaceDashboard, Route.Dashboard))
        add(MoreEntry(I18nR.string.more_kanban, Icons.Outlined.ViewKanban, Route.Kanban))
        if (permissions.canViewInitiative()) {
            add(MoreEntry(I18nR.string.more_initiative, Icons.Outlined.Lightbulb, Route.Initiative))
        }
        add(MoreEntry(I18nR.string.more_reports, Icons.Outlined.BarChart, Route.Reports))
        add(MoreEntry(I18nR.string.more_settings, Icons.Outlined.Settings, Route.Settings))
    }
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
                    Route.Tasks,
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

private fun roleLabel(role: String): Int = when (role) {
    "super_admin" -> I18nR.string.role_super_admin
    "rahbar" -> I18nR.string.role_rahbar
    "bolim_boshlighi" -> I18nR.string.role_bolim_boshlighi
    "reviewer" -> I18nR.string.role_reviewer
    "xodim" -> I18nR.string.role_xodim
    "kuzatuvchi" -> I18nR.string.role_kuzatuvchi
    else -> I18nR.string.role_xodim
}

private fun String.initials(): String? {
    val parts = trim().split(Regex("\\s+")).filter { it.isNotBlank() }
    if (parts.isEmpty()) return null
    val first = parts.first().firstOrNull()?.uppercaseChar() ?: return null
    val second = parts.getOrNull(1)?.firstOrNull()?.uppercaseChar()
    return if (second != null) "$first$second" else "$first"
}
