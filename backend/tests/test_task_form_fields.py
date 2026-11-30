"""Task form fields — samaradorlik-3vu.

Coverage:
- TaskFormFieldCreate Pydantic validation (schema unit tests)
- Atomic task + TaskFormField creation in one DB transaction
- Submission: missing required field → 400
- Submission: NUMBER field with no number_value → 400
- Submission: FILE field with no file_id → 400
- Submission: file_id belongs to wrong task → 400
- Task with NO form_fields: old submission flow unchanged
- Sample-file staging upload endpoint
"""
from __future__ import annotations

import uuid
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import delete, select

import app.main as app_main  # noqa: F401
from app.domains.auth.deps import get_current_user
from app.domains.tasks import api as tasks_api
from app.domains.tasks.models import (
    Task,
    TaskAssignee,
    TaskFile,
    TaskFormField,
    TaskFormFieldType,
    TaskFormFieldValue,
    TaskResponse,
    TaskStatus,
)
from app.domains.tasks.schemas import FieldValueCreate, TaskFormFieldCreate
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


@pytest.fixture
async def actors(monkeypatch):
    """Creator + executor + unrelated stranger, with notification stub."""
    creator_id = uuid.uuid4()
    executor_id = uuid.uuid4()

    async def _noop(db, payload):  # noqa: ARG001
        return None

    monkeypatch.setattr(tasks_api.notifier, "publish", AsyncMock(side_effect=_noop))

    async with AsyncSessionLocal() as db:
        db.add_all([
            User(
                username=f"cr_{creator_id.hex[:6]}",
                id=creator_id,
                email=f"cr_{creator_id.hex[:6]}@t.test",
                full_name="Creator",
                hashed_password="x",
                role=Role.BOLIM_BOSHLIGHI,
                score=0,
            ),
            User(
                username=f"ex_{executor_id.hex[:6]}",
                id=executor_id,
                email=f"ex_{executor_id.hex[:6]}@t.test",
                full_name="Executor",
                hashed_password="x",
                role=Role.XODIM,
                score=0,
            ),
        ])
        await db.commit()

    yield {"creator": creator_id, "executor": executor_id}

    async with AsyncSessionLocal() as db:
        uids = [creator_id, executor_id]
        rows = await db.execute(select(Task.id).where(Task.creator_id == creator_id))
        for (tid,) in rows.all():
            await db.execute(delete(TaskFormFieldValue).where(
                TaskFormFieldValue.field_id.in_(
                    select(TaskFormField.id).where(TaskFormField.task_id == tid).scalar_subquery()
                )
            ))
            await db.execute(delete(TaskFormField).where(TaskFormField.task_id == tid))
            await db.execute(delete(TaskResponse).where(TaskResponse.task_id == tid))
            await db.execute(delete(TaskFile).where(TaskFile.task_id == tid))
            await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == tid))
            await db.execute(delete(Task).where(Task.id == tid))
        await db.execute(delete(User).where(User.id.in_(uids)))
        await db.commit()


@pytest.fixture
def fake_minio(monkeypatch):
    """Stub MinIO — keeps tests hermetic."""
    stored: dict[str, bytes] = {}

    monkeypatch.setattr(tasks_api, "put_object", lambda key, data, ct: stored.update({key: data}))
    monkeypatch.setattr(tasks_api, "delete_object", lambda key: stored.pop(key, None))
    return stored


async def _get(uid: uuid.UUID) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, uid)


async def _client_for(user: User) -> AsyncClient:
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _make_task_with_fields(
    creator_id: uuid.UUID,
    executor_id: uuid.UUID,
    form_fields: list[dict] | None = None,
    status: TaskStatus = TaskStatus.IN_PROGRESS,
) -> uuid.UUID:
    """Create a task (with optional form fields) directly in the DB."""
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id,
            title="form field test task",
            creator_id=creator_id,
            status=status,
        ))
        await db.flush()
        db.add(TaskAssignee(task_id=task_id, user_id=executor_id, status=status))
        if form_fields:
            for i, ff in enumerate(form_fields):
                db.add(TaskFormField(
                    task_id=task_id,
                    field_type=ff["field_type"],
                    label=ff["label"],
                    order=ff.get("order", i),
                    required=ff.get("required", True),
                    instructions=ff.get("instructions"),
                    sample_file_minio_key=ff.get("sample_file_minio_key"),
                    sample_file_name=ff.get("sample_file_name"),
                ))
        await db.commit()
    return task_id


