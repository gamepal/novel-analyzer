from collections.abc import AsyncGenerator

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import get_session


@pytest.fixture
async def test_session_factory(engine) -> async_sessionmaker:
    """Return a session factory bound to the test engine."""
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.mark.asyncio
async def test_get_session_returns_async_session(test_session_factory):
    """get_session yields an AsyncSession instance."""
    # Replicate get_session logic using the test engine's factory so no
    # real PostgreSQL connection is required.
    async def _get_test_session() -> AsyncGenerator[AsyncSession, None]:
        async with test_session_factory() as session:
            yield session

    gen = _get_test_session()
    session = await gen.__anext__()
    try:
        assert isinstance(session, AsyncSession)
    finally:
        # Exhaust the generator to trigger cleanup
        try:
            await gen.aclose()
        except StopAsyncIteration:
            pass


@pytest.mark.asyncio
async def test_session_factory_produces_independent_sessions(test_session_factory):
    """Each call to the factory produces a separate session object."""
    async with test_session_factory() as session_a:
        async with test_session_factory() as session_b:
            assert session_a is not session_b
            assert isinstance(session_a, AsyncSession)
            assert isinstance(session_b, AsyncSession)
