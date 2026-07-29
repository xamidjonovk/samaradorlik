package uz.hokimiyat.feature.tasks.domain

/**
 * samaradorlik-hpj — effort-estimate bucket the executor picks in the review
 * wizard. Wire values match backend `EffortRange` (`backend/app/domains/tasks/
 * models.py`), where the label IS the stored value — so never derive the
 * POSTed string from a localized display label.
 *
 * `upperBoundHours` mirrors `EFFORT_UPPER_BOUND_HOURS` on the backend and lets
 * the client pre-warn about an impossible plan without a round trip. `>1 week`
 * is clamped to two weeks so the slack math stays finite, same as the server.
 */
enum class EffortRange(val wire: String, val upperBoundHours: Int) {
    LessThanHour("<1h", 1),
    OneToFourHours("1-4h", 4),
    OneDay("1 day", 24),
    TwoToThreeDays("2-3 days", 72),
    FourToSevenDays("4-7 days", 168),
    MoreThanWeek(">1 week", 336);

    companion object {
        private val byWire: Map<String, EffortRange> = entries.associateBy(EffortRange::wire)

        /** Wire-string → enum, or `null` if the backend added a bucket we don't model yet. */
        fun fromWire(wire: String): EffortRange? = byWire[wire]
    }
}
