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
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme
import uz.hokimiyat.feature.auth.ui.login.LoginRoute
import uz.hokimiyat.feature.auth.ui.setup2fa.Setup2faRoute
import uz.hokimiyat.feature.calendar.ui.CalendarRoute
import uz.hokimiyat.feature.notifications.ui.NotificationsRoute
import uz.hokimiyat.feature.tasks.ui.detail.TaskDetailRoute
import uz.hokimiyat.feature.tasks.ui.list.TaskListRoute
import uz.hokimiyat.feature.tasks.ui.new.TaskNewRoute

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
                    composable<Route.Login> {
                        LoginRoute(
                            onAuthenticated = {
                                navController.navigate(Route.Home) {
                                    popUpTo<Route.Login> { inclusive = true }
                                    launchSingleTop = true
                                }
                            },
                            onNeeds2faSetup = { token, expiresIn ->
                                navController.navigate(
                                    Route.Setup2fa(bootstrapToken = token, expiresInSeconds = expiresIn),
                                ) {
                                    popUpTo<Route.Login> { inclusive = true }
                                    launchSingleTop = true
                                }
                            },
                        )
                    }
                    composable<Route.Setup2fa> {
                        Setup2faRoute(
                            onAuthenticated = {
                                navController.navigate(Route.Home) {
                                    popUpTo(navController.graph.findStartDestination().id) {
                                        inclusive = true
                                    }
                                    launchSingleTop = true
                                }
                            },
                            onBackToLogin = {
                                navController.navigate(Route.Login) {
                                    popUpTo(navController.graph.findStartDestination().id) {
                                        inclusive = true
                                    }
                                    launchSingleTop = true
                                }
                            },
                        )
                    }
                    composable<Route.Home> { Placeholder("Home") }
                    composable<Route.Tasks> {
                        TaskListRoute(
                            onTaskClick = { id ->
                                navController.navigate(Route.TaskDetail(id = id))
                            },
                        )
                    }
                    composable<Route.TaskDetail> {
                        TaskDetailRoute(onBack = { navController.popBackStack() })
                    }
                    composable<Route.TaskNew> {
                        TaskNewRoute(
                            onBack = { navController.popBackStack() },
                            onTaskCreated = { id ->
                                navController.navigate(Route.TaskDetail(id = id)) {
                                    popUpTo<Route.TaskNew> { inclusive = true }
                                    launchSingleTop = true
                                }
                            },
                        )
                    }
                    composable<Route.Kanban> { Placeholder("Kanban") }
                    composable<Route.Calendar> {
                        CalendarRoute(
                            onTaskClick = { id ->
                                navController.navigate(Route.TaskDetail(id = id))
                            },
                        )
                    }
                    composable<Route.Dashboard> { Placeholder("Dashboard") }
                    composable<Route.Reports> { Placeholder("Reports") }
                    composable<Route.Notifications> {
                        NotificationsRoute(
                            onTaskClick = { id ->
                                navController.navigate(Route.TaskDetail(id = id))
                            },
                            onOpenReports = { navController.navigateTopLevel(Route.Reports) },
                            onOpenDashboard = { navController.navigateTopLevel(Route.Dashboard) },
                        )
                    }
                }

                FloatingTabBar(
                    destination = destination,
                    canCreateTask = canCreateTask(userRole),
                    onNavigate = { route -> navController.navigateTopLevel(route) },
                    modifier = Modifier.align(Alignment.BottomCenter),
                )

                FloatingNotificationsBell(
                    destination = destination,
                    onClick = { navController.navigateTopLevel(Route.Notifications) },
                    modifier = Modifier.align(Alignment.TopEnd),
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
