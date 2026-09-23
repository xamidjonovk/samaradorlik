"""Initiative backend guard tests (samaradorlik-n2m).

Covers LOCKED RULES:
  1. Status machine: draft→new creator only; new→approved|rejected dept-head only.
     Non-creator submit and non-dept-head decide → 403/409.
  2. Dept-head resolution: role==bolim_boshlighi AND dept match. Different dept → 403.
  3. Share = read-only: shared recipient can GET but cannot submit/decide.
  4. Per-MIME file size: 413 on boundary violation; 415 on disallowed MIME.
  5. Permission gating: missing initiative:create → 403 on POST /;
                        missing initiative:approve → 403 on decide.

Run inside hokimiyat_api container:
    docker exec hokimiyat_api pytest -v tests/test_initiative_guards.py

Or locally (with DB + app config in env):
    cd backend && pytest -v tests/test_initiative_guards.py
"""
from __future__ import annotations

import io
import uuid
from contextlib import ExitStack, contextmanager
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, update as sa_update

import app.main as _app_main  # noqa: F401 — ensures all ORM mappers register
from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user
from app.domains.departments.models import Department
from app.domains.initiative import api as initiative_api
from app.domains.initiative.models import (
    Initiative,
    InitiativeFile,
    InitiativeShare,
    InitiativeStatus,
    InitiativeStatusChange,
    INITIATIVE_FILE_LIMITS,
)
from app.domains.initiative import service as initiative_service
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _user(role: Role, dept_id=None, uid=None) -> User:
    uid = uid or uuid.uuid4()
    return User(
        id=uid,
        username=f"ini_{uid.hex[:8]}",
        email=f"ini_{uid.hex[:8]}@t.test",
        full_name=f"User {uid.hex[:4]}",
        hashed_password="x",
        role=role,
        department_id=dept_id,
        score=0,
        is_active=True,
    )


def _client_for(user: User) -> AsyncClient:
    """Return an async HTTP client that impersonates *user* via DI override."""
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _cleanup_user_ids(*uids: uuid.UUID) -> None:
    async with AsyncSessionLocal() as db:
        await db.execute(delete(AuditLog).where(AuditLog.user_id.in_(uids)))
        # Find all initiatives where any of these users is creator OR actor
        from sqlalchemy import select as sa_select
        creator_rows = await db.execute(
            sa_select(Initiative.id).where(Initiative.creator_user_id.in_(uids))
        )
        ini_ids = list({r[0] for r in creator_rows.all()})
        # Also grab initiatives referenced by status_changes for these actors
        actor_rows = await db.execute(
            sa_select(InitiativeStatusChange.initiative_id)
            .where(InitiativeStatusChange.actor_user_id.in_(uids))
        )
        ini_ids = list({*ini_ids, *[r[0] for r in actor_rows.all()]})

        if ini_ids:
            await db.execute(
                delete(InitiativeShare).where(InitiativeShare.initiative_id.in_(ini_ids))
            )
            await db.execute(
                delete(InitiativeFile).where(InitiativeFile.initiative_id.in_(ini_ids))
            )
            await db.execute(
                delete(InitiativeStatusChange).where(
                    InitiativeStatusChange.initiative_id.in_(ini_ids)
                )
            )
            await db.execute(
                delete(Initiative).where(Initiative.id.in_(ini_ids))
            )
        # Delete any remaining status changes for these actors
        await db.execute(
            delete(InitiativeStatusChange).where(InitiativeStatusChange.actor_user_id.in_(uids))
        )
        # Clean up shares where these users are targets or sharer
        await db.execute(
            delete(InitiativeShare).where(
                InitiativeShare.target_user_id.in_(uids)
            )
        )
        await db.execute(delete(User).where(User.id.in_(uids)))
        await db.commit()


# ---------------------------------------------------------------------------
# Patch helper: stub perm_service so tests don't need Redis or DB perm tables.
# Allow / deny chosen per-permission-key via a dict.
# ---------------------------------------------------------------------------

def _perm_patch(allowed: set[str]):
    """Return a context manager that stubs perm_service.has_permission.

    The stub returns True for keys in *allowed*, False otherwise.

    Patches two namespaces: the one inside initiative.api (feature permissions)
    and the one inside auth.deps, which is where the router-level
    ``require_nav("initiatives")`` guard looks the key up. Without the second
    patch that guard would reach for real Redis and reject every request
    before the feature check ever ran.
    """
    from app.domains.auth import deps as auth_deps

    async def _fake_has_perm(user, perm_key, *, db, redis):  # noqa: ARG001
        key = perm_key if isinstance(perm_key, str) else perm_key.value
        return key in allowed

    return _both(
        patch.object(initiative_api.perm_service, "has_permission", side_effect=_fake_has_perm),
        patch.object(auth_deps.perm_service, "has_permission", side_effect=_fake_has_perm),
    )


