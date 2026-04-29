package uz.hokimiyat.platform.di

import com.google.firebase.messaging.FirebaseMessaging
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton
import uz.hokimiyat.core.push.notify.PushConfig
import uz.hokimiyat.core.push.token.FcmTokenSink
import uz.hokimiyat.platform.R
import uz.hokimiyat.platform.push.PushRegistrar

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
    fun provideFirebaseMessaging(): FirebaseMessaging = FirebaseMessaging.getInstance()

    /**
     * Bridges core:push's [FcmTokenSink] (called from [HokimiyatMessagingService.onNewToken])
     * to [PushRegistrar]. Keeps core:push free of the network/datastore deps
     * that the registrar pulls in.
     */
    @Provides
    @Singleton
    fun provideFcmTokenSink(registrar: PushRegistrar): FcmTokenSink =
        FcmTokenSink { token -> registrar.onTokenRefreshed(token) }
}
