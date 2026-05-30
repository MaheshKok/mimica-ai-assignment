"""Exit 0 when the AI news digest is due, otherwise exit 78 to skip."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.ai_news_digest import (  # noqa: E402
    AI_NEWS_DIGEST_DUE_TOLERANCE,
    AI_NEWS_DIGEST_SCHEDULE,
)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point used by GitHub Actions."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--now", type=str, help="Override current UTC time, ISO-8601.")
    parser.add_argument(
        "--tolerance-minutes",
        type=int,
        default=int(AI_NEWS_DIGEST_DUE_TOLERANCE.total_seconds() / 60),
    )
    args = parser.parse_args(argv)

    now = datetime.now(UTC) if args.now is None else datetime.fromisoformat(args.now)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    now = now.astimezone(UTC)

    if AI_NEWS_DIGEST_SCHEDULE.is_due(now, tolerance=timedelta(minutes=args.tolerance_minutes)):
        print(f"AI news digest is due at {now.isoformat()}.")
        return 0

    next_run = AI_NEWS_DIGEST_SCHEDULE.next_runs(now, 1)[0]
    print(f"AI news digest is not due at {now.isoformat()}; next run is {next_run.isoformat()}.")
    return 78


if __name__ == "__main__":
    sys.exit(main())
