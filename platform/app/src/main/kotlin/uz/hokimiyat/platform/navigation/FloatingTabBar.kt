package uz.hokimiyat.platform.navigation

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts.RequestPermission
import androidx.annotation.StringRes
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.combinedClickable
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
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.CalendarMonth
import androidx.compose.material.icons.outlined.FormatListBulleted
import androidx.compose.material.icons.outlined.Mic
import androidx.compose.material.icons.outlined.MoreHoriz
import androidx.compose.material.icons.outlined.Notifications
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.ripple
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavDestination
import androidx.navigation.NavDestination.Companion.hasRoute
import uz.hokimiyat.core.common.permission.canManageVirtualOffice
import uz.hokimiyat.core.designsystem.theme.LocalUiCustomization
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.core.designsystem.theme.TabBarShape
import uz.hokimiyat.core.designsystem.theme.VoicelyBrush
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.i18n.R
import uz.hokimiyat.feature.notifications.ui.NotificationsBellViewModel

// Voicely floating tab bar. The bar is intentionally dark in both light and
// dark modes so the FAB + active pill keep the same visual weight regardless
// of theme. Fixed Palette swatches, not colorScheme tokens.
//   bar    → rgba(26,23,48,.86) blur surface, 34dp radius, #2A2542 hairline
//   active → icon #B58BFF on a #7C5CFC→#9D6DFF pill; inactive icon #6A6390
private val BAR_SURFACE = Palette.DarkCard.copy(alpha = 0.92f) // #1A1730 @ ~.9
private val BAR_BORDER = Palette.DarkBorder                    // #2A2542
private val ICON_IDLE = Palette.DarkIconIdle                   // #6A6390
private val DANGER_500 = Palette.StatBlok                      // #FB7185

private val TASK_CREATE_ROLES = setOf("super_admin", "rahbar", "bolim_boshlighi")

fun canCreateTask(role: String?): Boolean = role != null && role in TASK_CREATE_ROLES

// Tab.VirtualOffice has been removed. Voice is now accessed via long-press on
// the center button. The four regular tabs are: Tasks, Calendar, Notifications,
// More. The center slot is not a Tab — it is rendered separately as CenterButton.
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

/**
 * Routes that must hide the floating tab bar.
 *
 * Rule: any destination the user reaches FROM MoreScreen (Kanban, Reports,
 * Settings, Initiative list, InitiativeDetail, EditProfile, VirtualOffice)
 * hides the bar so it does not overlap the screen's own back navigation.
 * Route.More ITSELF keeps the bar (it IS a tab destination).
 */
fun shouldShowFloatingTabBar(destination: NavDestination?): Boolean {
    if (destination == null) return false
    return when {
        destination.hasRoute<Route.Login>() -> false
        destination.hasRoute<Route.Setup2fa>() -> false
        destination.hasRoute<Route.TaskNew>() -> false
        destination.hasRoute<Route.TaskDetail>() -> false
        destination.hasRoute<Route.InitiativeCreate>() -> false
        destination.hasRoute<Route.InitiativeDetail>() -> false
        // More-reachable destinations — hide the tab bar while these are shown.
        destination.hasRoute<Route.Dashboard>() -> false
        destination.hasRoute<Route.Kanban>() -> false
        destination.hasRoute<Route.Reports>() -> false
        destination.hasRoute<Route.Settings>() -> false
        destination.hasRoute<Route.EditProfile>() -> false
        destination.hasRoute<Route.Initiative>() -> false
        destination.hasRoute<Route.VirtualOffice>() -> false
        else -> true
    }
}

private fun Tab.isActive(destination: NavDestination?): Boolean = when (this) {
    Tab.Tasks -> destination?.hasRoute<Route.Tasks>() == true
    Tab.Calendar -> destination?.hasRoute<Route.Calendar>() == true
    Tab.Notifications -> destination?.hasRoute<Route.Notifications>() == true
    Tab.More -> destination?.hasRoute<Route.More>() == true
}

/**
 * Floating tab bar.
 *
 * Layout has two configurations:
 *
 *  5-slot (center button present — `canCreateTask OR canManageVirtualOffice`):
 *    [Tasks] [Calendar] [CenterButton] [Notifications] [More]
 *
 *  4-slot (neither gate met — center slot absent):
 *    [Tasks] [Calendar] [Notifications] [More]
 *
 * The center button:
 *  - Tap → navigate to Route.TaskNew() (only if canCreateTask)
 *  - Long-press → start voice recording / request RECORD_AUDIO (only if
 *    canManageVirtualOffice; if only canCreateTask, long-press is no-op)
 *  - Long-press also triggers RECORD_AUDIO permission flow if not yet granted
 *
 * The old bottom-right CenterFab and Tab.VirtualOffice have been removed.
 * Task-list screen's own create FAB is also suppressed (canCreateTask = false
 * is passed down from TasksHomeRoute; the button is still in the layout tree
 * but will never be visible).
 */
