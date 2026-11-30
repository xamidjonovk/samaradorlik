package uz.hokimiyat.platform.navigation

import com.google.common.truth.Truth.assertThat
import org.junit.Test

class PushRouteTest {

    @Test
    fun `task_id resolves to TaskDetail`() {
        val route = PushRoute.fromData(mapOf("task_id" to "abc-123"))
        assertThat(route).isEqualTo(Route.TaskDetail("abc-123"))
    }

    @Test
    fun `blocker_task_id resolves to TaskDetail`() {
        val route = PushRoute.fromData(mapOf("blocker_task_id" to "t-9"))
        assertThat(route).isEqualTo(Route.TaskDetail("t-9"))
    }

    @Test
    fun `blank task_id falls through`() {
        val route = PushRoute.fromData(mapOf("task_id" to ""))
        assertThat(route).isNull()
    }

    @Test
    fun `route_type reports resolves to Reports`() {
        val route = PushRoute.fromData(mapOf("route_type" to "reports"))
        assertThat(route).isEqualTo(Route.Reports)
    }

    @Test
    fun `reports flag resolves to Reports`() {
        val route = PushRoute.fromData(mapOf("reports" to "1"))
        assertThat(route).isEqualTo(Route.Reports)
    }

    @Test
    fun `route_type dashboard resolves to Tasks home`() {
        // projects-l8er.2: Dashboard moved into the Tasks home as the
        // default sub-tab — server-side `route_type=dashboard` payloads keep
        // working by landing on Route.Tasks (which opens the Dashboard tab).
        val route = PushRoute.fromData(mapOf("route_type" to "dashboard"))
        assertThat(route).isEqualTo(Route.Tasks)
    }

    @Test
    fun `route path tasks with id wins over task_id`() {
        // `route` is the explicit web-parity field — when present it takes
        // priority so server-driven deep links are stable across platforms.
        val route = PushRoute.fromData(
            mapOf("route" to "/tasks/explicit", "task_id" to "ignored"),
        )
        assertThat(route).isEqualTo(Route.TaskDetail("explicit"))
    }

    @Test
    fun `route path tasks list`() {
        assertThat(PushRoute.fromData(mapOf("route" to "/tasks")))
            .isEqualTo(Route.Tasks)
    }

    @Test
    fun `route path with query string strips after question mark`() {
        assertThat(PushRoute.fromData(mapOf("route" to "/reports?from=2026-01-01&to=2026-01-31")))
            .isEqualTo(Route.Reports)
    }

    @Test
    fun `route path calendar and notifications`() {
        assertThat(PushRoute.fromData(mapOf("route" to "/calendar"))).isEqualTo(Route.Calendar)
        assertThat(PushRoute.fromData(mapOf("route" to "/notifications")))
            .isEqualTo(Route.Notifications)
    }

    @Test
    fun `unrecognized route path returns null`() {
        assertThat(PushRoute.fromData(mapOf("route" to "/projects/42"))).isNull()
    }

    @Test
    fun `non-slash route falls through`() {
        // Web parity: only paths starting with `/` are treated as explicit
        // routes — bare strings (e.g. an event_type) are noise here.
        assertThat(PushRoute.fromData(mapOf("route" to "tasks/abc"))).isNull()
    }

    @Test
    fun `blocker_id alone has no native screen yet`() {
        assertThat(PushRoute.fromData(mapOf("blocker_id" to "b-1"))).isNull()
    }

    @Test
    fun `empty data returns null`() {
        assertThat(PushRoute.fromData(emptyMap())).isNull()
    }
}
