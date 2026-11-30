package uz.hokimiyat.core.data.repository

import javax.inject.Inject
import javax.inject.Singleton
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.network.api.UserApi
import uz.hokimiyat.core.network.api.UserDto

/**
 * Network-only directory access. The task-create form is the first caller
 * (P4.4); a Room cache is intentionally deferred — assignee lists change
 * rarely but matter most when fresh, and the form holds a single hot
 * StateFlow snapshot for the duration of the screen.
 */
@Singleton
class UserRepository @Inject constructor(
    private val userApi: UserApi,
) {

    suspend fun listActive(): Result<List<UserDto>> = resultOf {
        userApi.list(isActive = true)
    }

    /**
     * projects-o9i1: assignee options filtered by the admin task-flow policy
     * (department-head scoping, level band, creator exclusion). Preferred over
     * [listActive] for the task-create picker.
     */
    suspend fun listAssignable(): Result<List<UserDto>> = resultOf {
        userApi.assignableUsers()
    }
}
