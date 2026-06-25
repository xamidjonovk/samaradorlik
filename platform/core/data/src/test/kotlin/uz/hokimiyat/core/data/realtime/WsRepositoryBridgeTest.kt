package uz.hokimiyat.core.data.realtime

import io.mockk.coEvery
import io.mockk.coVerify
import io.mockk.confirmVerified
import io.mockk.every
import io.mockk.mockk
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Test
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.data.repository.NotificationPage
import uz.hokimiyat.core.data.repository.NotificationRepository
import uz.hokimiyat.core.data.repository.TaskRepository
import uz.hokimiyat.core.datastore.tokens.TokenStore
import uz.hokimiyat.core.websocket.client.WebSocketClient
import uz.hokimiyat.core.websocket.event.WsEvent

/**
 * P10.2 — verify each WS topic dispatches to the right repository refresh.
 *
 * The bridge's behaviour is fully captured by which repo methods it calls in
 * response to each event, so the test mocks the repos and inspects calls.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class WsRepositoryBridgeTest {

    private val taskCreated = MutableSharedFlow<WsEvent>(extraBufferCapacity = 8)
    private val taskUpdated = MutableSharedFlow<WsEvent>(extraBufferCapacity = 8)
    private val taskStatusChanged = MutableSharedFlow<WsEvent>(extraBufferCapacity = 8)
    private val blockerCreated = MutableSharedFlow<WsEvent>(extraBufferCapacity = 8)
    private val blockerResolved = MutableSharedFlow<WsEvent>(extraBufferCapacity = 8)
    private val notificationCreated = MutableSharedFlow<WsEvent>(extraBufferCapacity = 8)

    private val webSocketClient: WebSocketClient = mockk(relaxed = true) {
        every { topic("task.created") } returns taskCreated
        every { topic("task.updated") } returns taskUpdated
        every { topic("task.status_changed") } returns taskStatusChanged
        every { topic("blocker.created") } returns blockerCreated
        every { topic("blocker.resolved") } returns blockerResolved
        every { topic("notification.created") } returns notificationCreated
    }

    private val taskRepository: TaskRepository = mockk(relaxed = true)
    private val notificationRepository: NotificationRepository = mockk(relaxed = true)
    private val tokenStore: TokenStore = mockk(relaxed = true) {
        coEvery { userId() } returns "u1"
    }

    private fun event(type: String, taskId: String? = null): WsEvent =
        WsEvent(
            type = type,
            data = if (taskId == null) JsonObject(emptyMap())
            else JsonObject(mapOf("task_id" to JsonPrimitive(taskId))),
        )

    @Test
    fun `task created refreshes the list only`() = runTest {
        val scope = TestScope(StandardTestDispatcher(testScheduler))
        val bridge = WsRepositoryBridge(
            webSocketClient, taskRepository, notificationRepository, tokenStore, scope,
        )
        bridge.start()
        testScheduler.runCurrent()

        taskCreated.emit(event("task.created"))
        testScheduler.runCurrent()

        coVerify(exactly = 1) { taskRepository.refresh() }
        coVerify(exactly = 0) { taskRepository.refreshOne(any()) }

        bridge.stopForTest()
    }

    @Test
    fun `task updated with id refreshes one and the list`() = runTest {
        val scope = TestScope(StandardTestDispatcher(testScheduler))
        val bridge = WsRepositoryBridge(
            webSocketClient, taskRepository, notificationRepository, tokenStore, scope,
        )
        bridge.start()
        testScheduler.runCurrent()

        taskUpdated.emit(event("task.updated", taskId = "t-1"))
        testScheduler.runCurrent()

        coVerify(exactly = 1) { taskRepository.refreshOne("t-1") }
        coVerify(exactly = 1) { taskRepository.refresh() }

        bridge.stopForTest()
    }

    @Test
    fun `task updated without id falls back to list refresh`() = runTest {
        val scope = TestScope(StandardTestDispatcher(testScheduler))
        val bridge = WsRepositoryBridge(
            webSocketClient, taskRepository, notificationRepository, tokenStore, scope,
        )
        bridge.start()
        testScheduler.runCurrent()

        taskUpdated.emit(event("task.updated"))
        testScheduler.runCurrent()

        coVerify(exactly = 0) { taskRepository.refreshOne(any()) }
        coVerify(exactly = 1) { taskRepository.refresh() }

        bridge.stopForTest()
    }

    @Test
    fun `status, blocker created, blocker resolved all refresh one and list`() = runTest {
        val scope = TestScope(StandardTestDispatcher(testScheduler))
        val bridge = WsRepositoryBridge(
            webSocketClient, taskRepository, notificationRepository, tokenStore, scope,
        )
        bridge.start()
        testScheduler.runCurrent()

        taskStatusChanged.emit(event("task.status_changed", taskId = "t-2"))
        blockerCreated.emit(event("blocker.created", taskId = "t-3"))
        blockerResolved.emit(event("blocker.resolved", taskId = "t-4"))
        testScheduler.runCurrent()

        coVerify(exactly = 1) { taskRepository.refreshOne("t-2") }
        coVerify(exactly = 1) { taskRepository.refreshOne("t-3") }
        coVerify(exactly = 1) { taskRepository.refreshOne("t-4") }
        coVerify(exactly = 3) { taskRepository.refresh() }

        bridge.stopForTest()
    }

    @Test
    fun `notification created loads first page when authenticated`() = runTest {
        val scope = TestScope(StandardTestDispatcher(testScheduler))
        val bridge = WsRepositoryBridge(
            webSocketClient, taskRepository, notificationRepository, tokenStore, scope,
        )
        coEvery { notificationRepository.loadPage(any(), any(), any()) } returns
            Result.Success(NotificationPage(items = emptyList(), total = 0, unread = 0, page = 1, pageSize = 20))

        bridge.start()
        testScheduler.runCurrent()

        notificationCreated.emit(event("notification.created"))
        testScheduler.runCurrent()

        coVerify(exactly = 1) { notificationRepository.loadPage(1, any(), any()) }

        bridge.stopForTest()
    }

    @Test
    fun `notification created is skipped when not authenticated`() = runTest {
        coEvery { tokenStore.userId() } returns null

        val scope = TestScope(StandardTestDispatcher(testScheduler))
        val bridge = WsRepositoryBridge(
            webSocketClient, taskRepository, notificationRepository, tokenStore, scope,
        )
        bridge.start()
        testScheduler.runCurrent()

        notificationCreated.emit(event("notification.created"))
        testScheduler.runCurrent()

        coVerify(exactly = 0) { notificationRepository.loadPage(any(), any(), any()) }
        confirmVerified(notificationRepository)

        bridge.stopForTest()
    }

    @Test
    fun `start is idempotent`() = runTest {
        val scope = TestScope(StandardTestDispatcher(testScheduler))
        val bridge = WsRepositoryBridge(
            webSocketClient, taskRepository, notificationRepository, tokenStore, scope,
        )
        bridge.start()
        bridge.start()
        bridge.start()
        testScheduler.runCurrent()

        taskCreated.emit(event("task.created"))
        testScheduler.runCurrent()

        // Single subscription — repeated start() must not amplify the call count.
        coVerify(exactly = 1) { taskRepository.refresh() }

        bridge.stopForTest()
    }
}
