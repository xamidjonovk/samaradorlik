package uz.hokimiyat.core.websocket.client

import com.google.common.truth.Truth.assertThat
import org.junit.Test

/**
 * Asserts the reconnect backoff curve from the P10.1 spec:
 *   1s → 2s → 4s → 8s → 16s → 30s (cap), saturates at 30s.
 */
class WebSocketBackoffTest {

    @Test
    fun `backoff doubles each retry until 30s cap`() {
        val sequence = generateSequence(WebSocketClient.INITIAL_RECONNECT_DELAY_MS) { prev ->
            WebSocketClient.nextBackoffMs(prev)
        }.take(8).toList()

        assertThat(sequence).containsExactly(
            1_000L, 2_000L, 4_000L, 8_000L, 16_000L, 30_000L, 30_000L, 30_000L,
        ).inOrder()
    }

    @Test
    fun `backoff saturates at MAX delay`() {
        assertThat(WebSocketClient.nextBackoffMs(20_000L)).isEqualTo(30_000L)
        assertThat(WebSocketClient.nextBackoffMs(30_000L)).isEqualTo(30_000L)
        assertThat(WebSocketClient.nextBackoffMs(45_000L)).isEqualTo(30_000L)
    }
}
