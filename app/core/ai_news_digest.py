"""Scheduling defaults for the top-10 AI news digest job.

The application does not fetch news directly, but this module captures the
job cadence and prompt contract in one reusable place so GitHub Actions,
workers, or external automation can ask for due times consistently.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import floor

AI_NEWS_DIGEST_JOB_NAME = "ai-news-top-10"
AI_NEWS_DIGEST_PROMPT = (
    "List the top 10 AI news stories and rank them with the most important at the top."
)
AI_NEWS_DIGEST_RANK_COUNT = 10
AI_NEWS_DIGEST_ANCHOR_AT = datetime(2026, 5, 30, 3, 0, tzinfo=UTC)
AI_NEWS_DIGEST_DUE_TOLERANCE = timedelta(minutes=5)


@dataclass(frozen=True)
class RecurringJobSchedule:
    """Fixed-interval schedule anchored to a specific datetime.

    The cadence is a true fixed interval, not a daily cron expression. With a
    2026-05-30 03:00 UTC anchor and a five-hour interval, the run sequence is
    03:00, 08:00, 13:00, 18:00, 23:00, 04:00 the next day, and so on.

    Attributes:
        anchor_at: First known run datetime for the schedule.
        interval: Positive interval between consecutive runs.
    """

    anchor_at: datetime
    interval: timedelta

    def next_runs(self, after: datetime, count: int) -> list[datetime]:
        """Return the next ``count`` run datetimes strictly after ``after``.

        Args:
            after: Reference datetime. Naive inputs produce naive outputs;
                timezone-aware inputs preserve the same ``tzinfo``.
            count: Number of upcoming runs to return. Must be positive.

        Returns:
            Ordered upcoming run datetimes.

        Raises:
            ValueError: If ``count`` is not positive or ``interval`` is not
                greater than zero seconds.
        """
        if count <= 0:
            raise ValueError("count must be positive")

        interval_seconds = self._interval_seconds()
        anchor = self._anchor_for(after)
        if after < anchor:
            first_run = anchor
        else:
            elapsed_seconds = (after - anchor).total_seconds()
            completed_intervals = floor(elapsed_seconds / interval_seconds) + 1
            first_run = anchor + (self.interval * completed_intervals)

        return [first_run + (self.interval * offset) for offset in range(count)]

    def is_due(self, now: datetime, tolerance: timedelta = AI_NEWS_DIGEST_DUE_TOLERANCE) -> bool:
        """Return whether ``now`` is close enough to a scheduled run time.

        GitHub Actions cron cannot express a true five-hour interval that rolls
        through midnight, so the workflow wakes up hourly and this guard decides
        whether the digest should actually run.
        """
        if tolerance < timedelta():
            raise ValueError("tolerance must be non-negative")
        if now < self._anchor_for(now):
            return False

        interval_seconds = self._interval_seconds()
        anchor = self._anchor_for(now)
        elapsed_seconds = (now - anchor).total_seconds()
        seconds_after_previous_run = elapsed_seconds % interval_seconds
        seconds_before_next_run = interval_seconds - seconds_after_previous_run
        tolerance_seconds = tolerance.total_seconds()
        return (
            seconds_after_previous_run <= tolerance_seconds
            or seconds_before_next_run <= tolerance_seconds
        )

    def _anchor_for(self, value: datetime) -> datetime:
        """Return an anchor with timezone semantics matching ``value``."""
        if value.tzinfo is None:
            return self.anchor_at.replace(tzinfo=None)
        if self.anchor_at.tzinfo is None:
            return self.anchor_at.replace(tzinfo=value.tzinfo)
        return self.anchor_at.astimezone(value.tzinfo)

    def _interval_seconds(self) -> float:
        """Return the validated interval length in seconds."""
        interval_seconds = self.interval.total_seconds()
        if interval_seconds <= 0:
            raise ValueError("interval must be positive")
        return interval_seconds


AI_NEWS_DIGEST_SCHEDULE = RecurringJobSchedule(
    anchor_at=AI_NEWS_DIGEST_ANCHOR_AT,
    interval=timedelta(hours=5),
)


@dataclass(frozen=True)
class NewsDigestJobConfig:
    """Declarative configuration for the AI news digest job."""

    name: str
    prompt: str
    rank_count: int
    schedule: RecurringJobSchedule


AI_NEWS_DIGEST_JOB = NewsDigestJobConfig(
    name=AI_NEWS_DIGEST_JOB_NAME,
    prompt=AI_NEWS_DIGEST_PROMPT,
    rank_count=AI_NEWS_DIGEST_RANK_COUNT,
    schedule=AI_NEWS_DIGEST_SCHEDULE,
)