async def _upload_file(client: AsyncClient, task_id: uuid.UUID) -> str:
    """Upload a file and return its id string."""
    r = await client.post(
        f"/v1/tasks/{task_id}/files",
        files={"file": ("report.pdf", b"PDF-bytes", "application/pdf")},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ---------------------------------------------------------------------------
# samaradorlik-3vu.2: Schema / model unit tests
# ---------------------------------------------------------------------------


def test_form_field_create_minimal():
    """TaskFormFieldCreate requires field_type and label; everything else optional."""
    ff = TaskFormFieldCreate(field_type=TaskFormFieldType.NUMBER, label="Yillik daromad")
    assert ff.field_type == TaskFormFieldType.NUMBER
    assert ff.order == 0
    assert ff.required is True
    assert ff.sample_file_minio_key is None


def test_form_field_create_file_type_accepts_sample_fields():
    """FILE fields may carry a pre-uploaded sample key."""
    ff = TaskFormFieldCreate(
        field_type=TaskFormFieldType.FILE,
        label="Hisobot",
        sample_file_minio_key="form-field-samples/abc/sample.pdf",
        sample_file_name="sample.pdf",
        instructions="Namuna fayl ko'rinishida hisobot yuklang",
    )
    assert ff.sample_file_minio_key == "form-field-samples/abc/sample.pdf"
    assert ff.sample_file_name == "sample.pdf"


def test_form_field_create_label_too_long():
    """label is capped at 255 characters."""
    with pytest.raises(ValidationError):
        TaskFormFieldCreate(field_type=TaskFormFieldType.NUMBER, label="x" * 256)


def test_form_field_create_empty_label():
    """label must be non-empty."""
    with pytest.raises(ValidationError):
        TaskFormFieldCreate(field_type=TaskFormFieldType.NUMBER, label="")


def test_field_value_create_schema():
    """FieldValueCreate accepts number_value or file_id independently."""
    fv_num = FieldValueCreate(field_id=uuid.uuid4(), number_value=42.5)
    assert fv_num.number_value == 42.5
    assert fv_num.file_id is None

    fid = uuid.uuid4()
    fv_file = FieldValueCreate(field_id=uuid.uuid4(), file_id=fid)
    assert fv_file.file_id == fid
    assert fv_file.number_value is None


# ---------------------------------------------------------------------------
# samaradorlik-3vu.2: Atomic task + form_fields DB creation
# ---------------------------------------------------------------------------


async def test_atomic_task_form_fields_creation(actors):
    """Creating a task + form_fields writes both in the same transaction."""
    creator_id = actors["creator"]
    executor_id = actors["executor"]

    task_id = await _make_task_with_fields(
        creator_id,
        executor_id,
        form_fields=[
            {"field_type": TaskFormFieldType.NUMBER, "label": "Xodimlar soni", "order": 0},
            {"field_type": TaskFormFieldType.FILE, "label": "Hisobot fayli", "order": 1, "required": False},
        ],
    )

    async with AsyncSessionLocal() as db:
        task = await db.get(Task, task_id)
        assert task is not None

        rows = await db.execute(
            select(TaskFormField)
            .where(TaskFormField.task_id == task_id)
            .order_by(TaskFormField.order)
        )
        fields = rows.scalars().all()
        assert len(fields) == 2
        assert fields[0].label == "Xodimlar soni"
        assert fields[0].field_type == TaskFormFieldType.NUMBER
        assert fields[0].required is True
        assert fields[1].label == "Hisobot fayli"
        assert fields[1].field_type == TaskFormFieldType.FILE
        assert fields[1].required is False


# ---------------------------------------------------------------------------
# samaradorlik-3vu.3: Submission validation
# ---------------------------------------------------------------------------


async def test_submission_missing_required_number_field(actors, fake_minio):
    """Missing a required NUMBER form field on submission → 400."""
    creator_id = actors["creator"]
    executor_id = actors["executor"]

    task_id = await _make_task_with_fields(
        creator_id,
        executor_id,
        form_fields=[
            {"field_type": TaskFormFieldType.NUMBER, "label": "Xodimlar soni", "required": True},
        ],
    )

    executor = await _get(executor_id)
    client = await _client_for(executor)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/responses",
            json={"comment": "Bajardim", "field_values": []},
        )
        assert r.status_code == 400, r.text
        assert "Missing required" in r.json()["detail"]
        assert "Xodimlar soni" in r.json()["detail"]
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_submission_number_field_without_number_value(actors, fake_minio):
    """NUMBER field with field_id but no number_value → 400."""
    creator_id = actors["creator"]
    executor_id = actors["executor"]

    async with AsyncSessionLocal() as db:
        task_id_val = uuid.uuid4()
        db.add(Task(id=task_id_val, title="t", creator_id=creator_id, status=TaskStatus.IN_PROGRESS))
        await db.flush()
        db.add(TaskAssignee(task_id=task_id_val, user_id=executor_id, status=TaskStatus.IN_PROGRESS))
        ff = TaskFormField(
            task_id=task_id_val,
            field_type=TaskFormFieldType.NUMBER,
            label="Miqdor",
            order=0,
            required=True,
        )
        db.add(ff)
        await db.commit()
        field_id = ff.id

    executor = await _get(executor_id)
    client = await _client_for(executor)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id_val}/responses",
            json={
                "comment": "x",
                "field_values": [{"field_id": str(field_id)}],
            },
        )
        assert r.status_code == 400, r.text
        assert "number_value" in r.json()["detail"]
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_submission_file_field_without_file_id(actors, fake_minio):
    """FILE field with field_id but no file_id → 400."""
    creator_id = actors["creator"]
    executor_id = actors["executor"]

    async with AsyncSessionLocal() as db:
        task_id_val = uuid.uuid4()
        db.add(Task(id=task_id_val, title="t", creator_id=creator_id, status=TaskStatus.IN_PROGRESS))
        await db.flush()
        db.add(TaskAssignee(task_id=task_id_val, user_id=executor_id, status=TaskStatus.IN_PROGRESS))
        ff = TaskFormField(
            task_id=task_id_val,
            field_type=TaskFormFieldType.FILE,
            label="Hisobot",
            order=0,
            required=True,
        )
        db.add(ff)
        await db.commit()
        field_id = ff.id

    executor = await _get(executor_id)
    client = await _client_for(executor)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id_val}/responses",
            json={
                "comment": "x",
                "field_values": [{"field_id": str(field_id), "number_value": None}],
            },
        )
        assert r.status_code == 400, r.text
        assert "file_id" in r.json()["detail"]
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_submission_file_id_wrong_task(actors, fake_minio):
    """file_id referencing a file on a different task → 400."""
    creator_id = actors["creator"]
    executor_id = actors["executor"]

    # Task with a FILE form field
    async with AsyncSessionLocal() as db:
        task_id_val = uuid.uuid4()
        other_task_id = uuid.uuid4()
        db.add(Task(id=task_id_val, title="t", creator_id=creator_id, status=TaskStatus.IN_PROGRESS))
        db.add(Task(id=other_task_id, title="other", creator_id=creator_id, status=TaskStatus.IN_PROGRESS))
        await db.flush()
        db.add(TaskAssignee(task_id=task_id_val, user_id=executor_id, status=TaskStatus.IN_PROGRESS))
        ff = TaskFormField(
            task_id=task_id_val,
            field_type=TaskFormFieldType.FILE,
            label="Hisobot",
            order=0,
            required=True,
        )
        db.add(ff)
        # File belonging to OTHER task
        other_file_id = uuid.uuid4()
        db.add(TaskFile(
            id=other_file_id,
            task_id=other_task_id,
            user_id=creator_id,
            minio_key=f"tasks/{other_task_id}/{other_file_id}/x.pdf",
            filename="x.pdf",
            size_bytes=10,
        ))
        await db.commit()
        field_id = ff.id

    executor = await _get(executor_id)
    client = await _client_for(executor)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id_val}/responses",
            json={
                "comment": "x",
                "field_values": [{"field_id": str(field_id), "file_id": str(other_file_id)}],
            },
        )
        assert r.status_code == 400, r.text
        assert "does not belong to task" in r.json()["detail"]
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_submission_with_valid_form_fields(actors, fake_minio):
    """Happy path: NUMBER field answered correctly creates TaskFormFieldValue row."""
    creator_id = actors["creator"]
    executor_id = actors["executor"]

    async with AsyncSessionLocal() as db:
        task_id_val = uuid.uuid4()
        db.add(Task(id=task_id_val, title="t", creator_id=creator_id, status=TaskStatus.IN_PROGRESS))
        await db.flush()
        db.add(TaskAssignee(task_id=task_id_val, user_id=executor_id, status=TaskStatus.IN_PROGRESS))
        ff = TaskFormField(
            task_id=task_id_val,
            field_type=TaskFormFieldType.NUMBER,
            label="Xodimlar soni",
            order=0,
            required=True,
        )
        db.add(ff)
        await db.commit()
        field_id = ff.id

    executor = await _get(executor_id)
    client = await _client_for(executor)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id_val}/responses",
            json={
                "comment": "Bajardim",
                "field_values": [{"field_id": str(field_id), "number_value": 42}],
            },
        )
        assert r.status_code == 201, r.text
        response_id = r.json()["id"]
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(TaskFormFieldValue)
            .where(TaskFormFieldValue.response_id == uuid.UUID(response_id))
        )
        values = rows.scalars().all()
        assert len(values) == 1
        assert values[0].field_id == field_id
        assert float(values[0].number_value) == 42.0