@contextmanager
def _both(*context_managers):
    """Enter several patches as a single context manager."""
    with ExitStack() as stack:
        for cm in context_managers:
            stack.enter_context(cm)
        yield


def _all_perms():
    return _perm_patch({
        # Router-level sidebar gate, checked before any feature permission.
        "nav:initiatives",
        "initiative:create",
        "initiative:view",
        "initiative:approve",
        "initiative:share",
        "initiative:manage_files",
    })


def _no_perms():
    return _perm_patch(set())


def _perms(*keys):
    return _perm_patch(set(keys))


# Also need to stub the redis call inside service._has_approve_perm
def _approve_perm_patch(value: bool):
    """Stub the async _has_approve_perm helper in service layer."""
    return patch.object(
        initiative_service,
        "_has_approve_perm",
        new=AsyncMock(return_value=value),
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
async def dept_pair():
    """Two departments: A and B.  Yields {dept_a, dept_b} UUID dict."""
    dept_a_id = uuid.uuid4()
    dept_b_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add_all([
            Department(id=dept_a_id, name=f"Dept_A_{dept_a_id.hex[:4]}"),
            Department(id=dept_b_id, name=f"Dept_B_{dept_b_id.hex[:4]}"),
        ])
        await db.commit()
    yield {"dept_a": dept_a_id, "dept_b": dept_b_id}
    async with AsyncSessionLocal() as db:
        await db.execute(delete(Department).where(
            Department.id.in_([dept_a_id, dept_b_id])
        ))
        await db.commit()


@pytest.fixture
async def actors(dept_pair):
    """Creator in dept_a, dept-head of dept_a, dept-head of dept_b, outsider.

    dept_a.head_id is set to head_a.id so the org-tree resolver returns head_a
    as the approver for dept_a initiatives (new tree-walk logic).
    dept_b.head_id is set to head_b.id similarly.
    """
    dept_a = dept_pair["dept_a"]
    dept_b = dept_pair["dept_b"]

    creator = _user(Role.XODIM, dept_id=dept_a)
    head_a = _user(Role.BOLIM_BOSHLIGHI, dept_id=dept_a)
    head_b = _user(Role.BOLIM_BOSHLIGHI, dept_id=dept_b)
    outsider = _user(Role.XODIM, dept_id=dept_b)

    async with AsyncSessionLocal() as db:
        db.add_all([creator, head_a, head_b, outsider])
        await db.commit()

    # Wire dept heads so resolve_approver_dept can find them
    async with AsyncSessionLocal() as db:
        await db.execute(
            sa_update(Department)
            .where(Department.id == dept_a)
            .values(head_id=head_a.id)
        )
        await db.execute(
            sa_update(Department)
            .where(Department.id == dept_b)
            .values(head_id=head_b.id)
        )
        await db.commit()

    yield {
        "creator": creator,
        "head_a": head_a,
        "head_b": head_b,
        "outsider": outsider,
        "dept_a": dept_a,
        "dept_b": dept_b,
    }

    # Clear head_id FK references before deleting the users
    async with AsyncSessionLocal() as db:
        await db.execute(
            sa_update(Department)
            .where(Department.id.in_([dept_a, dept_b]))
            .values(head_id=None)
        )
        await db.commit()
    await _cleanup_user_ids(creator.id, head_a.id, head_b.id, outsider.id)


async def _make_initiative(creator: User, status: InitiativeStatus = InitiativeStatus.DRAFT) -> uuid.UUID:
    """Insert an initiative directly into DB, bypassing the API."""
    ini_id = uuid.uuid4()
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        ini = Initiative(
            id=ini_id,
            title="Test initiative",
            body="Test body",
            status=status,
            creator_user_id=creator.id,
            department_id=creator.department_id,
            created_at=now,
            updated_at=now,
        )
        db.add(ini)
        await db.commit()
    return ini_id


# ---------------------------------------------------------------------------
# RULE 1 — Status machine: creator-only submit
# ---------------------------------------------------------------------------

class TestStatusMachineSubmit:
    """draft → new must only be allowed for the initiative creator."""

    async def test_creator_can_submit(self, actors):
        creator = actors["creator"]
        ini_id = await _make_initiative(creator)
        client = _client_for(creator)
        try:
            with _all_perms():
                r = await client.post(f"/v1/initiative/{ini_id}/submit")
            assert r.status_code == 200, r.text
            assert r.json()["to_status"] == "new"
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    async def test_non_creator_submit_rejected(self, actors):
        """Outsider trying to submit another user's initiative must get 409."""
        creator = actors["creator"]
        outsider = actors["outsider"]
        ini_id = await _make_initiative(creator)
        client = _client_for(outsider)
        try:
            with _all_perms():
                r = await client.post(f"/v1/initiative/{ini_id}/submit")
            # validate_transition returns (False, "Only the creator...") → 409
            assert r.status_code == 409, r.text
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    async def test_dept_head_submit_rejected(self, actors):
        """Even the dept-head cannot submit someone else's initiative."""
        creator = actors["creator"]
        head_a = actors["head_a"]
        ini_id = await _make_initiative(creator)
        client = _client_for(head_a)
        try:
            with _all_perms():
                r = await client.post(f"/v1/initiative/{ini_id}/submit")
            assert r.status_code == 409, r.text
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)


