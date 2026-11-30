package uz.hokimiyat.core.websocket.client

import io.mockk.confirmVerified
import io.mockk.mockk
import io.mockk.verifyOrder
import io.mockk.verify
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.runTest
import org.junit.Test
import uz.hokimiyat.core.datastore.tokens.TokenStore

/**
 * P10.1 — verify the controller maps userIdFlow transitions to connect/disconnect:
 *   null    → no-op (initial value still triggers a disconnect since the spec says
 *             the controller must reconcile state on start; verified below)
 *   "u1"    → connect("u1")
 *   "u2"    → connect("u2")  (relogin under different account)
 *   null    → disconnect()
 */
@OptIn(ExperimentalCoroutinesApi::class)
class WsSessionControllerTest {

    private val userIdFlow = MutableStateFlow<String?>(null)
    private val tokenStore = object : TokenStore {
        override val accessTokenFlow: Flow<String?> = MutableStateFlow(null)
        override val userIdFlow: Flow<String?> get() = this@WsSessionControllerTest.userIdFlow
        override suspend fun accessToken(): String? = null
        override suspend fun refreshToken(): String? = null
        override suspend fun userId(): String? = userIdFlow.value
        override suspend fun userJson(): String? = null
        override suspend fun setTokens(accessToken: String, refreshToken: String) {}
        override suspend fun setUserId(userId: String) {}
        override suspend fun setUser(userId: String, userJson: String) {}
        override suspend fun clear() {}
    }

    @Test
    fun `connects on login, switches on relogin, disconnects on logout`() = runTest {
        val client = mockk<WebSocketClient>(relaxed = true)
        val scope = TestScope(StandardTestDispatcher(testScheduler))
        val controller = WsSessionController(tokenStore, client, scope)

        controller.start()
        testScheduler.runCurrent()
        // Initial null → tear-down call. Idempotent against an already-disconnected
        // client; harmless and required so a stale token clear is reconciled.
        verify(exactly = 1) { client.disconnect() }

        userIdFlow.value = "u1"
        testScheduler.runCurrent()
        verify(exactly = 1) { client.connect("u1") }

        userIdFlow.value = "u2"
        testScheduler.runCurrent()
        verify(exactly = 1) { client.connect("u2") }

        userIdFlow.value = null
        testScheduler.runCurrent()
        verify(exactly = 2) { client.disconnect() }

        verifyOrder {
            client.disconnect()
            client.connect("u1")
            client.connect("u2")
            client.disconnect()
        }
        confirmVerified(client)

        controller.stopForTest()
    }

    @Test
    fun `start is idempotent`() = runTest {
        val client = mockk<WebSocketClient>(relaxed = true)
        val scope = TestScope(StandardTestDispatcher(testScheduler))
        val controller = WsSessionController(tokenStore, client, scope)

        controller.start()
        controller.start()
        controller.start()
        testScheduler.runCurrent()

        userIdFlow.value = "u1"
        testScheduler.runCurrent()

        // Each event should fire exactly once despite multiple start() calls.
        verify(exactly = 1) { client.connect("u1") }

        controller.stopForTest()
    }
}
