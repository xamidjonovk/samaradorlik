package uz.hokimiyat.feature.initiative.domain

import javax.inject.Inject

/**
 * Pure-domain rules for initiative status transitions. Mirrors the backend
 * `validate_transition` in `backend/app/domains/initiative/service.py`.
 * Backend stays the source of truth; this class provides client-side gating
 * so the UI can disable illegal actions before a round-trip.
 *
 * Actor rules enforced here are conservative (caller identity is the screen's
 * responsibility to surface):
 *   - [canCreatorSubmit]   → creator moves `draft → new`
 *   - [canDeptHeadDecide]  → dept-head moves `new → approved|rejected`
 *   - [canCreatorRevise]   → creator moves `rejected → draft`
 *
 * `super_admin` bypass is handled server-side; the platform treats it as the
 * dept-head tier for UI purposes.
 */
class InitiativeTransitionsUseCase @Inject constructor() {

    /**
     * True when the creator can submit this initiative to their dept head.
     * Only `draft` → `new` is allowed.
     */
    fun canCreatorSubmit(status: InitiativeStatus): Boolean =
        status == InitiativeStatus.Draft

    /**
     * True when the dept head may render the approve / reject controls.
     * Only `new` → `approved` | `rejected` is allowed.
     */
    fun canDeptHeadDecide(status: InitiativeStatus): Boolean =
        status == InitiativeStatus.New

    /**
     * True when the creator can revise a rejected initiative.
     * `rejected → draft` re-opens the item for editing.
     */
    fun canCreatorRevise(status: InitiativeStatus): Boolean =
        status == InitiativeStatus.Rejected

    /**
     * True when a dept-head may share the initiative.
     * Sharing is only meaningful after approval.
     */
    fun canShare(status: InitiativeStatus): Boolean =
        status == InitiativeStatus.Approved
}
