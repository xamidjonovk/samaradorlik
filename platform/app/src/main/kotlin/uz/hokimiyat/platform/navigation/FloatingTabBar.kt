package uz.hokimiyat.platform.navigation

import androidx.annotation.StringRes
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.BarChart
import androidx.compose.material.icons.outlined.CalendarMonth
import androidx.compose.material.icons.outlined.Dashboard
import androidx.compose.material.icons.outlined.FormatListBulleted
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.navigation.NavDestination
import androidx.navigation.NavDestination.Companion.hasRoute
import uz.hokimiyat.platform.R

private val SLATE_900 = Color(0xFF0F172A)
private val SLATE_300 = Color(0xFFCBD5E1)
private val INDIGO_500 = Color(0xFF6366F1)

private val TASK_CREATE_ROLES = setOf("super_admin", "rahbar", "bolim_boshlighi")

fun canCreateTask(role: String?): Boolean = role != null && role in TASK_CREATE_ROLES

private enum class Tab(
    val route: Route,
    @StringRes val labelRes: Int,
    val icon: ImageVector,
) {
    Home(Route.Home, R.string.nav_home, Icons.Outlined.Home),
    Tasks(Route.Tasks, R.string.nav_tasks, Icons.Outlined.FormatListBulleted),
    Calendar(Route.Calendar, R.string.nav_calendar, Icons.Outlined.CalendarMonth),
    Dashboard(Route.Dashboard, R.string.nav_dashboard, Icons.Outlined.Dashboard),
}

fun shouldShowFloatingTabBar(destination: NavDestination?): Boolean {
    if (destination == null) return false
    return when {
        destination.hasRoute<Route.Login>() -> false
        destination.hasRoute<Route.Setup2fa>() -> false
        destination.hasRoute<Route.TaskNew>() -> false
        destination.hasRoute<Route.TaskDetail>() -> false
        else -> true
    }
}

private fun Tab.isActive(destination: NavDestination?): Boolean = when (this) {
    Tab.Home -> destination?.hasRoute<Route.Home>() == true
    Tab.Tasks -> destination?.hasRoute<Route.Tasks>() == true
    Tab.Calendar -> destination?.hasRoute<Route.Calendar>() == true
    Tab.Dashboard -> destination?.hasRoute<Route.Dashboard>() == true
}

@Composable
fun FloatingTabBar(
    destination: NavDestination?,
    canCreateTask: Boolean,
    onNavigate: (Route) -> Unit,
    modifier: Modifier = Modifier,
) {
    if (!shouldShowFloatingTabBar(destination)) return

    val left = listOf(Tab.Home, Tab.Tasks)
    val right = listOf(Tab.Calendar, Tab.Dashboard)

    Box(
        modifier = modifier
            .fillMaxWidth()
            .navigationBarsPadding()
            .padding(horizontal = 16.dp, vertical = 12.dp),
        contentAlignment = Alignment.BottomCenter,
    ) {
        Surface(
            shape = RoundedCornerShape(28.dp),
            color = SLATE_900,
            tonalElevation = 0.dp,
            shadowElevation = 12.dp,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(56.dp)
                    .padding(horizontal = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                left.forEach { tab ->
                    TabButton(
                        tab = tab,
                        active = tab.isActive(destination),
                        onClick = { onNavigate(tab.route) },
                        modifier = Modifier.weight(1f),
                    )
                }
                CenterFab(
                    canCreateTask = canCreateTask,
                    onClick = {
                        onNavigate(if (canCreateTask) Route.TaskNew else Route.Kanban)
                    },
                    modifier = Modifier.weight(1f),
                )
                right.forEach { tab ->
                    TabButton(
                        tab = tab,
                        active = tab.isActive(destination),
                        onClick = { onNavigate(tab.route) },
                        modifier = Modifier.weight(1f),
                    )
                }
            }
        }
    }
}

@Composable
private fun TabButton(
    tab: Tab,
    active: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val label = stringResource(tab.labelRes)
    Surface(
        onClick = onClick,
        enabled = !active,
        shape = RoundedCornerShape(22.dp),
        color = if (active) Color.White else Color.Transparent,
        modifier = modifier
            .height(44.dp)
            .semantics {
                role = Role.Tab
                selected = active
            },
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.CenterHorizontally),
        ) {
            Icon(
                imageVector = tab.icon,
                contentDescription = label,
                tint = if (active) SLATE_900 else SLATE_300,
                modifier = Modifier.size(22.dp),
            )
            if (active) {
                Text(
                    text = label,
                    style = MaterialTheme.typography.labelMedium,
                    color = SLATE_900,
                )
            }
        }
    }
}

@Composable
private fun CenterFab(
    canCreateTask: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val labelRes = if (canCreateTask) R.string.nav_task_new else R.string.nav_quick_action
    val icon = if (canCreateTask) Icons.Outlined.Add else Icons.Outlined.BarChart
    Box(
        modifier = modifier,
        contentAlignment = Alignment.Center,
    ) {
        Surface(
            onClick = onClick,
            shape = CircleShape,
            color = INDIGO_500,
            shadowElevation = 8.dp,
            modifier = Modifier
                .size(56.dp)
                .offset(y = (-20).dp)
                .semantics { role = Role.Button },
        ) {
            Box(contentAlignment = Alignment.Center) {
                Icon(
                    imageVector = icon,
                    contentDescription = stringResource(labelRes),
                    tint = Color.White,
                    modifier = Modifier.size(28.dp),
                )
            }
        }
    }
}
