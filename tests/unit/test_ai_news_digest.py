"""Tests for the AI news digest schedule defaults."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.core.ai_news_digest import (
    AI_NEWS_DIGEST_ANCHOR_AT,
    AI_NEWS_DIGEST_JOB,
    AI_NEWS_DIGEST_PROMPT,
    AI_NEWS_DIGEST_RANK_COUNT,
    AI_NEWS_DIGEST_SCHEDULE,
    RecurringJobSchedule,
)


def test_ai_news_digest_prompt_requests_ranked_top_ten_items() -> None:
    assert AI_NEWS_DIGEST_RANK_COUNT == 10
    assert "top 10 AI news" in AI_NEWS_DIGEST_PROMPT
    assert "most important at the top" in AI_NEWS_DIGEST_PROMPT
    assert AI_NEWS_DIGEST_JOB.prompt == AI_NEWS_DIGEST_PROMPT


def test_schedule_defaults_to_every_five_hours_from_three_am_utc() -> None:
    assert AI_NEWS_DIGEST_SCHEDULE.anchor_at == AI_NEWS_DIGEST_ANCHOR_AT
    assert AI_NEWS_DIGEST_SCHEDULE.interval == timedelta(hours=5)


def test_next_run_before_anchor_is_three_am() -> None:
    after = datetime(2026, 5, 30, 2, 59, tzinfo=UTC)

    assert AI_NEWS_DIGEST_SCHEDULE.next_runs(after, 1) == [
        datetime(2026, 5, 30, 3, 0, tzinfo=UTC)
    ]


def test_next_runs_continue_every_five_hours() -> None:
    after = datetime(2026, 5, 30, 2, 0, tzinfo=UTC)

    assert AI_NEWS_DIGEST_SCHEDULE.next_runs(after, 6) == [
        datetime(2026, 5, 30, 3, 0, tzinfo=UTC),
        datetime(2026, 5, 30, 8, 0, tzinfo=UTC),
        datetime(2026, 5, 30, 13, 0, tzinfo=UTC),
        datetime(2026, 5, 30, 18, 0, tzinfo=UTC),
        datetime(2026, 5, 30, 23, 0, tzinfo=UTC),
        datetime(2026, 5, 31, 4, 0, tzinfo=UTC),
    ]


def test_next_run_is_strictly_after_reference_time() -> None:
    after = datetime(2026, 5, 30, 3, 0, tzinfo=UTC)

    assert AI_NEWS_DIGEST_SCHEDULE.next_runs(after, 1) == [
        datetime(2026, 5, 30, 8, 0, tzinfo=UTC)
    ]


def test_next_run_after_late_evening_rolls_to_four_am() -> None:
    after = datetime(2026, 5, 30, 23, 30, tzinfo=UTC)

    assert AI_NEWS_DIGEST_SCHEDULE.next_runs(after, 1) == [
        datetime(2026, 5, 31, 4, 0, tzinfo=UTC)
    ]


def test_next_runs_preserve_naive_datetimes() -> None:
    after = datetime(2026, 5, 30, 2, 0)

    assert AI_NEWS_DIGEST_SCHEDULE.next_runs(after, 1) == [datetime(2026, 5, 30, 3, 0)]


def test_is_due_matches_scheduled_times_with_tolerance() -> None:
    assert AI_NEWS_DIGEST_SCHEDULE.is_due(
        datetime(2026, 5, 30, 3, 4, tzinfo=UTC), tolerance=timedelta(minutes=5)
    )
    assert AI_NEWS_DIGEST_SCHEDULE.is_due(
        datetime(2026, 5, 30, 7, 56, tzinfo=UTC), tolerance=timedelta(minutes=5)
    )


def test_is_due_rejects_between_scheduled_times() -> None:
    assert not AI_NEWS_DIGEST_SCHEDULE.is_due(
        datetime(2026, 5, 30, 6, 0, tzinfo=UTC), tolerance=timedelta(minutes=5)
    )


def test_is_due_rejects_before_anchor() -> None:
    assert not AI_NEWS_DIGEST_SCHEDULE.is_due(
        datetime(2026, 5, 30, 2, 59, tzinfo=UTC), tolerance=timedelta(minutes=5)
    )


def test_next_runs_rejects_non_positive_count() -> None:
    with pytest.raises(ValueError, match="count must be positive"):
        AI_NEWS_DIGEST_SCHEDULE.next_runs(datetime(2026, 5, 30, 2, 0), 0)


def test_next_runs_rejects_non_positive_interval() -> None:
    schedule = RecurringJobSchedule(anchor_at=AI_NEWS_DIGEST_ANCHOR_AT, interval=timedelta())

    with pytest.raises(ValueError, match="interval must be positive"):
        schedule.next_runs(datetime(2026, 5, 30, 2, 0), 1)


def test_is_due_rejects_negative_tolerance() -> None:
    with pytest.raises(ValueError, match="tolerance must be non-negative"):
        AI_NEWS_DIGEST_SCHEDULE.is_due(
            datetime(2026, 5, 30, 3, 0, tzinfo=UTC), tolerance=-timedelta(minutes=1)
        )
