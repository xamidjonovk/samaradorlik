package uz.hokimiyat.core.data.repository

import app.cash.turbine.test
import com.google.common.truth.Truth.assertThat
import io.mockk.coEvery
import io.mockk.coVerify
import io.mockk.coVerifyOrder
import io.mockk.every
import io.mockk.mockk
import java.time.Instant
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.test.runTest
import org.junit.Test
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.database.dao.WorkConfigDao
import uz.hokimiyat.core.database.entity.WorkConfigEntity
import uz.hokimiyat.core.network.api.WorkConfigApi
import uz.hokimiyat.core.network.api.WorkConfigDto

/**
 * P11.1 — verify the repo follows the cache-then-network policy:
 *   1. Emits the current cache snapshot (null on cold start).
 *   2. Fetches from the API and persists into Room via [WorkConfigDao.upsert].
 *   3. Re-emits the post-write Room state so collectors see the fresh row.
 *
 * On a network failure the repo emits Result.Failure but never wipes the
 * cache — collectors keep the prior snapshot and the calendar grid stays
 * shaded against the last-good config.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class WorkConfigRepositoryTest {

    private val dto = WorkConfigDto(
        workStartHour = 8,
        workEndHour = 17,
        workDays = listOf(0, 1, 2, 3, 4),
        timezone = "Asia/Tashkent",
        updatedAt = "2026-04-28T12:00:00Z",
    )

    private val expectedEntity = WorkConfigEntity(
        workStartHour = 8,
        workEndHour = 17,
        workDays = listOf(0, 1, 2, 3, 4),
        timezone = "Asia/Tashkent",
        updatedAt = Instant.parse("2026-04-28T12:00:00Z"),
    )

    @Test
    fun `cold start fetches from network and writes to Room`() = runTest {
        val api: WorkConfigApi = mockk { coEvery { get(any()) } returns dto }
        val dao: WorkConfigDao = mockk(relaxed = true) {
            // Cold cache, then post-write room state.
            val state = MutableStateFlow<WorkConfigEntity?>(null)
            every { observe(any()) } returns state
            coEvery { upsert(any()) } answers {
                state.value = firstArg()
            }
        }
        val repo = WorkConfigRepository(api, dao)

        repo.observe().test {
            assertThat(awaitItem()).isEqualTo(Result.Success<WorkConfigEntity?>(null))
            assertThat(awaitItem()).isEqualTo(Result.Success<WorkConfigEntity?>(expectedEntity))
            cancelAndIgnoreRemainingEvents()
        }

        coVerifyOrder {
            dao.observe(any())
            api.get(any())
            dao.upsert(expectedEntity)
        }
    }

    @Test
    fun `warm cache still refreshes through the network`() = runTest {
        val cached = expectedEntity.copy(workEndHour = 16)
        val api: WorkConfigApi = mockk { coEvery { get(any()) } returns dto }
        val dao: WorkConfigDao = mockk(relaxed = true) {
            val state = MutableStateFlow<WorkConfigEntity?>(cached)
            every { observe(any()) } returns state
            coEvery { upsert(any()) } answers {
                state.value = firstArg()
            }
        }
        val repo = WorkConfigRepository(api, dao)

        repo.observe().test {
            assertThat(awaitItem()).isEqualTo(Result.Success<WorkConfigEntity?>(cached))
            assertThat(awaitItem()).isEqualTo(Result.Success<WorkConfigEntity?>(expectedEntity))
            cancelAndIgnoreRemainingEvents()
        }

        coVerify(exactly = 1) { api.get(any()) }
        coVerify(exactly = 1) { dao.upsert(expectedEntity) }
    }

    @Test
    fun `network failure surfaces Result Failure but keeps cached row streaming`() = runTest {
        val cached = expectedEntity
        val api: WorkConfigApi = mockk {
            coEvery { get(any()) } throws RuntimeException("boom")
        }
        val dao: WorkConfigDao = mockk(relaxed = true) {
            val state = MutableStateFlow<WorkConfigEntity?>(cached)
            every { observe(any()) } returns state
        }
        val repo = WorkConfigRepository(api, dao)

        repo.observe().test {
            assertThat(awaitItem()).isEqualTo(Result.Success<WorkConfigEntity?>(cached))
            val failure = awaitItem()
            assertThat(failure).isInstanceOf(Result.Failure::class.java)
            assertThat((failure as Result.Failure).error).isInstanceOf(AppError::class.java)
            // SWR keeps the live observer running but never replays the cached
            // row after a failure — the collector already received it as the
            // first emission. The next mutation would flow through unchanged
            // (covered by the SWR concurrency test below).
            cancelAndIgnoreRemainingEvents()
        }

        coVerify(exactly = 0) { dao.upsert(any()) }
    }

    @Test
    fun `concurrent DB mutation during fetch streams through immediately (SWR)`() = runTest {
        val cached = expectedEntity.copy(workEndHour = 16)
        val pushed = expectedEntity.copy(workEndHour = 19, timezone = "Asia/Tashkent")

        val state = MutableStateFlow<WorkConfigEntity?>(cached)
        // Block the fetch until we manually release it — that lets us drive
        // a Room mutation (simulating a WS-triggered upsert per P10.2) while
        // the network call is still in flight.
        val fetchGate = CompletableDeferred<Unit>()

        val api: WorkConfigApi = mockk {
            coEvery { get(any()) } coAnswers {
                fetchGate.await()
                dto
            }
        }
        val dao: WorkConfigDao = mockk(relaxed = true) {
            every { observe(any()) } returns state
            coEvery { upsert(any()) } answers {
                state.value = firstArg()
            }
        }
        val repo = WorkConfigRepository(api, dao)

        repo.observe().test {
            assertThat(awaitItem()).isEqualTo(Result.Success<WorkConfigEntity?>(cached))

            // Concurrent writer — e.g. WsRepositoryBridge persisting after a
            // task.* push. Must surface to the collector before the in-flight
            // fetch resolves.
            state.value = pushed
            assertThat(awaitItem()).isEqualTo(Result.Success<WorkConfigEntity?>(pushed))

            // Release the fetch — saveNetworkResult writes through and the
            // observer re-emits the post-fetch state.
            fetchGate.complete(Unit)
            assertThat(awaitItem()).isEqualTo(Result.Success<WorkConfigEntity?>(expectedEntity))

            cancelAndIgnoreRemainingEvents()
        }
    }

    @Test
    fun `refresh writes through to Room without going through observe`() = runTest {
        val api: WorkConfigApi = mockk { coEvery { get(any()) } returns dto }
        val dao: WorkConfigDao = mockk(relaxed = true)
        val repo = WorkConfigRepository(api, dao)

        val outcome = repo.refresh()

        assertThat(outcome).isInstanceOf(Result.Success::class.java)
        coVerify(exactly = 1) { api.get(any()) }
        coVerify(exactly = 1) { dao.upsert(expectedEntity) }
    }
}
