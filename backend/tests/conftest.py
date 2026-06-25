import asyncio
import pytest


# Session-scoped loop so asyncpg connections created in fixtures are reusable
# across test functions. Without this, pytest-asyncio gives each test a fresh
# loop and asyncpg raises InterfaceError on pooled connections.
@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()