# ---------------------------------------------------------------------------
# RULE 2 — Dept-head resolution: role + department match
# ---------------------------------------------------------------------------

class TestDeptHeadDecide:
    """new → approved|rejected must only be allowed for the correct dept-head."""

    async def test_matching_dept_head_can_approve(self, actors):
        creator = actors["creator"]
        head_a = actors["head_a"]
        ini_id = await _make_initiative(creator, InitiativeStatus.NEW)
        client = _client_for(head_a)
        try:
            with _all_perms(), _approve_perm_patch(False):
                r = await client.post(
                    f"/v1/initiative/{ini_id}/decide",
                    json={"decision": "approved"},
                )
            assert r.status_code == 200, r.text
            assert r.json()["to_status"] == "approved"
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    async def test_matching_dept_head_can_reject(self, actors):
        creator = actors["creator"]
        head_a = actors["head_a"]
        ini_id = await _make_initiative(creator, InitiativeStatus.NEW)
        client = _client_for(head_a)
        try:
            with _all_perms(), _approve_perm_patch(False):
                r = await client.post(
                    f"/v1/initiative/{ini_id}/decide",
                    json={"decision": "rejected", "reason": "Insufficient detail"},
                )
            assert r.status_code == 200, r.text
            assert r.json()["to_status"] == "rejected"
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    async def test_different_dept_head_cannot_decide(self, actors):
        """bolim_boshlighi of dept_B cannot decide on dept_A's initiative."""
        creator = actors["creator"]   # dept_a
        head_b = actors["head_b"]     # dept_b — wrong dept
        ini_id = await _make_initiative(creator, InitiativeStatus.NEW)
        client = _client_for(head_b)
        try:
            # head_b does NOT have approve perm (only dept-head match route open)
            with _all_perms(), _approve_perm_patch(False):
                r = await client.post(
                    f"/v1/initiative/{ini_id}/decide",
                    json={"decision": "approved"},
                )
            assert r.status_code == 403, r.text
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    async def test_regular_user_cannot_decide(self, actors):
        creator = actors["creator"]
        outsider = actors["outsider"]
        ini_id = await _make_initiative(creator, InitiativeStatus.NEW)
        client = _client_for(outsider)
        try:
            with _all_perms(), _approve_perm_patch(False):
                r = await client.post(
                    f"/v1/initiative/{ini_id}/decide",
                    json={"decision": "approved"},
                )
            assert r.status_code == 403, r.text
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    async def test_creator_cannot_decide_own_initiative(self, actors):
        """Creator is an XODIM (not bolim_boshlighi) → 403."""
        creator = actors["creator"]
        ini_id = await _make_initiative(creator, InitiativeStatus.NEW)
        client = _client_for(creator)
        try:
            with _all_perms(), _approve_perm_patch(False):
                r = await client.post(
                    f"/v1/initiative/{ini_id}/decide",
                    json={"decision": "approved"},
                )
            assert r.status_code == 403, r.text
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    async def test_approve_perm_holder_can_decide(self, actors):
        """User with initiative:approve dynamic perm can decide (regardless of role)."""
        creator = actors["creator"]
        outsider = actors["outsider"]
        ini_id = await _make_initiative(creator, InitiativeStatus.NEW)
        client = _client_for(outsider)
        try:
            with _all_perms(), _approve_perm_patch(True):
                r = await client.post(
                    f"/v1/initiative/{ini_id}/decide",
                    json={"decision": "rejected"},
                )
            assert r.status_code == 200, r.text
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)


# ---------------------------------------------------------------------------
# RULE 3 — Share = read-only
# ---------------------------------------------------------------------------

