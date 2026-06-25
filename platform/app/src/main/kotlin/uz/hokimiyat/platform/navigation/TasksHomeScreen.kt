package uz.hokimiyat.platform.navigation

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.PrimaryTabRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.core.i18n.R
import uz.hokimiyat.feature.dashboard.ui.DashboardRoute
import uz.hokimiyat.feature.tasks.ui.list.TaskListRoute

/**
 * Two-tab host for the Tasks bottom-nav destination: Dashboard (default) +
 * Task List. Selected sub-tab persists across config changes via
 * `rememberSaveable` and across top-level nav switches via Compose
 * Navigation's `restoreState = true`. The Task List tab carries a count
 * badge of inbound tasks the user has not yet started (see
 * [TasksHomeViewModel]).
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TasksHomeRoute(
    onTaskClick: (taskId: String) -> Unit,
    onCreateTask: () -> Unit,
    canCreateTask: Boolean,
    viewModel: TasksHomeViewModel = hiltViewModel(),
) {
    val badge by viewModel.newTaskListBadge.collectAsStateWithLifecycle()
    var selectedIndex by rememberSaveable { mutableStateOf(0) }

    Column(modifier = Modifier.fillMaxSize()) {
        PrimaryTabRow(selectedTabIndex = selectedIndex) {
            Tab(
                selected = selectedIndex == 0,
                onClick = { selectedIndex = 0 },
                text = {
                    Text(
                        text = stringResource(R.string.nav_tasks_tab_dashboard),
                        fontWeight = if (selectedIndex == 0) FontWeight.SemiBold else FontWeight.Medium,
                    )
                },
            )
            Tab(
                selected = selectedIndex == 1,
                onClick = { selectedIndex = 1 },
                text = {
                    TabLabelWithBadge(
                        label = stringResource(R.string.nav_tasks_tab_list),
                        badge = badge,
                        active = selectedIndex == 1,
                    )
                },
            )
        }

        Box(modifier = Modifier.fillMaxSize()) {
            when (selectedIndex) {
                0 -> DashboardRoute(onTaskClick = onTaskClick)
                else -> TaskListRoute(
                    onTaskClick = onTaskClick,
                    onCreateTask = onCreateTask,
                    canCreateTask = canCreateTask,
                )
            }
        }
    }
}

@Composable
private fun TabLabelWithBadge(label: String, badge: Int, active: Boolean) {
    androidx.compose.foundation.layout.Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(6.dp),
    ) {
        Text(
            text = label,
            fontWeight = if (active) FontWeight.SemiBold else FontWeight.Medium,
        )
        if (badge > 0) {
            Surface(
                color = Palette.Rose500,
                contentColor = MaterialTheme.colorScheme.onPrimary,
                shape = CircleShape,
                modifier = Modifier.size(if (badge > 9) 22.dp else 18.dp),
            ) {
                Box(
                    contentAlignment = Alignment.Center,
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 4.dp),
                ) {
                    Text(
                        text = if (badge > 99) "99+" else badge.toString(),
                        style = MaterialTheme.typography.labelSmall,
                        fontWeight = FontWeight.Bold,
                    )
                }
            }
        }
    }
}
