package uz.hokimiyat.feature.auth.domain

import javax.inject.Inject
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.data.repository.AuthRepository
import uz.hokimiyat.core.data.repository.LoginOutcome

/**
 * Authenticates against `/auth/login`. The repository surfaces the
 * `setup_2fa_required` branch as [LoginOutcome.Needs2faSetup] so callers
 * never have to peek at the wire format.
 */
class LoginUseCase @Inject constructor(
    private val authRepository: AuthRepository,
) {
    suspend operator fun invoke(
        username: String,
        password: String,
        totpCode: String? = null,
    ): Result<LoginOutcome> = authRepository.login(username, password, totpCode)
}
