package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import retrofit2.http.GET

/**
 * Read-only district reference (Toshkent viloyati tumanlar) used by the profile
 * address picker. Mirrors the web `GET /districts/` endpoint.
 */
interface DistrictApi {

    @GET("districts/")
    suspend fun list(): List<DistrictDto>
}

@Serializable
data class DistrictDto(
    val id: String,
    @SerialName("name_uz") val nameUz: String,
    @SerialName("name_ru") val nameRu: String? = null,
    @SerialName("name_en") val nameEn: String? = null,
    @SerialName("sort_order") val sortOrder: Int = 0,
)
