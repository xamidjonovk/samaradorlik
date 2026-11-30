package uz.hokimiyat.core.push.notify

import android.content.Context
import androidx.core.app.NotificationManagerCompat
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Parity with mobile/src/lib/push.ts `dismissAllTrayNotifications`. Called on
 * logout and on opening the in-app notifications screen so the system tray
 * doesn't show stale entries that no longer reflect the cache state.
 */
@Singleton
class PushTrayController @Inject constructor(
    @ApplicationContext private val context: Context,
) {

    fun dismissAll() {
        NotificationManagerCompat.from(context).cancelAll()
    }
}
