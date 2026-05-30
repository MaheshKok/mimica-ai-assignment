"""Generate the top-10 AI news digest for scheduled automation.

The script is intentionally dependency-light. It pulls public RSS feeds,
uses a deterministic keyword/source/recency score to rank AI-related stories,
and writes a Markdown digest to ``data/ai_news_digest.md``. GitHub Actions
commits that file so the result is visible in the repository after each run.
"""

from __future__ import annotations

import argparse
import email.utils
import html
import re
import sys
import urllib.request
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.ai_news_digest import (  # noqa: E402
    AI_NEWS_DIGEST_JOB,
    AI_NEWS_DIGEST_RANK_COUNT,
)

OUTPUT_PATH = Path("data/ai_news_digest.md")
REQUEST_TIMEOUT_SECONDS = 20
LOOKBACK_HOURS = 48

RSS_FEEDS = (
    "https://news.google.com/rss/search?q=artificial%20intelligence%20OR%20OpenAI%20OR%20Anthropic%20OR%20AI%20chips%20when:2d&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=generative%20AI%20OR%20machine%20learning%20when:2d&hl=en-US&gl=US&ceid=US:en",
    "https://www.technologyreview.com/topic/artificial-intelligence/feed/",
    "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    "https://venturebeat.com/category/ai/feed/",
)

IMPORTANT_KEYWORDS: dict[str, int] = {
    "regulation": 10,
    "law": 9,
    "lawsuit": 9,
    "security": 9,
    "safety": 9,
    "chip": 8,
    "gpu": 8,
    "model": 8,
    "openai": 8,
    "anthropic": 8,
    "google": 7,
    "microsoft": 7,
    "nvidia": 7,
    "meta": 7,
    "apple": 6,
    "agent": 6,
    "robot": 6,
    "funding": 5,
    "research": 5,
    "startup": 4,
}

SOURCE_WEIGHTS: dict[str, int] = {
    "MIT Technology Review": 8,
    "The Verge": 7,
    "VentureBeat": 6,
}


@dataclass(frozen=True)
class NewsItem:
    """A normalized AI news story candidate."""

    title: str
    link: str
    source: str
    published_at: datetime | None
    summary: str


def fetch_feed(url: str) -> bytes:
    """Fetch an RSS/Atom feed URL."""
    request = urllib.request.Request(url, headers={"User-Agent": "mimica-ai-news-digest/1.0"})
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        return cast("bytes", response.read())


def parse_feed(raw: bytes, fallback_source: str) -> list[NewsItem]:
    """Parse RSS or Atom XML bytes into normalized news items."""
    root = ElementTree.fromstring(raw)
    items = root.findall(".//item")
    if items:
        return [_parse_rss_item(item, fallback_source) for item in items]

    ns = {"atom": "http://www.w3.org/2005/Atom"}
    return [
        _parse_atom_entry(entry, fallback_source) for entry in root.findall(".//atom:entry", ns)
    ]


def _parse_rss_item(item: ElementTree.Element, fallback_source: str) -> NewsItem:
    title = _text(item, "title")
    return NewsItem(
        title=title,
        link=_text(item, "link"),
        source=_source(item, fallback_source),
        published_at=_parse_datetime(_text(item, "pubDate")),
        summary=_clean_text(_text(item, "description")),
    )


def _parse_atom_entry(entry: ElementTree.Element, fallback_source: str) -> NewsItem:
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    link_el = entry.find("atom:link", ns)
    link = "" if link_el is None else link_el.attrib.get("href", "")
    published = _find_atom_text(entry, "published") or _find_atom_text(entry, "updated")
    return NewsItem(
        title=_find_atom_text(entry, "title"),
        link=link,
        source=fallback_source,
        published_at=_parse_datetime(published),
        summary=_clean_text(_find_atom_text(entry, "summary")),
    )


def collect_news(now: datetime) -> list[NewsItem]:
    """Collect, de-duplicate, and time-filter news from all configured feeds."""
    cutoff = now - timedelta(hours=LOOKBACK_HOURS)
    by_title: dict[str, NewsItem] = {}
    failures: list[str] = []

    for url in RSS_FEEDS:
        try:
            for item in parse_feed(fetch_feed(url), fallback_source=_feed_name(url)):
                if not item.title or not item.link:
                    continue
                if item.published_at is not None and item.published_at < cutoff:
                    continue
                key = _dedupe_key(item.title)
                existing = by_title.get(key)
                if existing is None:
                    by_title[key] = item
                else:
                    # Keep higher-quality source; use latest published_at as tiebreaker
                    item_weight = _source_weight(item.source)
                    existing_weight = _source_weight(existing.source)
                    if item_weight > existing_weight:
                        by_title[key] = item
                    elif item_weight == existing_weight:
                        if item.published_at is not None and existing.published_at is not None:
                            if item.published_at > existing.published_at:
                                by_title[key] = item
                        elif item.published_at is not None:
                            by_title[key] = item
        except (ElementTree.ParseError, OSError) as exc:
            failures.append(f"- {url}: {exc}")

    if not by_title:
        detail = "\n".join(failures) if failures else "No AI news items found."
        raise RuntimeError(f"Unable to collect AI news.\n{detail}")

    return list(by_title.values())


