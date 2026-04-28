package uz.hokimiyat.feature.auth.domain

import javax.inject.Inject
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.datastore.tokens.TokenStore
import uz.hokimiyat.core.network.auth.RefreshCoordinator

/**
 * User-initiated refresh. Shares [RefreshCoordinator]'s single-flight gate
 * with [TokenAuthenticator], so a manual refresh during a 401-driven retry
 * collapses into a single network call instead of racing.
 */
class RefreshTokenUseCase @Inject constructor(
    private val refreshCoordinator: RefreshCoordinator,
    private val tokenStore: TokenStore,
) {
    suspend operator fun invoke(): Result<Unit> = resultOf {
        val staleToken = tokenStore.accessToken()
        refreshCoordinator.refreshOnce(staleToken)
            ?: error("refresh failed")
        Unit
    }
}
