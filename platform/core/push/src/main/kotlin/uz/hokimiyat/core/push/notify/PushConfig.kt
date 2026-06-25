package uz.hokimiyat.core.push.notify

import androidx.annotation.DrawableRes

/**
 * Host-app-supplied resources core:push needs but does not own. The app module
 * binds an instance in its Hilt graph (mipmap launcher icon, etc) so this
 * module stays free of res references.
 */
data class PushConfig(
    @DrawableRes val smallIconResId: Int,
)
