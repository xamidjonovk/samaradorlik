package uz.hokimiyat.core.network.api

import com.google.common.truth.Truth.assertThat
import kotlinx.serialization.SerializationException
import org.junit.Test
import uz.hokimiyat.core.network.serialization.NetworkJson

/**
 * Backend `/v1/tasks` GET switched to a paginated envelope
 * (`{items, total, page, page_size}`). Pre-pagination clients decoded
 * `List<TaskDto>` and crashed with
 * `Unexpected JSON token … expected start of array`. Lock the new wire
 * shape so a regression to the bare-array decoder fails loudly here
 * instead of on device.
 */
class TaskListDtoTest {

    @Test
    fun `decodes server pagination envelope`() {
        val payload = """
            {
              "items": [
                {
                  "id": "00000000-0000-0000-0000-000000000001",
                  "title": "T1",
                  "type": "simple",
                  "priority": "medium",
                  "status": "assigned",
                  "creator_id": "u1",
                  "created_at": "2026-04-29T00:00:00Z",
                  "updated_at": "2026-04-29T00:00:00Z"
                }
              ],
              "total": 1,
              "page": 1,
              "page_size": 20
            }
        """.trimIndent()

        val dto = NetworkJson.decodeFromString(TaskListDto.serializer(), payload)

        assertThat(dto.items).hasSize(1)
        assertThat(dto.items.first().id).isEqualTo("00000000-0000-0000-0000-000000000001")
        assertThat(dto.total).isEqualTo(1)
        assertThat(dto.pageSize).isEqualTo(20)
    }

    @Test
    fun `tolerates omitted pagination metadata`() {
        // ignoreUnknownKeys + defaulted fields keeps the decoder forward-
        // compatible if the server adds/renames pagination metadata.
        val payload = """{"items": []}"""

        val dto = NetworkJson.decodeFromString(TaskListDto.serializer(), payload)

        assertThat(dto.items).isEmpty()
        assertThat(dto.total).isEqualTo(0)
    }

    @Test(expected = SerializationException::class)
    fun `legacy bare-array payload no longer decodes`() {
        val payload = "[]"
        NetworkJson.decodeFromString(TaskListDto.serializer(), payload)
    }
}
