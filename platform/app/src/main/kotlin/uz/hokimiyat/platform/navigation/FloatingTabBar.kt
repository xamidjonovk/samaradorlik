package uz.hokimiyat.platform.navigation

import androidx.annotation.StringRes
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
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
import androidx.compose.material.icons.outlined.CalendarMonth
import androidx.compose.material.icons.outlined.FormatListBulleted
import androidx.compose.material.icons.outlined.Lightbulb
import androidx.compose.material.icons.outlined.Mic
import androidx.compose.material.icons.outlined.MoreHoriz
import androidx.compose.material.icons.outlined.Notifications
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.scale
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavDestination
import androidx.navigation.NavDestination.Companion.hasRoute
import uz.hokimiyat.core.common.permission.Permissions
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.core.i18n.R
import uz.hokimiyat.feature.notifications.ui.NotificationsBellViewModel

// Bar surface is intentionally dark in both light and dark modes so the
// FAB + active pill keep the same visual weight regardless of theme. Uses
// fixed Palette swatches rather than colorScheme tokens.
private val SLATE_900 = Palette.Slate900
private val SLATE_300 = Palette.Slate300
private val INDIGO_500 = Palette.Indigo500
private val DANGER_500 = Palette.Rose500

private val TASK_CREATE_ROLES = setOf("super_admin", "rahbar", "bolim_boshlighi")

fun canCreateTask(role: String?): Boolean = role != null && role in TASK_CREATE_ROLES

private enum class Tab(
    val route: Route,
    @StringRes val labelRes: Int,
    val icon: ImageVector,
    // Permission key required to show this tab, or null when always visible.
    // Gates the nav dynamically against /me/permissions so an ungranted user
    // never sees the destination.
    val requiredPermission: String? = null,
) {
    Tasks(Route.Tasks, R.string.nav_tasks, Icons.Outlined.FormatListBulleted),
    Calendar(Route.Calendar, R.string.nav_calendar, Icons.Outlined.CalendarMonth),
    VirtualOffice(
        Route.VirtualOffice,
        R.string.nav_virtual_office,
        Icons.Outlined.Mic,
        requiredPermission = Permissions.VIRTUAL_OFFICE_VIEW,
    ),
    Initiative(
        Route.Initiative,
        R.string.nav_initiative,
        Icons.Outlined.Lightbulb,
        requiredPermission = Permissions.INITIATIVE_VIEW,
    ),
    Notifications(Route.Notifications, R.string.nav_notifications, Icons.Outlined.Notifications),
    More(Route.More, R.string.nav_more, Icons.Outlined.MoreHoriz),
}

private fun Tab.isVisible(permissions: Set<String>): Boolean =
    requiredPermission == null || requiredPermission in permissions

fun shouldShowFloatingTabBar(destination: NavDestination?): Boolean {
    if (destination == null) return false
    return when {
        destination.hasRoute<Route.Login>() -> false
        destination.hasRoute<Route.Setup2fa>() -> false
        destination.hasRoute<Route.TaskNew>() -> false
        destination.hasRoute<Route.TaskDetail>() -> false
        destination.hasRoute<Route.InitiativeCreate>() -> false
        destination.hasRoute<Route.InitiativeDetail>() -> false
        else -> true
    }
}

private fun Tab.isActive(destination: NavDestination?): Boolean = when (this) {
    Tab.Tasks -> destination?.hasRoute<Route.Tasks>() == true
    Tab.Calendar -> destination?.hasRoute<Route.Calendar>() == true
    Tab.VirtualOffice -> destination?.hasRoute<Route.VirtualOffice>() == true
    Tab.Initiative -> destination?.hasRoute<Route.Initiative>() == true
    Tab.Notifications -> destination?.hasRoute<Route.Notifications>() == true
    Tab.More -> destination?.hasRoute<Route.More>() == true
}

