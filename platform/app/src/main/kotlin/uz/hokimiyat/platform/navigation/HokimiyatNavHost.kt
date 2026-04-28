package uz.hokimiyat.platform.navigation

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.toRoute
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme

@Composable
fun HokimiyatNavHost(
    startDestination: Route = Route.Login,
    userRole: String? = null,
    navController: NavHostController = rememberNavController(),
) {
    HokimiyatTheme {
        Surface(modifier = Modifier.fillMaxSize()) {
            val backStackEntry by navController.currentBackStackEntryAsState()
            val destination = backStackEntry?.destination

            Box(modifier = Modifier.fillMaxSize()) {
                NavHost(
                    navController = navController,
                    startDestination = startDestination,
                ) {
                    composable<Route.Login> { Placeholder("Login") }
                    composable<Route.Setup2fa> { entry ->
                        val args = entry.toRoute<Route.Setup2fa>()
                        Placeholder("Setup 2FA · ${args.bootstrapToken.take(6)}…")
                    }
                    composable<Route.Home> { Placeholder("Home") }
                    composable<Route.Tasks> { Placeholder("Tasks") }
                    composable<Route.TaskDetail> { entry ->
                        val args = entry.toRoute<Route.TaskDetail>()
                        Placeholder("Task #${args.id}")
                    }
                    composable<Route.TaskNew> { Placeholder("New Task") }
                    composable<Route.Kanban> { Placeholder("Kanban") }
                    composable<Route.Calendar> { Placeholder("Calendar") }
                    composable<Route.Dashboard> { Placeholder("Dashboard") }
                    composable<Route.Reports> { Placeholder("Reports") }
                    composable<Route.Notifications> { Placeholder("Notifications") }
                }

                FloatingTabBar(
                    destination = destination,
                    canCreateTask = canCreateTask(userRole),
                    onNavigate = { route -> navController.navigateTopLevel(route) },
                    modifier = Modifier.align(Alignment.BottomCenter),
                )
            }
        }
    }
}

private fun NavHostController.navigateTopLevel(route: Route) {
    navigate(route) {
        popUpTo(graph.findStartDestination().id) { saveState = true }
        launchSingleTop = true
        restoreState = true
    }
}

@Composable
private fun Placeholder(label: String) {
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Text(text = label, style = MaterialTheme.typography.titleLarge)
    }
}
