package uz.hokimiyat.feature.initiative.domain

/**
 * Lifecycle states for an initiative. Wire values mirror the backend
 * `InitiativeStatus` enum in `backend/app/domains/initiative/models.py`.
 *
 * State machine (per spec):
 *   draft   → new        (creator submits)
 *   new     → approved   (dept head accepts)
 *   new     → rejected   (dept head rejects)
 *   rejected → draft     (creator may revise & resubmit)
 */
enum class InitiativeStatus(val wire: String) {
    Draft("draft"),
    New("new"),
    Approved("approved"),
    Rejected("rejected");

    companion object {
        private val byWire: Map<String, InitiativeStatus> = entries.associateBy(InitiativeStatus::wire)

        /** Wire-string → enum, or `null` if the backend introduced a state we don't model yet. */
        fun fromWire(wire: String): InitiativeStatus? = byWire[wire]
    }
}
