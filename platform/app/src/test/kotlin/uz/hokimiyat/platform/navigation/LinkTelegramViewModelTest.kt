package uz.hokimiyat.platform.navigation

import com.google.common.truth.Truth.assertThat
import io.mockk.coEvery
import io.mockk.mockk
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Before
import org.junit.Test
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.data.repository.TelegramRepository
import uz.hokimiyat.core.network.api.TelegramLinkInitDto
import uz.hokimiyat.core.network.api.TelegramLinkStatusDto

/**
 * samaradorlik-47k.5 (TG-5) — phone masking/normalization and the
 * init → deeplink → linked state transitions of the mobile link screen.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class LinkTelegramViewModelTest {

    private val repo: TelegramRepository = mockk()

    @Before
    fun setup() {
        Dispatchers.setMain(UnconfinedTestDispatcher())
    }

    @After
    fun teardown() {
        Dispatchers.resetMain()
    }

    private fun unlinked() = TelegramLinkStatusDto(status = null, linked = false)

    @Test
    fun `formatUzPhone masks progressively`() {
        assertThat(formatUzPhone("")).isEqualTo("+998 ")
        assertThat(formatUzPhone("90")).isEqualTo("+998 90")
        assertThat(formatUzPhone("901234567")).isEqualTo("+998 90 123 45 67")
    }

    @Test
    fun `onPhoneChange keeps digits and strips country code`() = runTest {
        coEvery { repo.status() } returns Result.Success(unlinked())
        val vm = LinkTelegramViewModel(repo)

        // A pasted full number must not double the 998 prefix.
        vm.onPhoneChange("+998 90 123 45 67")
        assertThat(vm.state.value.phoneDigits).isEqualTo("901234567")
        assertThat(vm.state.value.phoneComplete).isTrue()
    }

    @Test
    fun `onPhoneChange caps at nine digits`() = runTest {
        coEvery { repo.status() } returns Result.Success(unlinked())
        val vm = LinkTelegramViewModel(repo)

        vm.onPhoneChange("9012345678901")
        assertThat(vm.state.value.phoneDigits).isEqualTo("901234567")
    }

    @Test
    fun `submit is a no-op until the phone is complete`() = runTest {
        coEvery { repo.status() } returns Result.Success(unlinked())
        val vm = LinkTelegramViewModel(repo)

        vm.onPhoneChange("9012")
        vm.submit()

        assertThat(vm.state.value.deeplink).isNull()
    }

    @Test
    fun `submit stores the deeplink and goes pending`() = runTest {
        coEvery { repo.status() } returns Result.Success(unlinked())
        coEvery { repo.init(any()) } returns Result.Success(
            TelegramLinkInitDto(
                deeplink = "https://t.me/test_bot?start=tok123",
                token = "tok123",
                expiresAt = "2026-07-29T10:00:00Z",
            ),
        )
        val vm = LinkTelegramViewModel(repo)

        vm.onPhoneChange("901234567")
        vm.submit()

        assertThat(vm.state.value.deeplink).isEqualTo("https://t.me/test_bot?start=tok123")
        assertThat(vm.state.value.status).isEqualTo("pending")
        assertThat(vm.state.value.submitting).isFalse()
    }

    @Test
    fun `submit surfaces the error and keeps the form`() = runTest {
        coEvery { repo.status() } returns Result.Success(unlinked())
        coEvery { repo.init(any()) } returns Result.Failure(
            AppError.Network(message = "no network"),
        )
        val vm = LinkTelegramViewModel(repo)

        vm.onPhoneChange("901234567")
        vm.submit()

        assertThat(vm.state.value.deeplink).isNull()
        assertThat(vm.state.value.error).isEqualTo("no network")
        assertThat(vm.state.value.submitting).isFalse()
    }

    @Test
    fun `an already-linked account renders the linked state on load`() = runTest {
        coEvery { repo.status() } returns Result.Success(
            TelegramLinkStatusDto(status = "linked", linked = true, phone = "+998901234567"),
        )
        val vm = LinkTelegramViewModel(repo)

        assertThat(vm.state.value.linked).isTrue()
        assertThat(vm.state.value.linkedPhone).isEqualTo("+998901234567")
        assertThat(vm.state.value.loading).isFalse()
    }

    @Test
    fun `relink clears the linked state back to the form`() = runTest {
        coEvery { repo.status() } returns Result.Success(
            TelegramLinkStatusDto(status = "linked", linked = true, phone = "+998901234567"),
        )
        val vm = LinkTelegramViewModel(repo)
        vm.relink()

        assertThat(vm.state.value.linked).isFalse()
        assertThat(vm.state.value.deeplink).isNull()
    }

    @Test
    fun `a failed initial status read still leaves the form usable`() = runTest {
        coEvery { repo.status() } returns Result.Failure(AppError.Network(message = "down"))
        val vm = LinkTelegramViewModel(repo)

        assertThat(vm.state.value.loading).isFalse()
        assertThat(vm.state.value.linked).isFalse()
    }

    @Test
    fun `reset returns to the phone form`() = runTest {
        coEvery { repo.status() } returns Result.Success(unlinked())
        coEvery { repo.init(any()) } returns Result.Success(
            TelegramLinkInitDto(deeplink = "https://t.me/b?start=t", token = "t", expiresAt = "x"),
        )
        val vm = LinkTelegramViewModel(repo)

        vm.onPhoneChange("901234567")
        vm.submit()
        vm.reset()

        assertThat(vm.state.value.deeplink).isNull()
        assertThat(vm.state.value.status).isNull()
    }
}
