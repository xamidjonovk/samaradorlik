package uz.hokimiyat.platform.navigation

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.navigation.NavDestination
import androidx.navigation.NavDestination.Companion.hasRoute
import uz.hokimiyat.feature.notifications.ui.NotificationsBell

/**
 * Top-right global entry to the inbox. Mirrors mobile's stack-header bell —
 * always-visible across the main app shell except for screens that already
 * own the notifications surface (the inbox itself, the auth gate where the
 * user has no session, and the modal/back-stack screens that already crowd
 * the top edge).
 */
@Composable
fun FloatingNotificationsBell(
    destination: NavDestination?,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    if (!shouldShowNotificationsBell(destination)) return

    Box(
        modifier = modifier
            .statusBarsPadding()
            .padding(end = 12.dp, top = 8.dp),
    ) {
        // Wrap in a tonal surface so the bell stays legible over varied
        // screen backgrounds (white list, dark dashboard, calendar header).
        Surface(
            shape = CircleShape,
            tonalElevation = 2.dp,
            shadowElevation = 4.dp,
        ) {
            NotificationsBell(onClick = onClick)
        }
    }
}

private fun shouldShowNotificationsBell(destination: NavDestination?): Boolean {
    if (destination == null) return false
    return when {
        destination.hasRoute<Route.Login>() -> false
        destination.hasRoute<Route.Setup2fa>() -> false
        destination.hasRoute<Route.Notifications>() -> false
        // Detail/new screens carry their own TopAppBar with a back button —
        // overlapping the floating bell looks busy and there's no horizontal
        // room for the badge above the title.
        destination.hasRoute<Route.TaskNew>() -> false
        destination.hasRoute<Route.TaskDetail>() -> false
        else -> true
    }
}
