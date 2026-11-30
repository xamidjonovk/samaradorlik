package uz.hokimiyat.platform.navigation

import androidx.compose.runtime.Composable
import uz.hokimiyat.feature.tasks.ui.list.TaskListRoute

/**
 * Home destination for the Tasks bottom-nav slot. Per the Voicely M1 design the
 * task list IS the landing screen — the former Dashboard/Task-List sub-tab pager
 * was removed and Dashboard now lives under [Route.Dashboard] (reached from the
 * More hub). This is a thin delegate to [TaskListRoute] kept so the NavHost entry
 * point name is stable.
 */
@Composable
fun TasksHomeRoute(
    onTaskClick: (taskId: String) -> Unit,
    onCreateTask: () -> Unit,
    canCreateTask: Boolean,
) {
    TaskListRoute(
        onTaskClick = onTaskClick,
        onCreateTask = onCreateTask,
        canCreateTask = canCreateTask,
    )
}