class TestShareReadOnly:
    """Shared recipients can GET the initiative but cannot mutate status."""

    async def _setup_shared(self, creator: User, recipient: User, dept_a: uuid.UUID) -> uuid.UUID:
        """Insert an approved initiative and a user-level share for recipient."""
        ini_id = await _make_initiative(creator, InitiativeStatus.APPROVED)
        share_id = uuid.uuid4()
        from datetime import datetime, timezone
        async with AsyncSessionLocal() as db:
            db.add(InitiativeShare(
                id=share_id,
                initiative_id=ini_id,
                target_user_id=recipient.id,
                target_department_id=None,
                shared_by=creator.id,
                shared_at=datetime.now(timezone.utc),
            ))
            await db.commit()
        return ini_id

    async def test_share_recipient_can_get(self, actors):
        creator = actors["creator"]
        outsider = actors["outsider"]
        ini_id = await self._setup_shared(creator, outsider, actors["dept_a"])
        client = _client_for(outsider)
        try:
            with _all_perms():
                r = await client.get(f"/v1/initiative/{ini_id}")
            assert r.status_code == 200, r.text
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    async def test_share_recipient_cannot_submit(self, actors):
        """Recipient of a share on an APPROVED initiative cannot call submit.

        The initiative is approved, not draft → submit's transition check blocks it
        (can't go approved→new). Expected: 409 (invalid transition).
        """
        creator = actors["creator"]
        outsider = actors["outsider"]
        ini_id = await self._setup_shared(creator, outsider, actors["dept_a"])
        client = _client_for(outsider)
        try:
            with _all_perms():
                r = await client.post(f"/v1/initiative/{ini_id}/submit")
            # Status approved → new not in STATUS_TRANSITIONS → 409
            assert r.status_code == 409, r.text
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    async def test_share_recipient_cannot_decide(self, actors):
        """Recipient cannot decide — they are not dept-head of creator's dept
        and do not hold approve perm → 403."""
        creator = actors["creator"]
        outsider = actors["outsider"]
        # Put the initiative in NEW for this test so decide's transition is valid
        ini_id = await _make_initiative(creator, InitiativeStatus.NEW)
        share_id = uuid.uuid4()
        from datetime import datetime, timezone
        async with AsyncSessionLocal() as db:
            db.add(InitiativeShare(
                id=share_id,
                initiative_id=ini_id,
                target_user_id=outsider.id,
                target_department_id=None,
                shared_by=creator.id,
                shared_at=datetime.now(timezone.utc),
            ))
            await db.commit()
        client = _client_for(outsider)
        try:
            with _all_perms(), _approve_perm_patch(False):
                r = await client.post(
                    f"/v1/initiative/{ini_id}/decide",
                    json={"decision": "approved"},
                )
            assert r.status_code == 403, r.text
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)


# ---------------------------------------------------------------------------
# RULE 4 — Per-MIME size limits (unit tests on limit-check functions)
# ---------------------------------------------------------------------------

class TestMimeSizeLimits:
    """Unit-test _mime_category and _check_size without real uploads."""

    def test_pdf_category(self):
        assert initiative_api._mime_category("application/pdf") == "pdf"

    def test_image_category(self):
        assert initiative_api._mime_category("image/jpeg") == "image"
        assert initiative_api._mime_category("image/png") == "image"

    def test_video_category(self):
        assert initiative_api._mime_category("video/mp4") == "video"

    def test_disallowed_mime_raises_415(self):
        from fastapi import HTTPException as FastHTTPException
        import pytest as pt
        with pt.raises(FastHTTPException) as exc_info:
            initiative_api._mime_category("application/octet-stream")
        assert exc_info.value.status_code == 415

    def test_disallowed_mime_text_raises_415(self):
        from fastapi import HTTPException as FastHTTPException
        import pytest as pt
        with pt.raises(FastHTTPException) as exc_info:
            initiative_api._mime_category("text/plain")
        assert exc_info.value.status_code == 415

    def test_pdf_within_limit_passes(self):
        limit = INITIATIVE_FILE_LIMITS["pdf"]
        data = b"x" * (limit - 1)
        initiative_api._check_size(data, "pdf", "application/pdf")  # no exception

    def test_pdf_at_limit_passes(self):
        limit = INITIATIVE_FILE_LIMITS["pdf"]
        data = b"x" * limit
        initiative_api._check_size(data, "pdf", "application/pdf")  # no exception

    def test_pdf_over_limit_raises_413(self):
        from fastapi import HTTPException as FastHTTPException
        import pytest as pt
        limit = INITIATIVE_FILE_LIMITS["pdf"]
        data = b"x" * (limit + 1)
        with pt.raises(FastHTTPException) as exc_info:
            initiative_api._check_size(data, "pdf", "application/pdf")
        assert exc_info.value.status_code == 413

    def test_image_over_limit_raises_413(self):
        from fastapi import HTTPException as FastHTTPException
        import pytest as pt
        limit = INITIATIVE_FILE_LIMITS["image"]
        data = b"x" * (limit + 1)
        with pt.raises(FastHTTPException) as exc_info:
            initiative_api._check_size(data, "image", "image/jpeg")
        assert exc_info.value.status_code == 413

    def test_video_over_limit_raises_413(self):
        from fastapi import HTTPException as FastHTTPException
        import pytest as pt
        limit = INITIATIVE_FILE_LIMITS["video"]
        data = b"x" * (limit + 1)
        with pt.raises(FastHTTPException) as exc_info:
            initiative_api._check_size(data, "video", "video/mp4")
        assert exc_info.value.status_code == 413

    def test_image_within_limit_passes(self):
        limit = INITIATIVE_FILE_LIMITS["image"]
        data = b"x" * (limit)
        initiative_api._check_size(data, "image", "image/png")  # no exception

    def test_video_within_limit_passes(self):
        limit = INITIATIVE_FILE_LIMITS["video"]
        data = b"x" * (limit)
        initiative_api._check_size(data, "video", "video/mp4")  # no exception

    async def test_upload_disallowed_mime_via_endpoint_returns_415(self, actors):
        """Endpoint rejects bad MIME type even before size check."""
        creator = actors["creator"]
        ini_id = await _make_initiative(creator)
        client = _client_for(creator)
        try:
            with _all_perms():
                r = await client.post(
                    f"/v1/initiative/{ini_id}/files",
                    files={"file": ("test.txt", io.BytesIO(b"hello"), "text/plain")},
                )
            assert r.status_code == 415, r.text
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    async def test_upload_over_image_limit_via_endpoint_returns_413(self, actors, monkeypatch):
        """Endpoint rejects image payload exceeding per-MIME limit → 413."""
        creator = actors["creator"]
        ini_id = await _make_initiative(creator)
        # Stub storage so we don't need real MinIO
        monkeypatch.setattr(initiative_api, "put_object", lambda key, data, content_type, **kw: None)
        # Build payload just over 20 MB
        over_limit_data = b"x" * (INITIATIVE_FILE_LIMITS["image"] + 1)
        client = _client_for(creator)
        try:
            with _all_perms():
                r = await client.post(
                    f"/v1/initiative/{ini_id}/files",
                    files={"file": ("photo.jpg", io.BytesIO(over_limit_data), "image/jpeg")},
                )
            assert r.status_code == 413, r.text
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)


