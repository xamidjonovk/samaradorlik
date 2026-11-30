package uz.hokimiyat.feature.notifications.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Notifications
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * Reusable bell icon with unread badge. Drop into any screen's trailing
 * header slot to give the user a constant entry point to the inbox.
 *
 * The badge tracks [NotificationRepository.observeUnreadCount] via a
 * dedicated lightweight ViewModel — separate from the full inbox VM so
 * mounting the bell across many screens stays cheap. Hidden when the
 * count is zero to mirror mobile.
 */
@Composable
fun NotificationsBell(
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    viewModel: NotificationsBellViewModel = hiltViewModel(),
) {
    val unread by viewModel.unread.collectAsStateWithLifecycle()
    NotificationsBellContent(
        unread = unread,
        onClick = onClick,
        modifier = modifier,
    )
}

@Composable
internal fun NotificationsBellContent(
    unread: Int,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Box(modifier = modifier) {
        IconButton(onClick = onClick) {
            Icon(
                imageVector = Icons.Outlined.Notifications,
                contentDescription = stringResource(I18nR.string.notif_title),
            )
        }
        if (unread > 0) {
            val sem = HokimiyatColors.semantic
            Surface(
                color = sem.danger,
                contentColor = Color.White,
                shape = CircleShape,
                // Anchored to the top-right of the icon hit-target so the
                // badge doesn't increase the touch area or push neighbours.
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .offset(x = (-4).dp, y = 4.dp)
                    .size(if (unread > 9) BADGE_WIDE_DP.dp else BADGE_SQUARE_DP.dp),
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Text(
                        text = if (unread > 99) "99+" else unread.toString(),
                        style = MaterialTheme.typography.labelSmall,
                        fontWeight = biasedWeight(FontWeight.Bold),
                        modifier = Modifier.padding(horizontal = 4.dp),
                    )
                }
            }
        }
    }
}

private const val BADGE_SQUARE_DP = 16
private const val BADGE_WIDE_DP = 20
