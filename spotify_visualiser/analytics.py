"""Pure analytical core: no filesystem, network, or presentation dependencies."""

import math
from collections import Counter
from dataclasses import asdict
from datetime import date, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from .models import Dataset, Play


def _streak(days: list[date]) -> tuple[int, date | None]:
    """Length and first day of the longest run; the earliest run wins a tie."""
    longest = current = 0
    began: date | None = None
    previous: date | None = None
    for day in days:
        adjacent = previous is not None and day - previous == timedelta(days=1)
        current = current + 1 if adjacent else 1
        if current > longest:
            longest, began = current, day - timedelta(days=current - 1)
        previous = day
    return longest, began


def _monthly(
    trend: list[dict[str, Any]], plays: Counter[str], first_heard: dict[str, date]
) -> list[dict[str, Any]]:
    """Calendar months spanned by the daily series, including silent ones."""
    milliseconds: Counter[str] = Counter()
    months: dict[str, None] = {}
    for row in trend:
        month = row["date"][:7]
        months[month] = None
        milliseconds[month] += row["milliseconds"]
    discovered = Counter(day.isoformat()[:7] for day in first_heard.values())
    return [
        {
            "month": month,
            "milliseconds": milliseconds[month],
            "plays": plays[month],
            "new_artists": discovered[month],
        }
        for month in months
    ]


def analyse(
    dataset: Dataset,
    *,
    timezone: str = "UTC",
    start: date | None = None,
    end: date | None = None,
    min_ms: int = 0,
    session_gap_minutes: int = 30,
    top: int = 10,
) -> dict[str, Any]:
    if min_ms < 0 or session_gap_minutes < 0 or top < 1:
        raise ValueError("Thresholds must be non-negative and top must be positive")
    if start is not None and end is not None and start > end:
        raise ValueError("Start date must be on or before end date")
    zone = ZoneInfo(timezone)
    plays = [
        p
        for p in dataset.plays
        if p.milliseconds >= min_ms
        and (start is None or p.ended_at.astimezone(zone).date() >= start)
        and (end is None or p.ended_at.astimezone(zone).date() <= end)
    ]
    track_ms: Counter[tuple[str, str]] = Counter()
    track_count: Counter[tuple[str, str]] = Counter()
    artist_ms: Counter[str] = Counter()
    artist_count: Counter[str] = Counter()
    daily: Counter[str] = Counter()
    month_count: Counter[str] = Counter()
    first_heard: dict[str, date] = {}
    hourly = [[0 for _ in range(24)] for _ in range(7)]
    for play in plays:
        key = (play.track, play.artist)
        track_ms[key] += play.milliseconds
        track_count[key] += 1
        artist_ms[play.artist] += play.milliseconds
        artist_count[play.artist] += 1
        local = play.ended_at.astimezone(zone)
        day = local.date()
        daily[day.isoformat()] += play.milliseconds
        month_count[day.isoformat()[:7]] += 1
        first_heard[play.artist] = min(first_heard.get(play.artist, day), day)
        hourly[local.weekday()][local.hour] += play.milliseconds
    days = sorted(date.fromisoformat(d) for d in daily)
    trend: list[dict[str, Any]] = []
    if days:
        for offset in range((days[-1] - days[0]).days + 1):
            day = days[0] + timedelta(days=offset)
            trend.append({"date": day.isoformat(), "milliseconds": daily[day.isoformat()]})
    sessions = _sessions(plays, session_gap_minutes)
    streak, streak_start = _streak(days)
    entropy = -sum((n / len(plays)) * math.log2(n / len(plays)) for n in artist_count.values())
    total = sum(p.milliseconds for p in plays)
    return {
        "schema_version": 1,
        "parameters": {
            "timezone": timezone,
            "start": str(start) if start else None,
            "end": str(end) if end else None,
            "min_ms": min_ms,
            "session_gap_minutes": session_gap_minutes,
            "top": top,
        },
        "audit": asdict(dataset.audit),
        "summary": {
            "plays": len(plays),
            "milliseconds": total,
            "hours": total / 3_600_000,
            "unique_tracks": len(track_ms),
            "unique_artists": len(artist_ms),
            "active_days": len(days),
            "calendar_days": len(trend),
            "longest_streak_days": streak,
            "artist_entropy_bits": entropy,
            "effective_artists": 2**entropy if plays else 0.0,
            "top_artist_share": max(artist_ms.values(), default=0) / total if total else 0.0,
            "session_count": len(sessions),
            "first_date": days[0].isoformat() if days else None,
            "last_date": days[-1].isoformat() if days else None,
        },
        "highlights": {
            # max() keeps the first of equals, so ties resolve to the earliest.
            "busiest_day": max(trend, key=lambda d: d["milliseconds"], default=None),
            "longest_session": max(sessions, key=lambda s: s["milliseconds"], default=None),
            "longest_streak_start": streak_start.isoformat() if streak_start else None,
        },
        "tracks": [
            {"track": t, "artist": a, "milliseconds": track_ms[t, a], "plays": track_count[t, a]}
            for t, a in sorted(track_ms, key=lambda k: (-track_ms[k], k))[:top]
        ],
        "artists": [
            {"artist": a, "milliseconds": artist_ms[a], "plays": artist_count[a]}
            for a in sorted(artist_ms, key=lambda k: (-artist_ms[k], k))[:top]
        ],
        "daily": trend,
        "monthly": _monthly(trend, month_count, first_heard),
        "weekday_hour_ms": hourly,
        "sessions": sessions,
    }


def _sessions(plays: list[Play], gap_minutes: int) -> list[dict[str, Any]]:
    # Infer intervals so long songs do not create false session breaks.
    intervals = sorted(
        (
            (p.ended_at - timedelta(milliseconds=p.milliseconds), p.ended_at, p.milliseconds)
            for p in plays
        ),
        key=lambda interval: interval[0],
    )
    sessions: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    last_end = None
    for began, ended, duration in intervals:
        if last_end is None or began - last_end > timedelta(minutes=gap_minutes):
            current = {
                "start": began.isoformat(),
                "end": ended.isoformat(),
                "plays": 0,
                "milliseconds": 0,
            }
            sessions.append(current)
        assert current is not None
        last_end = max(last_end, ended) if last_end is not None else ended
        current["end"] = last_end.isoformat()
        current["plays"] += 1
        current["milliseconds"] += duration
    return sessions