# ---------------------------------------------------------------------------
# RULE 5 — Permission gating
# ---------------------------------------------------------------------------

class TestPermissionGating:
    """Missing permission keys must return 403 on the relevant endpoints."""

    async def test_create_without_initiative_create_perm_returns_403(self, actors):
        creator = actors["creator"]
        client = _client_for(creator)
        try:
            with _perms("initiative:view"):   # create perm deliberately absent
                r = await client.post(
                    "/v1/initiative/",
                    json={"title": "Test", "body": "Body text"},
                )
            assert r.status_code == 403, r.text
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    async def test_create_with_perm_succeeds(self, actors):
        creator = actors["creator"]
        client = _client_for(creator)
        try:
            with _all_perms():
                r = await client.post(
                    "/v1/initiative/",
                    json={"title": "Test", "body": "Body text"},
                )
            assert r.status_code == 201, r.text
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    async def test_decide_without_approve_perm_and_not_dept_head_returns_403(self, actors):
        """User with no approve perm and not the correct dept-head → 403."""
        creator = actors["creator"]
        outsider = actors["outsider"]
        ini_id = await _make_initiative(creator, InitiativeStatus.NEW)
        client = _client_for(outsider)
        try:
            # Has all OTHER perms, but approve perm is absent from DB mock too
            with _perms("initiative:create", "initiative:view"), _approve_perm_patch(False):
                r = await client.post(
                    f"/v1/initiative/{ini_id}/decide",
                    json={"decision": "approved"},
                )
            assert r.status_code == 403, r.text
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    async def test_list_without_view_perm_returns_403(self, actors):
        creator = actors["creator"]
        client = _client_for(creator)
        try:
            with _perms("initiative:create"):   # view perm absent
                r = await client.get("/v1/initiative/")
            assert r.status_code == 403, r.text
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)


# ---------------------------------------------------------------------------
# RULE 1 extra — validate_transition unit tests (no HTTP, no DB)
# ---------------------------------------------------------------------------

