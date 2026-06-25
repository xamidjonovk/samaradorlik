package uz.hokimiyat.feature.auth.domain

import javax.inject.Inject
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.data.repository.AuthRepository
import uz.hokimiyat.core.network.api.AuthUser
import uz.hokimiyat.core.network.api.Setup2faChallenge

/**
 * Two-step 2FA bootstrap: [start] fetches the QR/secret challenge, [verify]
 * confirms the TOTP code and exchanges the bootstrap token for a real session.
 * Both calls authenticate via the bootstrap token returned from
 * [LoginUseCase] when the user has no TOTP factor on file yet.
 */
class Setup2faUseCase @Inject constructor(
    private val authRepository: AuthRepository,
) {
    suspend fun start(bootstrapToken: String): Result<Setup2faChallenge> =
        authRepository.setup2fa(bootstrapToken)

    suspend fun verify(bootstrapToken: String, totpCode: String): Result<AuthUser> =
        authRepository.verify2fa(bootstrapToken, totpCode)
}