@Composable
fun FloatingTabBar(
    destination: NavDestination?,
    canCreateTask: Boolean,
    permissions: Set<String>,
    onNavigate: (Route) -> Unit,
    modifier: Modifier = Modifier,
) {
    if (!shouldShowFloatingTabBar(destination)) return

    val tabs = remember(permissions) { Tab.entries.filter { it.isVisible(permissions) } }
    val unread = rememberUnreadCount()

    // Outer Box hosts both the tab bar Surface and, when the role permits, a
    // bottom-right FAB that floats above the bar surface without overlapping it.
    // The Box itself handles the navigation-bar inset and the outer gutters so
    // neither child needs to repeat them.  The FAB is offset upward so its
    // bottom clears the bar's top edge by ~16 dp.
    //
    // Layout math (all relative to the Box bottom edge, upward = negative Y):
    //   bar bottom padding : 12 dp  (vertical outer padding)
    //   bar Surface height : 60 dp
    //   desired gap        : 16 dp
    //   FAB bottom pos     : 12 + 60 + 16 = 88 dp above Box bottom  →  offset(y = -88.dp)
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
                    .height(60.dp)
                    .padding(horizontal = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                tabs.forEach { tab ->
                    val badge = if (tab == Tab.Notifications) unread else 0
                    TabButton(
                        tab = tab,
                        active = tab.isActive(destination),
                        badge = badge,
                        onClick = { onNavigate(tab.route) },
                        modifier = Modifier.weight(1f),
                    )
                }
            }
        }
        // Virtual office creates tasks via voice/chat and has its own bottom-right
        // send controls — hide the global "+" there so it doesn't overlap them.
        val onVirtualOffice = destination?.hasRoute<Route.VirtualOffice>() == true
        if (canCreateTask && !onVirtualOffice) {
            CenterFab(
                onClick = { onNavigate(Route.TaskNew()) },
                modifier = Modifier
                    .align(Alignment.BottomEnd)
                    .offset(y = (-88).dp),
            )
        }
    }
}

@Composable
private fun rememberUnreadCount(): Int {
    // Tab bar is gated on past-auth via [shouldShowFloatingTabBar] — by the
    // time it composes the user has a session, so the bell VM resolves.
    val vm: NotificationsBellViewModel = hiltViewModel()
    return vm.unread.collectAsStateWithLifecycle().value
}

@Composable
private fun TabButton(
    tab: Tab,
    active: Boolean,
    badge: Int,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val label = stringResource(tab.labelRes)
    val interactionSource = remember { MutableInteractionSource() }
    val pressed by interactionSource.collectIsPressedAsState()

    val pressScale by animateFloatAsState(
        targetValue = if (pressed) 0.88f else 1f,
        animationSpec = spring(stiffness = Spring.StiffnessMediumLow),
        label = "tabPressScale",
    )
    val tint by animateColorAsState(
        targetValue = if (active) Color.White else SLATE_300,
        animationSpec = tween(durationMillis = 180),
        label = "tabTint",
    )
    val pillColor by animateColorAsState(
        targetValue = if (active) INDIGO_500 else Color.Transparent,
        animationSpec = tween(durationMillis = 220),
        label = "tabPill",
    )
    val pillSize by animateDpAsState(
        targetValue = if (active) 40.dp else 36.dp,
        animationSpec = spring(stiffness = Spring.StiffnessMedium),
        label = "tabPillSize",
    )

    Surface(
        onClick = onClick,
        shape = CircleShape,
        color = Color.Transparent,
        interactionSource = interactionSource,
        modifier = modifier
            .height(52.dp)
            .semantics {
                role = Role.Tab
                selected = active
            },
    ) {
        Box(
            modifier = Modifier.fillMaxWidth(),
            contentAlignment = Alignment.Center,
        ) {
            Surface(
                color = pillColor,
                shape = CircleShape,
                modifier = Modifier.size(pillSize),
            ) {}
            Box(
                modifier = Modifier.scale(pressScale),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = tab.icon,
                    contentDescription = label,
                    tint = tint,
                    modifier = Modifier.size(24.dp),
                )
                if (badge > 0) {
                    UnreadBadge(
                        count = badge,
                        modifier = Modifier
                            .align(Alignment.TopEnd)
                            .offset(x = 10.dp, y = (-8).dp),
                    )
                }
            }
        }
    }
}

@Composable
private fun UnreadBadge(count: Int, modifier: Modifier = Modifier) {
    val text = when {
        count > 99 -> "99+"
        else -> count.toString()
    }
    val wide = count > 9
    Surface(
        color = DANGER_500,
        contentColor = Color.White,
        shape = CircleShape,
        modifier = modifier.size(if (wide) 20.dp else 16.dp),
    ) {
        Box(contentAlignment = Alignment.Center) {
            Text(
                text = text,
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.Bold,
            )
        }
    }
}

@Composable
private fun CenterFab(
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val interactionSource = remember { MutableInteractionSource() }
    val pressed by interactionSource.collectIsPressedAsState()
    val scale by animateFloatAsState(
        targetValue = if (pressed) 0.9f else 1f,
        animationSpec = spring(stiffness = Spring.StiffnessMediumLow),
        label = "fabPressScale",
    )
    Surface(
        onClick = onClick,
        shape = CircleShape,
        color = INDIGO_500,
        shadowElevation = 8.dp,
        interactionSource = interactionSource,
        modifier = modifier
            .size(56.dp)
            .scale(scale)
            .semantics { role = Role.Button },
    ) {
        Box(contentAlignment = Alignment.Center) {
            Icon(
                imageVector = Icons.Outlined.Add,
                contentDescription = stringResource(R.string.nav_task_new),
                tint = Color.White,
                modifier = Modifier.size(28.dp),
            )
        }
    }
}