class TestValidateTransitionUnit:
    """Pure unit tests on service.validate_transition — no DB/HTTP needed."""

    def _make_user_obj(self, role: Role, dept_id=None, uid=None):
        u = type("U", (), {
            "id": uid or uuid.uuid4(),
            "role": role,
            "department_id": dept_id,
        })()
        return u

    def _make_initiative_obj(self, creator_id, dept_id=None, status=InitiativeStatus.DRAFT):
        ini = type("I", (), {
            "id": uuid.uuid4(),
            "creator_user_id": creator_id,
            "department_id": dept_id,
            "status": status,
        })()
        return ini

    def test_creator_draft_to_new_allowed(self):
        uid = uuid.uuid4()
        dept = uuid.uuid4()
        user = self._make_user_obj(Role.XODIM, dept_id=dept, uid=uid)
        ini = self._make_initiative_obj(uid, dept_id=dept)
        allowed, reason = initiative_service.validate_transition(
            InitiativeStatus.DRAFT, InitiativeStatus.NEW, user=user, initiative=ini
        )
        assert allowed is True, reason

    def test_non_creator_draft_to_new_blocked(self):
        uid = uuid.uuid4()
        other_uid = uuid.uuid4()
        dept = uuid.uuid4()
        user = self._make_user_obj(Role.XODIM, dept_id=dept, uid=uid)
        ini = self._make_initiative_obj(other_uid, dept_id=dept)
        allowed, reason = initiative_service.validate_transition(
            InitiativeStatus.DRAFT, InitiativeStatus.NEW, user=user, initiative=ini
        )
        assert allowed is False
        assert "creator" in reason.lower()

    def test_new_to_approved_allowed(self):
        """validate_transition for new→approved returns True (actor check is at endpoint)."""
        uid = uuid.uuid4()
        dept = uuid.uuid4()
        user = self._make_user_obj(Role.BOLIM_BOSHLIGHI, dept_id=dept, uid=uid)
        ini = self._make_initiative_obj(uuid.uuid4(), dept_id=dept, status=InitiativeStatus.NEW)
        allowed, reason = initiative_service.validate_transition(
            InitiativeStatus.NEW, InitiativeStatus.APPROVED, user=user, initiative=ini
        )
        assert allowed is True, reason

    def test_invalid_edge_blocked(self):
        uid = uuid.uuid4()
        user = self._make_user_obj(Role.XODIM, uid=uid)
        ini = self._make_initiative_obj(uid, status=InitiativeStatus.APPROVED)
        allowed, _ = initiative_service.validate_transition(
            InitiativeStatus.APPROVED, InitiativeStatus.DRAFT, user=user, initiative=ini
        )
        assert allowed is False

    def test_super_admin_bypasses_edge(self):
        """super_admin can make any state change regardless of edges."""
        uid = uuid.uuid4()
        user = self._make_user_obj(Role.SUPER_ADMIN, uid=uid)
        ini = self._make_initiative_obj(uuid.uuid4(), status=InitiativeStatus.APPROVED)
        allowed, _ = initiative_service.validate_transition(
            InitiativeStatus.APPROVED, InitiativeStatus.DRAFT, user=user, initiative=ini
        )
        assert allowed is True

    def test_super_admin_same_status_blocked(self):
        """super_admin: same → same is still disallowed."""
        uid = uuid.uuid4()
        user = self._make_user_obj(Role.SUPER_ADMIN, uid=uid)
        ini = self._make_initiative_obj(uuid.uuid4(), status=InitiativeStatus.DRAFT)
        allowed, _ = initiative_service.validate_transition(
            InitiativeStatus.DRAFT, InitiativeStatus.DRAFT, user=user, initiative=ini
        )
        assert allowed is False

    def test_rejected_to_draft_creator_allowed(self):
        uid = uuid.uuid4()
        dept = uuid.uuid4()
        user = self._make_user_obj(Role.XODIM, dept_id=dept, uid=uid)
        ini = self._make_initiative_obj(uid, dept_id=dept, status=InitiativeStatus.REJECTED)
        allowed, _ = initiative_service.validate_transition(
            InitiativeStatus.REJECTED, InitiativeStatus.DRAFT, user=user, initiative=ini
        )
        assert allowed is True

    def test_rejected_to_draft_non_creator_blocked(self):
        uid = uuid.uuid4()
        other = uuid.uuid4()
        dept = uuid.uuid4()
        user = self._make_user_obj(Role.XODIM, dept_id=dept, uid=uid)
        ini = self._make_initiative_obj(other, dept_id=dept, status=InitiativeStatus.REJECTED)
        allowed, reason = initiative_service.validate_transition(
            InitiativeStatus.REJECTED, InitiativeStatus.DRAFT, user=user, initiative=ini
        )
        assert allowed is False
        assert "creator" in reason.lower()


# ---------------------------------------------------------------------------
# RULE 2 extra — _is_dept_head_of unit test
# ---------------------------------------------------------------------------

