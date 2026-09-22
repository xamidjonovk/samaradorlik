"""Shared pytest configuration.

The DB-backed tests import the module-level async engine from
app.shared.db.session, so every test and every async fixture must run on ONE
event loop for the whole session — otherwise asyncpg connections created in a
fixture are used from a different loop and raise:

    RuntimeError: ... got Future ... attached to a different loop
    asyncpg.exceptions.InterfaceError: another operation is in progress

pytest-asyncio <1.0 got this via a session-scoped `event_loop` fixture
override. That hook was REMOVED in pytest-asyncio 1.0 — an override is now
silently ignored, which is why the suite regressed. The supported mechanism is
the `asyncio_default_*_loop_scope` settings, set in pytest.ini.
"""

import os

import pytest

#: DB'ga tegadigan testlar uchun. `TEST_DATABASE_URL` berilmagan bo'lsa ular
#: o'tkazib yuboriladi — dashboard_files pipeline testlari (`test_pipeline.py`)
#: shu marker bilan belgilangan.
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

requires_db = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="TEST_DATABASE_URL is not set — see tests/conftest.py",
)
