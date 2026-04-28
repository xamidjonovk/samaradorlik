package uz.hokimiyat.platform.navigation

import android.content.Intent

/**
 * FCM payload → Route resolver. Mirrors mobile/src/lib/push.ts `routeFromPayload`
 * so a tap on a notification opens the same screen on web and native.
 *
 * Recognized data fields (in order):
 *   - `route`        — explicit web path, e.g. "/tasks/abc" or "/reports?from=…"
 *   - `task_id`      — task detail
 *   - `blocker_task_id` — task detail (the task that owns the blocker)
 *   - `reports=1` / `route_type=reports` — reports screen
 *   - `route_type=dashboard` — dashboard screen
 *
 * `blocker_id` has no native screen yet and falls through to null so the cold
 * start completes on the default landing route.
 */
internal object PushRoute {

    fun fromIntent(intent: Intent?): Route? {
        val extras = intent?.extras ?: return null
        val map = buildMap {
            for (key in extras.keySet()) {
                val value = extras.getString(key) ?: continue
                put(key, value)
            }
        }
        return fromData(map)
    }

    fun fromData(data: Map<String, String>): Route? {
        if (data.isEmpty()) return null

        data["route"]?.takeIf { it.startsWith("/") }?.let { return parsePath(it) }

        data["task_id"]?.takeIf { it.isNotBlank() }?.let { return Route.TaskDetail(it) }
        data["blocker_task_id"]?.takeIf { it.isNotBlank() }?.let { return Route.TaskDetail(it) }

        if (data["reports"] == "1" || data["route_type"] == "reports") return Route.Reports
        if (data["route_type"] == "dashboard") return Route.Dashboard

        return null
    }

    private fun parsePath(path: String): Route? {
        val pathOnly = path.substringBefore('?').trimStart('/')
        if (pathOnly.isEmpty()) return null
        val segments = pathOnly.split('/')
        return when (segments[0]) {
            "tasks" -> when {
                segments.size >= 2 && segments[1].isNotBlank() -> Route.TaskDetail(segments[1])
                else -> Route.Tasks
            }
            "reports" -> Route.Reports
            "dashboard" -> Route.Dashboard
            "calendar" -> Route.Calendar
            "notifications" -> Route.Notifications
            else -> null
        }
    }
}
