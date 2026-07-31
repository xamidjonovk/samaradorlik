package uz.hokimiyat.platform.navigation

import android.app.Activity
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalView
import androidx.core.view.WindowCompat
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavDestination
import androidx.navigation.NavDestination.Companion.hasRoute
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import kotlinx.coroutines.flow.MutableStateFlow
import uz.hokimiyat.core.common.permission.canManageVirtualOffice
import uz.hokimiyat.core.common.permission.canViewVirtualOffice
import uz.hokimiyat.core.common.permission.canViewInitiative
import uz.hokimiyat.core.common.permission.canCreateInitiative
import uz.hokimiyat.core.datastore.preferences.ThemeMode
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme
import uz.hokimiyat.feature.auth.ui.changepassword.ChangePasswordRoute
import uz.hokimiyat.feature.auth.ui.login.LoginRoute
import uz.hokimiyat.feature.auth.ui.setup2fa.Setup2faRoute
import uz.hokimiyat.feature.calendar.ui.CalendarRoute
import uz.hokimiyat.feature.dashboard.ui.DashboardRoute
import uz.hokimiyat.feature.kanban.ui.KanbanRoute
import uz.hokimiyat.feature.notifications.ui.NotificationsRoute
import uz.hokimiyat.feature.reports.ui.ReportsRoute
import uz.hokimiyat.feature.tasks.ui.detail.TaskDetailRoute
import uz.hokimiyat.feature.tasks.ui.create.TaskNewRoute
import uz.hokimiyat.feature.virtualoffice.ui.VirtualOfficeRoute
import uz.hokimiyat.feature.virtualoffice.ui.VoiceCaptureOverlay
import uz.hokimiyat.feature.virtualoffice.ui.VirtualOfficeViewModel
import uz.hokimiyat.feature.initiative.ui.list.InitiativeListRoute
import uz.hokimiyat.feature.initiative.ui.detail.InitiativeDetailRoute
import uz.hokimiyat.feature.initiative.ui.create.InitiativeCreateRoute
import uz.hokimiyat.core.network.api.AuthUser

