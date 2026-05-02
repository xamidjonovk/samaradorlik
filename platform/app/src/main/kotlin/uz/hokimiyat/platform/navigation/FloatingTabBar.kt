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
import androidx.compose.material.icons.outlined.Dashboard
import androidx.compose.material.icons.outlined.FormatListBulleted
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
) {
    Tasks(Route.Tasks, R.string.nav_tasks, Icons.Outlined.FormatListBulleted),
    Calendar(Route.Calendar, R.string.nav_calendar, Icons.Outlined.CalendarMonth),
    Notifications(Route.Notifications, R.string.nav_notifications, Icons.Outlined.Notifications),
    More(Route.More, R.string.nav_more, Icons.Outlined.MoreHoriz),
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
    Tab.Tasks -> destination?.hasRoute<Route.Tasks>() == true
    Tab.Calendar -> destination?.hasRoute<Route.Calendar>() == true
    Tab.Notifications -> destination?.hasRoute<Route.Notifications>() == true
    Tab.More -> destination?.hasRoute<Route.More>() == true
}

private fun isDashboardActive(destination: NavDestination?): Boolean =
    destination?.hasRoute<Route.Dashboard>() == true

@Composable
fun FloatingTabBar(
    destination: NavDestination?,
    canCreateTask: Boolean,
    onNavigate: (Route) -> Unit,
    modifier: Modifier = Modifier,
) {
    if (!shouldShowFloatingTabBar(destination)) return

    val left = listOf(Tab.Tasks, Tab.Calendar)
    val right = listOf(Tab.Notifications, Tab.More)

    val unread = rememberUnreadCount()

    // Outer Box does NOT clip — hosts the FAB on top so its arc isn't sliced
    // by the bar Surface's rounded corners. Top padding on the Surface leaves
    // a 22.dp halo for the FAB above the bar.
    Box(
        modifier = modifier
            .fillMaxWidth()
            .navigationBarsPadding()
            .padding(horizontal = 16.dp, vertical = 12.dp),
        contentAlignment = Alignment.TopCenter,
    ) {
        Surface(
            shape = RoundedCornerShape(28.dp),
            color = SLATE_900,
            tonalElevation = 0.dp,
            shadowElevation = 12.dp,
            modifier = Modifier
                .fillMaxWidth()
                .padding(top = 22.dp),
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(60.dp)
                    .padding(horizontal = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                left.forEach { tab ->
                    TabButton(
                        tab = tab,
                        active = tab.isActive(destination),
                        badge = 0,
                        onClick = { onNavigate(tab.route) },
                        modifier = Modifier.weight(1f),
                    )
                }
                Box(modifier = Modifier.weight(1f))
                right.forEach { tab ->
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
        CenterFab(
            canCreateTask = canCreateTask,
            activeDashboard = isDashboardActive(destination),
            onClick = {
                // Dual-purpose: creators jump to TaskNew, everyone else lands
                // on Dashboard.
                onNavigate(if (canCreateTask) Route.TaskNew() else Route.Dashboard)
            },
            modifier = Modifier.align(Alignment.TopCenter),
        )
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
    canCreateTask: Boolean,
    activeDashboard: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val labelRes = if (canCreateTask) R.string.nav_task_new else R.string.nav_dashboard
    val icon = if (canCreateTask) Icons.Outlined.Add else Icons.Outlined.Dashboard
    val interactionSource = remember { MutableInteractionSource() }
    val pressed by interactionSource.collectIsPressedAsState()
    val scale by animateFloatAsState(
        targetValue = if (pressed) 0.9f else 1f,
        animationSpec = spring(stiffness = Spring.StiffnessMediumLow),
        label = "fabPressScale",
    )
    val ringColor by animateColorAsState(
        targetValue = if (activeDashboard) Color.White else Color.Transparent,
        animationSpec = tween(durationMillis = 220),
        label = "fabRing",
    )
    Box(
        modifier = modifier,
        contentAlignment = Alignment.Center,
    ) {
        Surface(
            shape = CircleShape,
            color = ringColor,
            modifier = Modifier.size(64.dp),
        ) {}
        Surface(
            onClick = onClick,
            shape = CircleShape,
            color = INDIGO_500,
            shadowElevation = 8.dp,
            interactionSource = interactionSource,
            modifier = Modifier
                .size(56.dp)
                .scale(scale)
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

