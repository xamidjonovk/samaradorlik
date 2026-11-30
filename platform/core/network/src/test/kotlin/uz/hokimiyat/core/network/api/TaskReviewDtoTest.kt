package uz.hokimiyat.core.network.api

import com.google.common.truth.Truth.assertThat
import org.junit.Test
import uz.hokimiyat.core.network.serialization.NetworkJson

/**
 * samaradorlik-hpj — the review-wizard wire contract.
 *
 * The `EffortRange` values are the human-facing labels themselves (`"<1h"`,
 * `"2-3 days"`, `">1 week"`), not slugs. Anything that "tidies" them into
 * `lt_1h` / `two_to_three_days` silently breaks the endpoint with a 422, so
 * lock the literals here rather than discovering it on device. Also pins the
 * `explicitNulls = false` behaviour the backend validator depends on.
 */
class TaskReviewDtoTest {

    @Test
    fun `encodes estimate wire literals verbatim`() {
        val body = TaskReviewSubmitBody(
            estimate = "2-3 days",
            priorityAck = true,
            deadlineAck = true,
        )

        val json = NetworkJson.encodeToString(TaskReviewSubmitBody.serializer(), body)

        assertThat(json).contains("\"estimate\":\"2-3 days\"")
        assertThat(json).contains("\"priority_ack\":true")
        assertThat(json).contains("\"deadline_ack\":true")
    }

    @Test
    fun `omits optional deadline fields when unset`() {
        // explicitNulls = false — the backend's _deadline_branch validator
        // treats an absent requested_deadline as "no change requested".
        val body = TaskReviewSubmitBody(estimate = "<1h", priorityAck = true)

        val json = NetworkJson.encodeToString(TaskReviewSubmitBody.serializer(), body)

        assertThat(json).contains("\"estimate\":\"<1h\"")
        assertThat(json).doesNotContain("requested_deadline")
        assertThat(json).doesNotContain("deadline_reason")
    }

    @Test
    fun `encodes a deadline-change request with its reason`() {
        val body = TaskReviewSubmitBody(
            estimate = ">1 week",
            priorityAck = true,
            deadlineAck = false,
            requestedDeadline = "2026-08-20T09:00:00Z",
            deadlineReason = "Qo'shimcha vaqt kerak",
        )

        val json = NetworkJson.encodeToString(TaskReviewSubmitBody.serializer(), body)

        assertThat(json).contains("\"estimate\":\">1 week\"")
        assertThat(json).contains("\"requested_deadline\":\"2026-08-20T09:00:00Z\"")
        assertThat(json).contains("\"deadline_reason\":\"Qo'shimcha vaqt kerak\"")
        // deadline_ack is omitted because it equals the declared default —
        // harmless here, since the backend also defaults it to false, which is
        // exactly the value a change-request must carry.
        assertThat(json).doesNotContain("\"deadline_ack\":true")
    }

    @Test
    fun `decodes the review response including the impossible-plan flag`() {
        val payload = """
            {
              "task_id": "00000000-0000-0000-0000-000000000001",
              "user_id": "00000000-0000-0000-0000-000000000002",
              "effort_estimate": "1 day",
              "reviewed_at": "2026-07-29T05:00:00Z",
              "priority_ack": true,
              "deadline_ack": true,
              "deadline_request_id": null,
              "estimate_exceeds_deadline": true
            }
        """.trimIndent()

        val dto = NetworkJson.decodeFromString(TaskReviewDto.serializer(), payload)

        assertThat(dto.effortEstimate).isEqualTo("1 day")
        assertThat(dto.estimateExceedsDeadline).isTrue()
        assertThat(dto.deadlineRequestId).isNull()
    }

    @Test
    fun `assignee dto carries review state and defaults when absent`() {
        val withReview = """
            {
              "user_id": "u1",
              "full_name": "Executor",
              "email": "e@t.test",
              "status": "assigned",
              "effort_estimate": "4-7 days",
              "reviewed_at": "2026-07-29T05:00:00Z",
              "priority_ack": true,
              "deadline_ack": true
            }
        """.trimIndent()

        val dto = NetworkJson.decodeFromString(TaskAssigneeDto.serializer(), withReview)
        assertThat(dto.effortEstimate).isEqualTo("4-7 days")
        assertThat(dto.reviewedAt).isNotNull()

        // An assignee who has not completed the wizard: fields simply absent.
        val bare = """
            {"user_id":"u2","full_name":"Other","email":"o@t.test","status":"assigned"}
        """.trimIndent()

        val unreviewed = NetworkJson.decodeFromString(TaskAssigneeDto.serializer(), bare)
        assertThat(unreviewed.effortEstimate).isNull()
        assertThat(unreviewed.reviewedAt).isNull()
        assertThat(unreviewed.priorityAck).isFalse()
    }
}
