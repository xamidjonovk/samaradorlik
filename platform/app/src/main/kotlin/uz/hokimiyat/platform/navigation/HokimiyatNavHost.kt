package uz.hokimiyat.platform.navigation

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.navigation.NavDestination
import androidx.navigation.NavDestination.Companion.hasRoute
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import kotlinx.coroutines.flow.MutableStateFlow
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme
import uz.hokimiyat.feature.auth.ui.login.LoginRoute
import uz.hokimiyat.feature.auth.ui.setup2fa.Setup2faRoute
import uz.hokimiyat.feature.calendar.ui.CalendarRoute
import uz.hokimiyat.feature.dashboard.ui.DashboardRoute
import uz.hokimiyat.feature.kanban.ui.KanbanRoute
import uz.hokimiyat.feature.notifications.ui.NotificationsRoute
import uz.hokimiyat.feature.reports.ui.ReportsRoute
import uz.hokimiyat.feature.tasks.ui.detail.TaskDetailRoute
import uz.hokimiyat.feature.tasks.ui.list.TaskListRoute
import uz.hokimiyat.feature.tasks.ui.create.TaskNewRoute

@Composable
fun HokimiyatNavHost(
    startDestination: Route = Route.Login,
    userRole: String? = null,
    navController: NavHostController = rememberNavController(),
    pendingDeepLink: MutableStateFlow<Route?> = remember { MutableStateFlow(null) },
) {
    HokimiyatTheme {
        Surface(modifier = Modifier.fillMaxSize()) {
            val backStackEntry by navController.currentBackStackEntryAsState()
            val destination = backStackEntry?.destination

            ConsumeDeepLink(
                navController = navController,
                pendingDeepLink = pendingDeepLink,
                destination = destination,
            )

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
                    composable<Route.Kanban> {
                        KanbanRoute(
                            onTaskClick = { id ->
                                navController.navigate(Route.TaskDetail(id = id))
                            },
                        )
                    }
                    composable<Route.Calendar> {
                        CalendarRoute(
                            onTaskClick = { id ->
                                navController.navigate(Route.TaskDetail(id = id))
                            },
                        )
                    }
                    composable<Route.Dashboard> {
                        DashboardRoute(
                            onTaskClick = { id ->
                                navController.navigate(Route.TaskDetail(id = id))
                            },
                        )
                    }
                    composable<Route.Reports> { ReportsRoute() }
                    composable<Route.Notifications> {
                        NotificationsRoute(
                            onTaskClick = { id ->
                                navController.navigate(Route.TaskDetail(id = id))
                            },
                            onOpenReports = { navController.navigateTopLevel(Route.Reports) },
                            onOpenDashboard = { navController.navigateTopLevel(Route.Dashboard) },
                        )
                    }
                    composable<Route.More> {
                        MoreScreen(
                            modules = DynamicModules.empty(),
                            onOpen = { route -> navController.navigateTopLevel(route) },
                        )
                    }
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

/**
 * Pulls the next FCM-derived [Route] off [pendingDeepLink] and navigates once
 * the user is past the auth gate. The boot bridge only emits its
 * `authenticated` flag at startup, so we read the live nav destination instead
 * — anything past Login/Setup2fa counts as authenticated. Pre-auth taps stay
 * queued; consumed routes are cleared atomically so the same intent never
 * fires twice (e.g. across config changes).
 */
@Composable
private fun ConsumeDeepLink(
    navController: NavHostController,
    pendingDeepLink: MutableStateFlow<Route?>,
    destination: NavDestination?,
) {
    val pending by pendingDeepLink.collectAsState()
    val pastAuth = destination?.isPastAuth() == true
    LaunchedEffect(pending, pastAuth) {
        val route = pending ?: return@LaunchedEffect
        if (!pastAuth) return@LaunchedEffect
        if (!pendingDeepLink.compareAndSet(route, null)) return@LaunchedEffect
        // Top-level tabs use the same single-top + saved-state behaviour as the
        // floating tab bar so the back stack stays sane. TaskDetail (and any
        // other non-tab destination) is pushed on top of the current entry —
        // mirrors `router.push("/tasks/{id}")` on mobile.
        if (route.isTopLevel()) {
            navController.navigateTopLevel(route)
        } else {
            navController.navigate(route)
        }
    }
}

private fun NavDestination.isPastAuth(): Boolean =
    !hasRoute<Route.Login>() && !hasRoute<Route.Setup2fa>()

private fun Route.isTopLevel(): Boolean = when (this) {
    Route.Home, Route.Tasks, Route.Kanban, Route.Calendar,
    Route.Dashboard, Route.Reports, Route.Notifications, Route.More -> true
    else -> false
}
