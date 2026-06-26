# -*- coding: utf-8 -*-
"""Dinamik ofis a'zoligini hisoblash — statik deputies JSON o'rniga.

Qoida (goal — level + department daraxti):
  • Raxbar (level 1 / RAHBAR / SUPER_ADMIN) ofisi  → barcha aktiv level-2 foydalanuvchilar
    (ya'ni bo'lim boshliqlari). Ularning har biri o'z bo'limini boshqaradi, shuning
    uchun ustiga bosilganda bo'lim tuzilmasi (read-only) ochiladi.
  • Bo'lim boshlig'i (level 2 / BOLIM_BOSHLIGHI) ofisi → o'zi boshqaradigan bo'lim(lar)
    a'zolari, level > 2 (o'zidan past). Bo'limga yangi a'zo qo'shilsa avtomatik
    ofisda ko'rinadi (jonli so'rov, keshlanmaydi).
"""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.departments.models import Department
from app.domains.users.models import User
from app.shared.core.rbac import Role


def _is_top(owner: User) -> bool:
    """Raxbar (top) ofis egasimi?"""
    return owner.role in (Role.RAHBAR, Role.SUPER_ADMIN) or owner.level <= 1


def _member_dict(u: User, dept_name: str | None) -> dict:
    return {
        "id": str(u.id),
        "full_name": u.full_name,
        "role": u.role.value if hasattr(u.role, "value") else str(u.role),
        "level": u.level,
        "username": u.username,
        "department_id": str(u.department_id) if u.department_id else None,
        "department_name": dept_name,
        # Bo'lim boshlig'i — ofisda ustiga bosilsa bo'lim tuzilmasi ochiladi
        "has_department_view": bool(u.department_id) and u.level <= 2,
    }


async def _dept_name_map(db: AsyncSession, dept_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not dept_ids:
        return {}
    rows = (await db.execute(select(Department.id, Department.name).where(Department.id.in_(dept_ids)))).all()
    return {r[0]: r[1] for r in rows}


async def get_office(db: AsyncSession, owner: User) -> dict:
    """Joriy foydalanuvchining virtual ofisi: ega + a'zolar ro'yxati."""
    if _is_top(owner):
        scope = "top"
        q = (
            select(User)
            .where(
                User.is_active.is_(True),
                User.deleted_at.is_(None),
                User.level == 2,
                User.id != owner.id,
            )
            .order_by(User.full_name)
        )
    else:
        scope = "department"
        # Bu foydalanuvchi boshqaradigan bo'limlar + o'z bo'limi
        led = (await db.execute(select(Department.id).where(Department.head_id == owner.id))).scalars().all()
        scope_depts: set[uuid.UUID] = set(led)
        if owner.department_id:
            scope_depts.add(owner.department_id)
        if not scope_depts:
            q = None
        else:
            q = (
                select(User)
                .where(
                    User.is_active.is_(True),
                    User.deleted_at.is_(None),
                    User.department_id.in_(scope_depts),
                    User.level > owner.level,
                    User.id != owner.id,
                )
                .order_by(User.level, User.full_name)
            )

    members: list[User] = []
    if q is not None:
        members = list((await db.execute(q)).scalars().all())

    dept_ids = {m.department_id for m in members if m.department_id}
    names = await _dept_name_map(db, dept_ids)

    return {
        "scope": scope,
        "owner": _member_dict(owner, names.get(owner.department_id)),
        "members": [_member_dict(m, names.get(m.department_id)) for m in members],
    }


async def assignable_members(db: AsyncSession, owner: User) -> list[User]:
    """Gemini topshiriqni belgilashi mumkin bo'lgan a'zolar (ofis a'zolari User obyektlari)."""
    if _is_top(owner):
        q = select(User).where(
            User.is_active.is_(True), User.deleted_at.is_(None), User.level == 2, User.id != owner.id
        )
    else:
        led = (await db.execute(select(Department.id).where(Department.head_id == owner.id))).scalars().all()
        scope_depts: set[uuid.UUID] = set(led)
        if owner.department_id:
            scope_depts.add(owner.department_id)
        if not scope_depts:
            return []
        q = select(User).where(
            User.is_active.is_(True),
            User.deleted_at.is_(None),
            User.department_id.in_(scope_depts),
            User.level > owner.level,
            User.id != owner.id,
        )
    return list((await db.execute(q)).scalars().all())


async def get_department_structure(db: AsyncSession, dept_id: uuid.UUID) -> dict:
    """Read-only bo'lim tuzilmasi: boshliq + a'zolar (ism, rol) + quyi bo'limlar."""
    dept = (await db.execute(select(Department).where(Department.id == dept_id))).scalar_one_or_none()
    if dept is None:
        return {}

    head = None
    if dept.head_id:
        head = (await db.execute(select(User).where(User.id == dept.head_id))).scalar_one_or_none()

    members = list(
        (
            await db.execute(
                select(User)
                .where(
                    User.department_id == dept_id,
                    User.is_active.is_(True),
                    User.deleted_at.is_(None),
                )
                .order_by(User.level, User.full_name)
            )
        ).scalars().all()
    )

    children = (
        await db.execute(select(Department.id, Department.name).where(Department.parent_id == dept_id))
    ).all()

    return {
        "department": {"id": str(dept.id), "name": dept.name, "code": dept.code},
        "head": _member_dict(head, dept.name) if head else None,
        "members": [_member_dict(m, dept.name) for m in members],
        "children": [{"id": str(c[0]), "name": c[1]} for c in children],
    }