@Composable
fun FloatingTabBar(
    destination: NavDestination?,
    canCreateTask: Boolean,
    permissions: Set<String>,
    onNavigate: (Route) -> Unit,
    onStartVoiceRecording: () -> Unit,
    modifier: Modifier = Modifier,
) {
    if (!shouldShowFloatingTabBar(destination)) return

    // All four regular tabs are always visible — no per-tab permission gate
    // after removing VirtualOffice tab. Memoized to avoid recomposition churn.
    val tabs = remember { Tab.entries.toList() }
    val unread = rememberUnreadCount()

    val canManageVoice = remember(permissions) { permissions.canManageVirtualOffice() }
    val showCenterButton = canCreateTask || canManageVoice

    Box(
        modifier = modifier
            .fillMaxWidth()
            .navigationBarsPadding()
            .padding(horizontal = 16.dp)
            // Top padding reserves the 24dp the center button is raised by, so
            // the raised FAB is never clipped by this Box or the screen edge.
            // Bottom keeps the original 12dp gap above the nav bar.
            .padding(top = CENTER_RAISE_DP + 12.dp, bottom = 12.dp),
        contentAlignment = Alignment.BottomCenter,
    ) {
        Surface(
            shape = TabBarShape,
            color = BAR_SURFACE,
            tonalElevation = 0.dp,
            shadowElevation = 14.dp,
            border = BorderStroke(1.dp, BAR_BORDER),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(66.dp)
                    .padding(horizontal = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                if (showCenterButton) {
                    // 5-slot layout: [Tasks] [Calendar] [center] [Notifications] [More]
                    // Split the four tabs around the center slot. The raised
                    // center button is NOT drawn here (it would be clipped by the
                    // Surface's rounded shape) — it is overlaid outside the
                    // Surface below. This empty weighted slot only reserves its
                    // horizontal space so the four tabs stay evenly split.
                    val leftTabs = listOf(Tab.Tasks, Tab.Calendar)
                    val rightTabs = listOf(Tab.Notifications, Tab.More)

                    leftTabs.forEach { tab ->
                        val badge = if (tab == Tab.Notifications) unread else 0
                        TabButton(
                            tab = tab,
                            active = tab.isActive(destination),
                            badge = badge,
                            onClick = { onNavigate(tab.route) },
                            modifier = Modifier.weight(1f),
                        )
                    }

                    Box(modifier = Modifier.weight(1f))

                    rightTabs.forEach { tab ->
                        val badge = if (tab == Tab.Notifications) unread else 0
                        TabButton(
                            tab = tab,
                            active = tab.isActive(destination),
                            badge = badge,
                            onClick = { onNavigate(tab.route) },
                            modifier = Modifier.weight(1f),
                        )
                    }
                } else {
                    // 4-slot layout: evenly spaced, no center gap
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
        }

        // Raised center button, overlaid OUTSIDE the clipped Surface so its top
        // half is never sliced. Horizontally centered over the bar (which lines
        // up with the empty center slot), vertically lifted CENTER_RAISE_DP above
        // the bar's vertical center.
        if (showCenterButton) {
            // The button (BottomCenter-aligned) has its center at
            // (boxBottom − BUTTON_SIZE/2). We want it at the bar's vertical
            // center (boxBottom − BAR_HEIGHT/2) raised CENTER_RAISE_DP more, so
            // shift up by (BAR_HEIGHT/2 − BUTTON_SIZE/2 + CENTER_RAISE_DP).
            val lift = BAR_HEIGHT_DP / 2 - CENTER_BUTTON_DP / 2 + CENTER_RAISE_DP
            Box(
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .offset(y = -lift),
                contentAlignment = Alignment.Center,
            ) {
                CenterButton(
                    canCreateTask = canCreateTask,
                    canManageVoice = canManageVoice,
                    onTap = { if (canCreateTask) onNavigate(Route.TaskNew()) },
                    onLongPress = if (canManageVoice) onStartVoiceRecording else null,
                )
            }
        }
    }
}

/** Tab bar Row height — the raised center button is centered against this. */
private val BAR_HEIGHT_DP = 66.dp
/** Center button diameter (see [CenterButton]'s size). */
private val CENTER_BUTTON_DP = 56.dp
/** How far the center button is raised above the tab bar's vertical center. */
private val CENTER_RAISE_DP = 24.dp

/**
 * Center slot button: raised indigo circle that sits inside the tab bar Row.
 *
 * Tap → navigate to TaskNew (only if [canCreateTask]; no-op for mic-only users).
 * Long-press → start voice recording (only if [canManageVoice]); requests
 *   RECORD_AUDIO via [rememberLauncherForActivityResult] if not yet granted.
 *
 * Icon:
 *  - [canCreateTask] (with or without voice) → [Icons.Outlined.Add]
 *  - [!canCreateTask && canManageVoice] (mic-only user) → [Icons.Outlined.Mic]
 *    so the button is not misleadingly labelled "Add" when tap does nothing.
 *
 * BUG-5 fix: previously always showed Add, making the button a visual lie for
 * users who only hold virtual_office:manage.
 */
@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun CenterButton(
    canCreateTask: Boolean,
    canManageVoice: Boolean,
    onTap: () -> Unit,
    onLongPress: (() -> Unit)?,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val interactionSource = remember { MutableInteractionSource() }
    val pressed by interactionSource.collectIsPressedAsState()
    val scale by animateFloatAsState(
        targetValue = if (pressed) 0.88f else 1f,
        animationSpec = spring(stiffness = Spring.StiffnessMediumLow),
        label = "centerBtnScale",
    )

    // RECORD_AUDIO permission launcher — used only when long-press fires and
    // the permission has not yet been granted. This is the single permission-
    // check site for audio recording (BUG-3 fix: NavHost no longer has one).
    val permissionLauncher = rememberLauncherForActivityResult(RequestPermission()) { granted ->
        if (granted) onLongPress?.invoke()
    }

    // BUG-5: mic-only users (canManageVoice but not canCreateTask) see Mic so
    // the icon communicates long-press intent rather than a dead Add tap.
    val icon = if (!canCreateTask && canManageVoice) Icons.Outlined.Mic else Icons.Outlined.Add
    val iconDescription = if (canCreateTask) {
        stringResource(R.string.nav_task_new)
    } else {
        stringResource(R.string.vo_start_recording)
    }

    // Shadow tint tracks the active accent so the glow matches the FAB gradient
    // (VoicelyBrush.accent()) instead of a fixed purple.
    val accentTint = LocalUiCustomization.current.accentSolidFor(isSystemInDarkTheme())

    Box(
        modifier = modifier
            .size(56.dp)
            .scale(scale)
            .shadow(
                elevation = 18.dp,
                shape = CircleShape,
                ambientColor = accentTint,
                spotColor = accentTint,
            )
            .clip(CircleShape)
            .background(VoicelyBrush.accent())
            .combinedClickable(
                interactionSource = interactionSource,
                indication = ripple(bounded = false),
                onClick = onTap,
                onLongClick = if (canManageVoice && onLongPress != null) {
                    {
                        val perm = Manifest.permission.RECORD_AUDIO
                        if (ContextCompat.checkSelfPermission(context, perm) ==
                            PackageManager.PERMISSION_GRANTED
                        ) {
                            onLongPress()
                        } else {
                            permissionLauncher.launch(perm)
                        }
                    }
                } else null,
            )
            .semantics { role = Role.Button },
        contentAlignment = Alignment.Center,
    ) {
        Icon(
            imageVector = icon,
            contentDescription = iconDescription,
            tint = Color.White,
            modifier = Modifier.size(30.dp),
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
    // Voicely bottom nav: active icon lifts to the user's chosen accent-light
    // tone (falls back to stock #B58BFF), inactive sits at idle #6A6390. No
    // filled pill — the design tints the icon only. Reading the live
    // customization here is what makes the Settings accent reach the tab bar.
    val dark = isSystemInDarkTheme()
    val activeTint = LocalUiCustomization.current.accentLightFor(dark)
    val tint by animateColorAsState(
        targetValue = if (active) activeTint else ICON_IDLE,
        animationSpec = tween(durationMillis = 180),
        label = "tabTint",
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
            Box(
                modifier = Modifier.scale(pressScale),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = tab.icon,
                    contentDescription = label,
                    tint = tint,
                    modifier = Modifier.size(26.dp),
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
                fontWeight = biasedWeight(FontWeight.Bold),
            )
        }
    }
}