@Composable
fun HokimiyatNavHost(
    startDestination: Route = Route.Login,
    userRole: String? = null,
    permissions: Set<String> = emptySet(),
    navController: NavHostController = rememberNavController(),
    pendingDeepLink: MutableStateFlow<Route?> = remember { MutableStateFlow(null) },
) {
    val settingsViewModel: SettingsViewModel = hiltViewModel()
    val themeMode by settingsViewModel.themeMode.collectAsStateWithLifecycle()
    val uiCustomization by settingsViewModel.uiCustomization.collectAsStateWithLifecycle()
    val darkTheme = when (themeMode) {
        ThemeMode.Light -> false
        ThemeMode.Dark -> true
        ThemeMode.System -> isSystemInDarkTheme()
    }

    // VirtualOfficeViewModel is hoisted to NavHost scope so the VoiceCaptureOverlay
    // is available from the center button on ANY tab — not just the VirtualOffice
    // destination. The same instance is forwarded into VirtualOfficeRoute below
    // so recording state is shared between the overlay and the full chat screen.
    //
    // BUG-3 fix: the NavHost no longer owns a RECORD_AUDIO permission launcher.
    // Permission is checked and requested exclusively inside CenterButton
    // (FloatingTabBar.kt), which calls voiceViewModel.startRecording() only after
    // the grant is confirmed. startRecording() is therefore never reached without
    // permission, and there is a single permission-check site.
    val voiceViewModel: VirtualOfficeViewModel = hiltViewModel()
    val voiceState by voiceViewModel.state.collectAsStateWithLifecycle()

    HokimiyatTheme(darkTheme = darkTheme, customization = uiCustomization) {
        Surface(modifier = Modifier.fillMaxSize()) {
            val backStackEntry by navController.currentBackStackEntryAsState()
            val destination = backStackEntry?.destination

            // Login paints a dark purple hero band edge-to-edge under the status
            // bar, so it opts out of the global status-bar inset padding and forces
            // light status-bar icons regardless of the app light/dark theme —
            // otherwise dark icons would vanish on the dark hero and the strip
            // above the hero would not match it.
            val isLogin = destination?.hasRoute<Route.Login>() == true
            ApplySystemBarsAppearance(lightStatusBarIcons = !darkTheme && !isLogin, darkTheme = darkTheme)

            ConsumeDeepLink(
                navController = navController,
                pendingDeepLink = pendingDeepLink,
                destination = destination,
            )

            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .then(
                        if (isLogin) Modifier
                        else Modifier.windowInsetsPadding(WindowInsets.statusBars),
                    ),
            ) {
                NavHost(
                    navController = navController,
                    startDestination = startDestination,
                ) {
                    composable<Route.Login> {
                        LoginRoute(
                            onAuthenticated = { user ->
                                navController.navigate(postAuthDestination(user)) {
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
                            onNeedsPasswordChange = { token, expiresIn ->
                                navController.navigate(
                                    Route.ChangePassword(
                                        passwordChangeToken = token,
                                        expiresInSeconds = expiresIn,
                                    ),
                                ) {
                                    popUpTo<Route.Login> { inclusive = true }
                                    launchSingleTop = true
                                }
                            },
                        )
                    }
                    composable<Route.Setup2fa> {
                        Setup2faRoute(
                            onAuthenticated = { user ->
                                navController.navigate(postAuthDestination(user)) {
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
                    composable<Route.ChangePassword> {
                        ChangePasswordRoute(
                            onAuthenticated = { user ->
                                navController.navigate(postAuthDestination(user)) {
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
                    composable<Route.Tasks> {
                        TasksHomeRoute(
                            onTaskClick = { id ->
                                navController.navigate(Route.TaskDetail(id = id))
                            },
                            onCreateTask = {
                                navController.navigate(Route.TaskNew())
                            },
                            // Task creation is now exclusively via the center nav button.
                            // Passing false here suppresses the task-list screen's own
                            // create FAB/button so it is never visible to any user.
                            canCreateTask = false,
                        )
                    }
                    composable<Route.Dashboard> {
                        // Dashboard moved out of the Tasks home pager into its own
                        // route, reached from the More hub. Renders as a sub-page
                        // (floating tab bar hidden via shouldShowFloatingTabBar).
                        DashboardRoute(
                            onTaskClick = { id ->
                                navController.navigate(Route.TaskDetail(id = id))
                            },
                        )
                    }
                    composable<Route.TaskDetail> {
                        TaskDetailRoute(
                            onBack = { navController.popBackStack() },
                            onCreateSubtask = { parentId ->
                                navController.navigate(Route.TaskNew(parentTaskId = parentId))
                            },
                        )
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
                    composable<Route.VirtualOffice> {
                        // Defend the destination directly: a deep link or stale
                        // back-stack entry could reach it even though the tab is
                        // hidden for ungranted users. Without `view`, bounce to
                        // Tasks instead of rendering the office.
                        //
                        // The shared voiceViewModel is passed in so the full chat
                        // screen and the nav-bar overlay share the same recording
                        // state — no duplicate MediaRecorder instances.
                        if (permissions.canViewVirtualOffice()) {
                            VirtualOfficeRoute(
                                canManage = permissions.canManageVirtualOffice(),
                                onBack = { navController.popBackStack() },
                                viewModel = voiceViewModel,
                            )
                        } else {
                            LaunchedEffect(Unit) {
                                navController.navigateTopLevel(Route.Tasks)
                            }
                        }
                    }
                    composable<Route.Initiative> {
                        // Guard directly: a deep link or stale back-stack entry
                        // could reach this even though the tab is hidden for
                        // ungranted users. Mirrors the VirtualOffice pattern.
                        if (permissions.canViewInitiative()) {
                            InitiativeListRoute(
                                onItemClick = { id ->
                                    navController.navigate(Route.InitiativeDetail(id = id))
                                },
                                onCreate = {
                                    navController.navigate(Route.InitiativeCreate)
                                },
                                // Server 403s RAHBAR on POST /initiative; hide the
                                // create FAB for them too (mirrors web + task 6i5).
                                canCreate = permissions.canCreateInitiative() &&
                                    userRole != "rahbar",
                            )
                        } else {
                            LaunchedEffect(Unit) {
                                navController.navigateTopLevel(Route.Tasks)
                            }
                        }
                    }
                    composable<Route.InitiativeDetail> {
                        InitiativeDetailRoute(
                            onBack = { navController.popBackStack() },
                        )
                    }
                    composable<Route.InitiativeCreate> {
                        InitiativeCreateRoute(
                            onBack = { navController.popBackStack() },
                            onCreated = { id ->
                                navController.navigate(Route.InitiativeDetail(id = id)) {
                                    popUpTo<Route.InitiativeCreate> { inclusive = true }
                                    launchSingleTop = true
                                }
                            },
                        )
                    }
                    composable<Route.More> {
                        MoreScreen(
                            modules = DynamicModules.empty(),
                            permissions = permissions,
                            onOpen = { route -> navController.navigateTopLevel(route) },
                            onEditProfile = { navController.navigate(Route.EditProfile) },
                            onSignOut = {
                                navController.navigate(Route.Login) {
                                    popUpTo(navController.graph.findStartDestination().id) {
                                        inclusive = true
                                    }
                                    launchSingleTop = true
                                }
                            },
                        )
                    }
                    composable<Route.Settings> {
                        SettingsScreen(
                            onBack = { navController.popBackStack() },
                            onLinkTelegram = { navController.navigate(Route.LinkTelegram) },
                        )
                    }
                    composable<Route.EditProfile> {
                        EditProfileScreen(
                            onBack = { navController.popBackStack() },
                        )
                    }
                    composable<Route.LinkTelegram> {
                        LinkTelegramScreen(
                            // Reached two ways: from Settings (back = pop) and
                            // as the post-auth gate, where the auth screen was
                            // popped and the back stack is empty — popping there
                            // would close the app, so fall through to Tasks
                            // (samaradorlik-qdt.2).
                            onBack = {
                                if (!navController.popBackStack()) {
                                    navController.navigate(Route.Tasks) {
                                        popUpTo<Route.LinkTelegram> { inclusive = true }
                                        launchSingleTop = true
                                    }
                                }
                            },
                        )
                    }
                }

                FloatingTabBar(
                    destination = destination,
                    canCreateTask = canCreateTask(userRole),
                    permissions = permissions,
                    onNavigate = { route -> navController.navigateTopLevel(route) },
                    // CenterButton owns the RECORD_AUDIO permission gate; it calls
                    // startRecording only after the grant is confirmed.
                    onStartVoiceRecording = voiceViewModel::startRecording,
                    modifier = Modifier.align(Alignment.BottomCenter),
                )

                // Voice-capture overlay — floats over the current screen from
                // any tab when the user long-presses the center button.
                // Driven by voiceState.voiceStage; renders nothing when Idle.
                VoiceCaptureOverlay(
                    state = voiceState,
                    onStopRecording = voiceViewModel::stopRecording,
                    onDismiss = voiceViewModel::dismissVoiceOverlay,
                )
            }
        }
    }
}

@Composable
private fun ApplySystemBarsAppearance(lightStatusBarIcons: Boolean, darkTheme: Boolean) {
    val view = LocalView.current
    if (view.isInEditMode) return
    SideEffect {
        val window = (view.context as? Activity)?.window ?: return@SideEffect
        val controller = WindowCompat.getInsetsController(window, view)
        // Status bar tracks the content beneath it (dark hero on login forces
        // light icons); nav bar keeps following the app theme.
        controller.isAppearanceLightStatusBars = lightStatusBarIcons
        controller.isAppearanceLightNavigationBars = !darkTheme
    }
}

private fun NavHostController.navigateTopLevel(route: Route) {
    navigate(route) {
        popUpTo(graph.findStartDestination().id) { saveState = true }
        launchSingleTop = true
        restoreState = true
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
        if (route.isTopLevel()) {
            navController.navigateTopLevel(route)
        } else {
            navController.navigate(route)
        }
    }
}

/**
 * Where to land once authentication succeeds (samaradorlik-qdt.2).
 *
 * An account with no Telegram binding is sent to the link screen first;
 * everyone else goes straight to the task list. Shared by all three auth
 * exits (login, 2FA setup, forced password change) so the gate cannot be
 * bypassed by taking a different route in. The screen itself is skippable —
 * this is a prompt, not a hard block.
 */
private fun postAuthDestination(user: AuthUser): Route =
    if (user.telegramLinked) Route.Tasks else Route.LinkTelegram

private fun NavDestination.isPastAuth(): Boolean =
    !hasRoute<Route.Login>() &&
        !hasRoute<Route.Setup2fa>() &&
        !hasRoute<Route.ChangePassword>()

private fun Route.isTopLevel(): Boolean = when (this) {
    Route.Tasks, Route.Dashboard, Route.Kanban, Route.Calendar,
    Route.Reports, Route.Notifications, Route.VirtualOffice,
    Route.Initiative, Route.More, Route.Settings -> true
    else -> false
}