class TestIsDeptHeadUnit:
    def _make_user(self, role, dept_id):
        return type("U", (), {"role": role, "department_id": dept_id})()

    def _make_initiative(self, dept_id):
        return type("I", (), {"department_id": dept_id})()

    def test_matching_dept_head(self):
        dept = uuid.uuid4()
        user = self._make_user(Role.BOLIM_BOSHLIGHI, dept)
        ini = self._make_initiative(dept)
        assert initiative_service._is_dept_head_of(user, ini) is True

    def test_different_dept_head(self):
        dept_a = uuid.uuid4()
        dept_b = uuid.uuid4()
        user = self._make_user(Role.BOLIM_BOSHLIGHI, dept_b)
        ini = self._make_initiative(dept_a)
        assert initiative_service._is_dept_head_of(user, ini) is False

    def test_non_dept_head_role(self):
        dept = uuid.uuid4()
        user = self._make_user(Role.XODIM, dept)
        ini = self._make_initiative(dept)
        assert initiative_service._is_dept_head_of(user, ini) is False

    def test_dept_head_none_department(self):
        dept = uuid.uuid4()
        user = self._make_user(Role.BOLIM_BOSHLIGHI, None)
        ini = self._make_initiative(dept)
        assert initiative_service._is_dept_head_of(user, ini) is False


# ---------------------------------------------------------------------------
# RULE 6 — Org-tree approver resolution (new tree-walk)
# ---------------------------------------------------------------------------

def _resolve_patch(return_value: tuple):
    """Stub resolve_approver_dept to return a fixed (approver_id, is_fallback)."""
    return patch.object(
        initiative_service,
        "resolve_approver_dept",
        new=AsyncMock(return_value=return_value),
    )


