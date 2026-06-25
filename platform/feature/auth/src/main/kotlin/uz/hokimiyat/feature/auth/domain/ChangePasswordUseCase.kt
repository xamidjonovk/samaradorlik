package uz.hokimiyat.feature.auth.domain

import javax.inject.Inject
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.data.repository.AuthRepository
import uz.hokimiyat.core.network.api.AuthUser

/**
 * Replaces an admin-issued temp password with a permanent one. The
 * `password_change_token` from `LoginOutcome.NeedsPasswordChange` authorizes
 * the call; success returns a real session and the repo persists tokens.
 */
class ChangePasswordUseCase @Inject constructor(
    private val authRepository: AuthRepository,
) {
    suspend operator fun invoke(
        passwordChangeToken: String,
        newPassword: String,
    ): Result<AuthUser> = authRepository.changePassword(passwordChangeToken, newPassword)
}
