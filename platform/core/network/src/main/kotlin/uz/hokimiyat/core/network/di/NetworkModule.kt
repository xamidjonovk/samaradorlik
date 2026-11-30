package uz.hokimiyat.core.network.di

import com.jakewharton.retrofit2.converter.kotlinx.serialization.asConverterFactory
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import java.util.concurrent.TimeUnit
import javax.inject.Singleton
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.create
import uz.hokimiyat.core.network.api.AuthApi
import uz.hokimiyat.core.network.api.DepartmentApi
import uz.hokimiyat.core.network.api.DeviceApi
import uz.hokimiyat.core.network.api.DistrictApi
import uz.hokimiyat.core.network.api.TelegramApi
import uz.hokimiyat.core.network.api.HolidayApi
import uz.hokimiyat.core.network.api.InitiativeApi
import uz.hokimiyat.core.network.api.KanbanViewApi
import uz.hokimiyat.core.network.api.NotificationApi
import uz.hokimiyat.core.network.api.PermissionsApi
import uz.hokimiyat.core.network.api.RefreshApi
import uz.hokimiyat.core.network.api.ReportApi
import uz.hokimiyat.core.network.api.TaskApi
import uz.hokimiyat.core.network.api.UserApi
import uz.hokimiyat.core.network.api.VirtualOfficeApi
import uz.hokimiyat.core.network.api.WorkConfigApi
import uz.hokimiyat.core.network.auth.AuthInterceptor
import uz.hokimiyat.core.network.auth.TokenAuthenticator
import uz.hokimiyat.core.network.config.NetworkConfig
import uz.hokimiyat.core.network.interceptor.AudioTimeoutInterceptor
import uz.hokimiyat.core.network.interceptor.HttpsRedirectInterceptor
import uz.hokimiyat.core.network.serialization.NetworkJson

@Module
@InstallIn(SingletonComponent::class)
object NetworkModule {

    @Provides
    @Singleton
    fun provideJson(): Json = NetworkJson

    @Provides
    @Singleton
    fun provideHttpLoggingInterceptor(config: NetworkConfig): HttpLoggingInterceptor =
        HttpLoggingInterceptor().apply {
            level = if (config.isDebug) {
                HttpLoggingInterceptor.Level.BODY
            } else {
                HttpLoggingInterceptor.Level.NONE
            }
            redactHeader("Authorization")
            redactHeader("Cookie")
        }

    @Provides
    @Singleton
    fun provideOkHttpClient(
        authInterceptor: AuthInterceptor,
        loggingInterceptor: HttpLoggingInterceptor,
        tokenAuthenticator: TokenAuthenticator,
    ): OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(30, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .writeTimeout(30, TimeUnit.SECONDS)
        .retryOnConnectionFailure(true)
        .addInterceptor(HttpsRedirectInterceptor)
        // AudioTimeoutInterceptor must run BEFORE the auth/logging interceptors
        // so the per-call timeout override applies to the full request lifecycle.
        // It is a no-op for requests without [AudioTimeoutTag], so it is safe
        // to add to the shared client without affecting any other endpoint.
        .addInterceptor(AudioTimeoutInterceptor)
        .addInterceptor(authInterceptor)
        .addInterceptor(loggingInterceptor)
        .authenticator(tokenAuthenticator)
        .build()

    @Provides
    @Singleton
    fun provideRetrofit(
        client: OkHttpClient,
        json: Json,
        config: NetworkConfig,
    ): Retrofit = Retrofit.Builder()
        .baseUrl(config.baseUrl.ensureTrailingSlash())
        .client(client)
        .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
        .build()

    @Provides
    @Singleton
    internal fun provideRefreshApi(retrofit: Retrofit): RefreshApi = retrofit.create()

    @Provides
    @Singleton
    fun provideTaskApi(retrofit: Retrofit): TaskApi = retrofit.create()

    @Provides
    @Singleton
    fun provideNotificationApi(retrofit: Retrofit): NotificationApi = retrofit.create()

    @Provides
    @Singleton
    fun provideDeviceApi(retrofit: Retrofit): DeviceApi = retrofit.create()

    @Provides
    @Singleton
    fun provideDepartmentApi(retrofit: Retrofit): DepartmentApi = retrofit.create()

    @Provides
    @Singleton
    fun provideAuthApi(retrofit: Retrofit): AuthApi = retrofit.create()

    @Provides
    @Singleton
    fun provideReportApi(retrofit: Retrofit): ReportApi = retrofit.create()

    @Provides
    @Singleton
    fun provideKanbanViewApi(retrofit: Retrofit): KanbanViewApi = retrofit.create()

    @Provides
    @Singleton
    fun provideUserApi(retrofit: Retrofit): UserApi = retrofit.create()

    @Provides
    @Singleton
    fun provideHolidayApi(retrofit: Retrofit): HolidayApi = retrofit.create()

    @Provides
    @Singleton
    fun provideWorkConfigApi(retrofit: Retrofit): WorkConfigApi = retrofit.create()

    @Provides
    @Singleton
    fun provideVirtualOfficeApi(retrofit: Retrofit): VirtualOfficeApi = retrofit.create()

    @Provides
    @Singleton
    fun provideDistrictApi(retrofit: Retrofit): DistrictApi = retrofit.create()

    @Provides
    @Singleton
    fun provideTelegramApi(retrofit: Retrofit): TelegramApi = retrofit.create()

    @Provides
    @Singleton
    fun providePermissionsApi(retrofit: Retrofit): PermissionsApi = retrofit.create()

    @Provides
    @Singleton
    fun provideInitiativeApi(retrofit: Retrofit): InitiativeApi = retrofit.create()

    private fun String.ensureTrailingSlash(): String =
        if (endsWith("/")) this else "$this/"
}
