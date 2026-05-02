package uz.hokimiyat.core.data.repository

import io.mockk.coEvery
import io.mockk.coVerify
import io.mockk.coVerifyOrder
import io.mockk.mockk
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.Json
import org.junit.Test
import uz.hokimiyat.core.database.HokimiyatDatabase
import uz.hokimiyat.core.datastore.tokens.TokenStore
import uz.hokimiyat.core.network.api.AuthApi
import uz.hokimiyat.core.network.api.AuthSession
import uz.hokimiyat.core.network.api.AuthUser
import uz.hokimiyat.core.network.api.LoginRequest
import uz.hokimiyat.core.network.api.LoginResponse

/**
 * projects-l8er.1 — verifies Room is wiped on logout AND on user-switch login,
 * so feature observers (TaskList, Dashboard, ...) never emit a previous user's
 * rows under a new session token.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class AuthRepositoryTest {

    private val userA = AuthUser(
        id = "user-a",
        username = "a",
        email = "a@x.uz",
        fullName = "User A",
        role = "ijrochi",
        departmentId = null,
    )
    private val userB = userA.copy(id = "user-b", username = "b", email = "b@x.uz", fullName = "User B")

    @Test
    fun `logout wipes Room before clearing tokens`() = runTest {
        val authApi: AuthApi = mockk(relaxed = true)
        val tokenStore: TokenStore = mockk(relaxed = true)
        val notificationRepository: NotificationRepository = mockk(relaxed = true)
        val database: HokimiyatDatabase = mockk(relaxed = true)
        val repo = AuthRepository(
            authApi = authApi,
            tokenStore = tokenStore,
            json = Json,
            notificationRepository = notificationRepository,
            database = database,
            ioDispatcher = Dispatchers.Unconfined,
        )

        repo.logout()

        // Wipe must precede tokenStore.clear() so live observers emit empty
        // under the still-valid session — flipping the auth gate first lets
        // disposed screens ride out with stale rows still in Room.
        coVerifyOrder {
            database.clearAllTables()
            notificationRepository.clearSession()
            tokenStore.clear()
        }
    }

    @Test
    fun `login as different user wipes Room before persisting new session`() = runTest {
        val authApi: AuthApi = mockk()
        val tokenStore: TokenStore = mockk(relaxed = true)
        val notificationRepository: NotificationRepository = mockk(relaxed = true)
        val database: HokimiyatDatabase = mockk(relaxed = true)
        coEvery { authApi.login(any<LoginRequest>()) } returns
            LoginResponse.Tokens(accessToken = "at", refreshToken = "rt", user = userB)
        coEvery { tokenStore.userId() } returns userA.id

        val repo = AuthRepository(
            authApi = authApi,
            tokenStore = tokenStore,
            json = Json,
            notificationRepository = notificationRepository,
            database = database,
            ioDispatcher = Dispatchers.Unconfined,
        )

        repo.login(userB.username, "pw")

        coVerifyOrder {
            database.clearAllTables()
            notificationRepository.clearSession()
            tokenStore.setTokens("at", "rt")
            tokenStore.setUser(userB.id, any())
        }
    }

    @Test
    fun `login as same user does not wipe Room`() = runTest {
        val authApi: AuthApi = mockk()
        val tokenStore: TokenStore = mockk(relaxed = true)
        val notificationRepository: NotificationRepository = mockk(relaxed = true)
        val database: HokimiyatDatabase = mockk(relaxed = true)
        coEvery { authApi.login(any<LoginRequest>()) } returns
            LoginResponse.Tokens(accessToken = "at", refreshToken = "rt", user = userA)
        coEvery { tokenStore.userId() } returns userA.id

        val repo = AuthRepository(
            authApi = authApi,
            tokenStore = tokenStore,
            json = Json,
            notificationRepository = notificationRepository,
            database = database,
            ioDispatcher = Dispatchers.Unconfined,
        )

        repo.login(userA.username, "pw")

        coVerify(exactly = 0) { database.clearAllTables() }
    }

    @Test
    fun `verify2fa for different user wipes Room`() = runTest {
        val authApi: AuthApi = mockk()
        val tokenStore: TokenStore = mockk(relaxed = true)
        val notificationRepository: NotificationRepository = mockk(relaxed = true)
        val database: HokimiyatDatabase = mockk(relaxed = true)
        coEvery { authApi.verify2fa(any(), any()) } returns
            AuthSession(accessToken = "at", refreshToken = "rt", user = userB)
        coEvery { tokenStore.userId() } returns userA.id

        val repo = AuthRepository(
            authApi = authApi,
            tokenStore = tokenStore,
            json = Json,
            notificationRepository = notificationRepository,
            database = database,
            ioDispatcher = Dispatchers.Unconfined,
        )

        repo.verify2fa("bootstrap", "123456")

        coVerify { database.clearAllTables() }
    }

    @Test
    fun `cold start login (no previous user) does not wipe Room`() = runTest {
        val authApi: AuthApi = mockk()
        val tokenStore: TokenStore = mockk(relaxed = true)
        val notificationRepository: NotificationRepository = mockk(relaxed = true)
        val database: HokimiyatDatabase = mockk(relaxed = true)
        coEvery { authApi.login(any<LoginRequest>()) } returns
            LoginResponse.Tokens(accessToken = "at", refreshToken = "rt", user = userA)
        coEvery { tokenStore.userId() } returns null

        val repo = AuthRepository(
            authApi = authApi,
            tokenStore = tokenStore,
            json = Json,
            notificationRepository = notificationRepository,
            database = database,
            ioDispatcher = Dispatchers.Unconfined,
        )

        repo.login(userA.username, "pw")

        coVerify(exactly = 0) { database.clearAllTables() }
    }
}
