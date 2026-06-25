package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import retrofit2.http.GET

interface DepartmentApi {

    @GET("departments")
    suspend fun list(): List<DepartmentDto>
}

@Serializable
data class DepartmentDto(
    val id: String,
    val name: String,
    val code: String? = null,
    @SerialName("parent_id") val parentId: String? = null,
    @SerialName("head_id") val headId: String? = null,
)
