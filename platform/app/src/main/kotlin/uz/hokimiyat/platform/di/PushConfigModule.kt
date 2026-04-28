package uz.hokimiyat.platform.di

import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton
import uz.hokimiyat.core.push.notify.PushConfig
import uz.hokimiyat.core.push.token.FcmTokenSink
import uz.hokimiyat.platform.R

/**
 * Host-side config + bindings for core:push. The token sink is a no-op until
 * feature:auth (P3.x) wires up devicesApi.register/heartbeat.
 */
@Module
@InstallIn(SingletonComponent::class)
object PushConfigModule {

    @Provides
    @Singleton
    fun providePushConfig(): PushConfig = PushConfig(
        smallIconResId = R.mipmap.ic_launcher,
    )

    @Provides
    @Singleton
    fun provideFcmTokenSink(): FcmTokenSink = FcmTokenSink { /* no-op */ }
}
