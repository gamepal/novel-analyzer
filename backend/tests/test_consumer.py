import pytest
from unittest.mock import AsyncMock
from app.worker.consumer import route_stage

@pytest.mark.asyncio
async def test_route_stage_calls_handler():
    mock = AsyncMock()
    await route_stage("task-123", "B", {"B": mock})
    mock.assert_called_once_with("task-123")

@pytest.mark.asyncio
async def test_route_stage_unknown_raises():
    with pytest.raises(ValueError, match="Unknown stage: X"):
        await route_stage("task-123", "X", {})