def rank_news(
    items: list[NewsItem], now: datetime, limit: int = AI_NEWS_DIGEST_RANK_COUNT
) -> list[NewsItem]:
    """Rank news items by source quality, impact keywords, and recency."""
    return sorted(items, key=lambda item: _score(item, now), reverse=True)[:limit]


def write_digest(items: list[NewsItem], now: datetime, output_path: Path = OUTPUT_PATH) -> None:
    """Write the ranked digest to a Markdown file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    local_now = now.astimezone(ZoneInfo("America/New_York"))
    lines = [
        "# Top 10 AI News",
        "",
        f"Generated: {local_now:%Y-%m-%d %H:%M %Z}",
        f"Job: `{AI_NEWS_DIGEST_JOB.name}`",
        f"Prompt: {AI_NEWS_DIGEST_JOB.prompt}",
        "",
    ]
    for index, item in enumerate(items, start=1):
        published = "unknown time"
        if item.published_at is not None:
            published = item.published_at.astimezone(ZoneInfo("America/New_York")).strftime(
                "%Y-%m-%d %H:%M %Z"
            )
        summary = f" — {_truncate(item.summary, 180)}" if item.summary else ""
        lines.append(f"{index}. [{item.title}]({item.link})")
        lines.append(f"   - Source: {item.source}; published: {published}{summary}")

    output_path.write_text("\n".join(lines) + "\n")


def _score(item: NewsItem, now: datetime) -> tuple[float, str]:
    text = f"{item.title} {item.summary}".lower()
    keyword_score = sum(weight for keyword, weight in IMPORTANT_KEYWORDS.items() if keyword in text)
    source_score = SOURCE_WEIGHTS.get(item.source, 3)
    recency_score = 0.0
    if item.published_at is not None:
        age_hours = max((now - item.published_at).total_seconds() / 3600, 0)
        recency_score = max(0.0, 24.0 - min(age_hours, 24.0))
    return (keyword_score + source_score + recency_score, item.title)


def _text(parent: ElementTree.Element, tag: str) -> str:
    child = parent.find(tag)
    return "" if child is None or child.text is None else _clean_text(child.text)


def _find_atom_text(parent: ElementTree.Element, tag: str) -> str:
    child = parent.find(f"{{http://www.w3.org/2005/Atom}}{tag}")
    return "" if child is None or child.text is None else _clean_text(child.text)


def _source(item: ElementTree.Element, fallback: str) -> str:
    source = _text(item, "source")
    if source:
        return source
    title = _text(item, "title")
    if " - " in title:
        return title.rsplit(" - ", maxsplit=1)[-1]
    return fallback


def _parse_datetime(value: str) -> datetime | None:
    if not value:
        return None
    try:
        # First attempt ISO-8601/RFC3339 parsing
        normalized = value.replace("Z", "+00:00") if value.endswith("Z") else value
        parsed = datetime.fromisoformat(normalized)
    except (TypeError, ValueError):
        # Fall back to RFC 2822 format
        try:
            parsed = email.utils.parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _clean_text(value: str) -> str:
    without_tags = re.sub(r"<[^>]+>", " ", html.unescape(value))
    return " ".join(without_tags.split())


def _dedupe_key(title: str) -> str:
    return re.sub(r"\W+", " ", title.lower()).strip()


def _source_weight(source: str) -> int:
    """Return a source weight for quality comparison, higher is better."""
    return SOURCE_WEIGHTS.get(source, 3)


def _feed_name(url: str) -> str:
    host = url.split("/", maxsplit=3)[2]
    return host.removeprefix("www.")


def _truncate(value: str, max_length: int) -> str:
    if len(value) <= max_length:
        return value
    return value[: max_length - 1].rstrip() + "…"


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    parser.add_argument("--now", type=str, help="Override current UTC time, ISO-8601.")
    args = parser.parse_args(argv)

    now = datetime.now(UTC) if args.now is None else datetime.fromisoformat(args.now)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    now = now.astimezone(UTC)

    ranked = rank_news(collect_news(now), now)
    write_digest(ranked, now, args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
