"""Role-description ownership rules — schema-level enforcement.

Write access is enforced by the Pydantic whitelists, exactly as it already is
for role/level/department_id, so these tests assert on the schemas rather than
booting the app. See docs/superpowers/specs/2026-07-30-user-role-description-design.md
"""
from __future__ import annotations

import uuid

import pytest
from pydantic import ValidationError

from app.domains.users.schemas import ProfileSelfUpdate, UserCreate, UserUpdate


def _create_payload(**over):
    base = {
        "username": "yangi.user",
        "email": "yangi@example.com",
        "full_name": "Yangi Foydalanuvchi",
        "password": "parol1234",
        "role_description": "Byudjet rejalashtirish",
    }
    base.update(over)
    return base


def test_create_requires_role_description():
    with pytest.raises(ValidationError):
        UserCreate(**{k: v for k, v in _create_payload().items() if k != "role_description"})


def test_create_rejects_blank_role_description():
    with pytest.raises(ValidationError):
        UserCreate(**_create_payload(role_description="   "))


def test_create_strips_role_description():
    u = UserCreate(**_create_payload(role_description="  Byudjet  "))
    assert u.role_description == "Byudjet"


def test_create_rejects_over_2000_chars():
    with pytest.raises(ValidationError):
        UserCreate(**_create_payload(role_description="x" * 2001))


def test_create_ignores_self_column():
    """The user-owned column is not settable through admin create."""
    assert "role_description_self" not in UserCreate.model_fields


def test_update_rejects_blank_role_description():
    """Non-wiping: an admin may change it but never blank it."""
    with pytest.raises(ValidationError):
        UserUpdate(role_description="  ")


def test_update_accepts_role_description_change():
    assert UserUpdate(role_description="Yangi vazifa").role_description == "Yangi vazifa"


def test_update_may_clear_self_column():
    """Admin clear must survive as an explicit None in the dumped payload."""
    body = UserUpdate(role_description_self=None)
    assert "role_description_self" in body.model_dump(exclude_unset=True)
    assert body.model_dump(exclude_unset=True)["role_description_self"] is None


def test_self_update_has_no_admin_column():
    """A user can never reach the admin-owned column."""
    assert "role_description" not in ProfileSelfUpdate.model_fields


def test_self_update_accepts_self_column():
    body = ProfileSelfUpdate(role_description_self="Tender komissiyasi a'zosi")
    assert body.role_description_self == "Tender komissiyasi a'zosi"


def test_self_update_may_clear_self_column():
    body = ProfileSelfUpdate(role_description_self=None)
    assert "role_description_self" in body.model_dump(exclude_unset=True)
    assert body.model_dump(exclude_unset=True)["role_description_self"] is None


def test_self_update_rejects_over_2000_chars():
    with pytest.raises(ValidationError):
        ProfileSelfUpdate(role_description_self="x" * 2001)


def test_self_update_preserves_default_task_source_and_allows_clear():
    source_id = uuid.uuid4()
    set_body = ProfileSelfUpdate(default_task_source_id=source_id)
    assert set_body.model_dump(exclude_unset=True)["default_task_source_id"] == source_id

    clear_body = ProfileSelfUpdate(default_task_source_id=None)
    assert clear_body.model_dump(exclude_unset=True)["default_task_source_id"] is None
