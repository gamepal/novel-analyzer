"""Unit tests for the retry-routing pure helper used by POST /tasks/{id}/retry.

The endpoint itself touches DB / Redis / audit logging, but the routing
decision is a pure function over ``TaskStatus`` and is the most important
piece to lock down — it determines whether user data gets wiped (restart) or
preserved (resume).
"""
import pytest

from app.api.tasks import (
    _RESTART_FROM_BEGINNING_STATUSES,
    _RESUMABLE_STATUSES,
    _STATUS_TO_STAGE,
    decide_retry_action,
)
from app.models.enums import TaskStatus


# ---------------------------------------------------------------------------
# Restart branch — failure statuses must trigger full wipe + republish at B.
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "status",
    [TaskStatus.FAILED, TaskStatus.OVERLIMIT, TaskStatus.QUALITY_ERROR],
)
def test_failure_status_routes_to_restart_at_b(status):
    decision = decide_retry_action(status)
    assert decision == ("restart", "B")


# ---------------------------------------------------------------------------
# Resume branch — in-pipeline statuses preserve data, republish own stage.
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("status", "expected_stage"),
    [
        (TaskStatus.UPLOADED, "B"),
        (TaskStatus.PROCESSING_B, "B"),
        (TaskStatus.PROCESSING_C, "C"),
        (TaskStatus.PROCESSING_D, "D"),
        (TaskStatus.PROCESSING_E, "E"),
        (TaskStatus.PROCESSING_F, "F"),
    ],
)
def test_in_pipeline_status_routes_to_resume_at_own_stage(status, expected_stage):
    decision = decide_retry_action(status)
    assert decision == ("resume", expected_stage)


# ---------------------------------------------------------------------------
# Reject branch — completed tasks must NOT be retryable.
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "status",
    [TaskStatus.DONE, TaskStatus.DONE_DEGRADED],
)
def test_complete_status_returns_none(status):
    assert decide_retry_action(status) is None


# ---------------------------------------------------------------------------
# Invariants on the routing tables — guard against future status additions
# that silently fall into the wrong branch.
# ---------------------------------------------------------------------------

def test_routing_tables_partition_inflight_and_failed():
    # No status appears in both restart-from-beginning and resumable sets.
    assert _RESTART_FROM_BEGINNING_STATUSES.isdisjoint(_RESUMABLE_STATUSES)


def test_status_to_stage_keys_match_resumable_set():
    # Every resumable status must map to a stage; no extra keys allowed.
    assert set(_STATUS_TO_STAGE.keys()) == _RESUMABLE_STATUSES


def test_status_to_stage_values_are_valid_stage_letters():
    assert set(_STATUS_TO_STAGE.values()) <= {"B", "C", "D", "E", "F"}


def test_all_task_statuses_are_routed():
    """Every TaskStatus value must end up in exactly one of the three branches
    (restart / resume / complete). Catches a future enum addition that would
    quietly route to "complete" and surprise the user."""
    completed = {TaskStatus.DONE, TaskStatus.DONE_DEGRADED}
    union = _RESTART_FROM_BEGINNING_STATUSES | _RESUMABLE_STATUSES | completed
    assert union == set(TaskStatus)