# ---------------------------------------------------------------------------
# Regression: task without form_fields → old submission path unchanged
# ---------------------------------------------------------------------------


async def test_task_without_form_fields_submission_unchanged(actors, fake_minio):
    """A task with no form_fields accepts a plain comment submission — no regressions."""
    creator_id = actors["creator"]
    executor_id = actors["executor"]

    # Task with no form fields
    task_id = await _make_task_with_fields(creator_id, executor_id, form_fields=None)

    executor = await _get(executor_id)
    client = await _client_for(executor)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/responses",
            json={"comment": "Oddiy javob"},
        )
        assert r.status_code == 201, r.text
        assert r.json()["comment"] == "Oddiy javob"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_task_without_form_fields_still_requires_comment_or_attachment(actors, fake_minio):
    """The original _at_least_one validator still fires when there are no form fields."""
    creator_id = actors["creator"]
    executor_id = actors["executor"]

    task_id = await _make_task_with_fields(creator_id, executor_id, form_fields=None)

    executor = await _get(executor_id)
    client = await _client_for(executor)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/responses",
            json={"attachment_ids": []},
        )
        assert r.status_code == 422
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


# ---------------------------------------------------------------------------
# samaradorlik-3vu: Sample file staging endpoint
# ---------------------------------------------------------------------------


async def test_upload_form_field_sample(actors, fake_minio):
    """POST /tasks/form-fields/upload-sample returns minio_key and filename."""
    executor = await _get(actors["executor"])
    client = await _client_for(executor)
    try:
        r = await client.post(
            "/v1/tasks/form-fields/upload-sample",
            files={"file": ("namuna.pdf", b"sample-bytes", "application/pdf")},
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert "minio_key" in body
        assert body["filename"] == "namuna.pdf"
        assert body["minio_key"].startswith("form-field-samples/")
        # The staged bytes are actually in MinIO
        assert body["minio_key"] in fake_minio
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)