class TestOrgTreeApproverResolution:
    """new → approved|rejected uses org-tree resolved approver, not flat dept match."""

    async def test_normal_user_creator_own_dept_head_approves(self, actors):
        """Normal XODIM creator → dept head (head_a) is the resolved approver."""
        creator = actors["creator"]   # XODIM in dept_a
        head_a = actors["head_a"]     # BOLIM_BOSHLIGHI in dept_a — dept_a.head_id
        ini_id = await _make_initiative(creator, InitiativeStatus.NEW)
        client = _client_for(head_a)
        try:
            with _all_perms(), _approve_perm_patch(False):
                r = await client.post(
                    f"/v1/initiative/{ini_id}/decide",
                    json={"decision": "approved"},
                )
            assert r.status_code == 200, r.text
            assert r.json()["to_status"] == "approved"
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    async def test_unrelated_dept_head_cannot_approve(self, actors):
        """head_b (dept_b) cannot decide on dept_a initiative — not the resolved approver."""
        creator = actors["creator"]   # dept_a
        head_b = actors["head_b"]     # dept_b
        ini_id = await _make_initiative(creator, InitiativeStatus.NEW)
        client = _client_for(head_b)
        try:
            with _all_perms(), _approve_perm_patch(False):
                r = await client.post(
                    f"/v1/initiative/{ini_id}/decide",
                    json={"decision": "approved"},
                )
            assert r.status_code == 403, r.text
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    async def test_creator_is_dept_head_parent_approves(self, actors):
        """When creator IS the head of own dept, the PARENT dept head approves.

        Simulated by stubbing resolve_approver_dept to return the parent head id.
        We verify that head_a (the "parent head" stub) is allowed and head_b is not.
        """
        creator = actors["creator"]
        head_a = actors["head_a"]    # acts as the parent dept head in this scenario
        head_b = actors["head_b"]
        ini_id = await _make_initiative(creator, InitiativeStatus.NEW)

        # Stub resolver: parent head is head_a
        with _resolve_patch((head_a.id, False)):
            client = _client_for(head_a)
            try:
                with _all_perms(), _approve_perm_patch(False):
                    r = await client.post(
                        f"/v1/initiative/{ini_id}/decide",
                        json={"decision": "approved"},
                    )
                assert r.status_code == 200, r.text
            finally:
                await client.aclose()
                app.dependency_overrides.pop(get_current_user, None)

            # And NOT head_b
            client2 = _client_for(head_b)
            try:
                with _all_perms(), _approve_perm_patch(False):
                    r2 = await client2.post(
                        f"/v1/initiative/{ini_id}/decide",
                        json={"decision": "rejected"},
                    )
                # head_b is not the resolved approver AND no approve perm
                assert r2.status_code == 403, r2.text
            finally:
                await client2.aclose()
                app.dependency_overrides.pop(get_current_user, None)

    async def test_headless_intermediate_dept_skipped_next_ancestor_approves(self, actors):
        """Headless intermediate dept is skipped; the next ancestor with a head approves.

        Simulated via resolve_approver_dept stub: headless middle dept skipped,
        grandparent head (head_a) is resolved.
        """
        creator = actors["creator"]
        head_a = actors["head_a"]    # acts as the grandparent head
        ini_id = await _make_initiative(creator, InitiativeStatus.NEW)

        with _resolve_patch((head_a.id, False)):
            client = _client_for(head_a)
            try:
                with _all_perms(), _approve_perm_patch(False):
                    r = await client.post(
                        f"/v1/initiative/{ini_id}/decide",
                        json={"decision": "approved"},
                    )
                assert r.status_code == 200, r.text
            finally:
                await client.aclose()
                app.dependency_overrides.pop(get_current_user, None)

    async def test_root_with_rahbar_head_approves(self, actors):
        """Root dept has a RAHBAR as head — that specific user is the approver."""
        creator = actors["creator"]
        # Create a RAHBAR user to act as root head
        rahbar_uid = uuid.uuid4()
        rahbar_user = User(
            id=rahbar_uid,
            username=f"rahbar_{rahbar_uid.hex[:6]}",
            email=f"rahbar_{rahbar_uid.hex[:6]}@t.test",
            full_name="Rahbar User",
            hashed_password="x",
            role=Role.RAHBAR,
            department_id=None,
            score=0,
            is_active=True,
        )
        async with AsyncSessionLocal() as db:
            db.add(rahbar_user)
            await db.commit()

        ini_id = await _make_initiative(creator, InitiativeStatus.NEW)

        try:
            # Stub resolver: root head is rahbar_user.id, not fallback
            with _resolve_patch((rahbar_uid, False)):
                client = _client_for(rahbar_user)
                try:
                    with _all_perms(), _approve_perm_patch(False):
                        r = await client.post(
                            f"/v1/initiative/{ini_id}/decide",
                            json={"decision": "approved"},
                        )
                    assert r.status_code == 200, r.text
                finally:
                    await client.aclose()
                    app.dependency_overrides.pop(get_current_user, None)
        finally:
            await _cleanup_user_ids(rahbar_uid)

    async def test_root_headless_any_active_rahbar_approves(self, actors):
        """Root has no head → any active RAHBAR may approve (rahbar fallback)."""
        creator = actors["creator"]
        # Create an active RAHBAR user
        rahbar_uid = uuid.uuid4()
        rahbar_user = User(
            id=rahbar_uid,
            username=f"rahbar_fb_{rahbar_uid.hex[:6]}",
            email=f"rahbar_fb_{rahbar_uid.hex[:6]}@t.test",
            full_name="Rahbar Fallback",
            hashed_password="x",
            role=Role.RAHBAR,
            department_id=None,
            score=0,
            is_active=True,
        )
        async with AsyncSessionLocal() as db:
            db.add(rahbar_user)
            await db.commit()

        ini_id = await _make_initiative(creator, InitiativeStatus.NEW)

        try:
            # Stub resolver: rahbar fallback mode
            with _resolve_patch((None, True)):
                # Also stub find_active_rahbar_ids in the api module scope
                from unittest.mock import AsyncMock as _AMock
                with patch.object(initiative_api, "find_active_rahbar_ids",
                                   new=_AMock(return_value=[rahbar_uid])):
                    client = _client_for(rahbar_user)
                    try:
                        with _all_perms(), _approve_perm_patch(False):
                            r = await client.post(
                                f"/v1/initiative/{ini_id}/decide",
                                json={"decision": "approved"},
                            )
                        assert r.status_code == 200, r.text
                    finally:
                        await client.aclose()
                        app.dependency_overrides.pop(get_current_user, None)
        finally:
            await _cleanup_user_ids(rahbar_uid)


# ---------------------------------------------------------------------------
# RULE 7 — RAHBAR may not create initiatives
# ---------------------------------------------------------------------------

class TestRahbarNoCreate:
    """RAHBAR role is approve-only: POST / must return 403."""

    async def test_rahbar_cannot_create_initiative(self, actors):
        """RAHBAR user calling POST /v1/initiative/ gets 403 before perm check."""
        dept_a = actors["dept_a"]
        rahbar_uid = uuid.uuid4()
        rahbar_user = User(
            id=rahbar_uid,
            username=f"rahbar_nc_{rahbar_uid.hex[:6]}",
            email=f"rahbar_nc_{rahbar_uid.hex[:6]}@t.test",
            full_name="Rahbar No Create",
            hashed_password="x",
            role=Role.RAHBAR,
            department_id=dept_a,
            score=0,
            is_active=True,
        )
        async with AsyncSessionLocal() as db:
            db.add(rahbar_user)
            await db.commit()

        client = _client_for(rahbar_user)
        try:
            with _all_perms():
                r = await client.post(
                    "/v1/initiative/",
                    json={"title": "Rahbar initiative", "body": "Should be blocked"},
                )
            assert r.status_code == 403, r.text
            assert "rahbar" in r.json()["detail"].lower() or "approval" in r.json()["detail"].lower()
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)
            await _cleanup_user_ids(rahbar_uid)
