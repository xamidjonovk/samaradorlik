package uz.hokimiyat.core.data.repository

import javax.inject.Inject
import javax.inject.Singleton
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.network.api.TelegramApi
import uz.hokimiyat.core.network.api.TelegramLinkInitDto
import uz.hokimiyat.core.network.api.TelegramLinkInitRequest
import uz.hokimiyat.core.network.api.TelegramLinkStatusDto

/**
 * Telegram account linking (samaradorlik-47k). Thin pass-through to the link
 * endpoints — the handshake itself is enforced server-side, so there is no
 * client-side state to reconcile beyond polling [status].
 */
@Singleton
class TelegramRepository @Inject constructor(
    private val telegramApi: TelegramApi,
) {

    suspend fun init(phone: String): Result<TelegramLinkInitDto> = resultOf {
        telegramApi.init(TelegramLinkInitRequest(phone = phone))
    }

    suspend fun status(): Result<TelegramLinkStatusDto> = resultOf {
        telegramApi.status()
    }
}
