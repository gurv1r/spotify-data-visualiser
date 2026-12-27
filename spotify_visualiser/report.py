"""Portable reports: deterministic JSON and self-contained HTML with inline SVG."""

import json
import math
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from . import __version__

HOUR = 3_600_000
MINUTE = 60_000
# Not strftime: names must not depend on the host locale.
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
RECENT_YEARS = 3

# Same geometry as docs/logo-mark.svg: listening days stacked into an equaliser.
_MARK_COLUMNS = (2, 4, 3, 1)
MARK = (
    '<svg class="mark" viewBox="0 0 64 64" aria-hidden="true">'
    '<rect width="64" height="64" rx="14" fill="#10201a"/>'
    + "".join(
        f'<rect x="{9 + column * 12}" y="{45 - row * 12}" width="10" height="10" rx="2.5" '
        f'fill="{("#2f9a62", "#4cc283", "#7ce3ab", "#b9f8d5")[row]}"/>'
        for column, height in enumerate(_MARK_COLUMNS)
        for row in range(height)
    )
    + "</svg>"
)

CSS = """
:root{color-scheme:light;--page:#f5f7f5;--card:#fff;--line:#dde4df;--ink:#14201a;--soft:#55645b;
--accent:#1f8a50;--l0:#e8ede9;--l1:#80c39a;--l2:#52ab78;--l3:#24834e;--l4:#0c4f2b;
font-family:system-ui,sans-serif;background:var(--page);color:var(--ink)}
@media screen and (prefers-color-scheme:dark){:root{color-scheme:dark;--page:#0d1210;--card:#141b18;
--line:#28322d;--ink:#eaf2ed;--soft:#9fb0a6;--accent:#4cc283;--l0:#202925;--l1:#24603f;--l2:#30895c;
--l3:#4dbb80;--l4:#94f2be}}
*{box-sizing:border-box;print-color-adjust:exact;-webkit-print-color-adjust:exact}
body{margin:0;line-height:1.5}main{max-width:1080px;margin:auto;padding:40px 24px}
.brand{display:flex;align-items:center;gap:12px;font-weight:600}.mark{width:36px;height:36px}
h1{font-size:clamp(34px,6vw,60px);line-height:1.05;letter-spacing:-.035em;margin:40px 0 12px;font-weight:650}
h2{font-size:19px;margin:0 0 4px;letter-spacing:-.01em}h3{font-size:14px;margin:20px 0 8px}
p{margin:0}.soft,small{color:var(--soft)}.soft{font-size:14px}
.metrics{display:grid;grid-template-columns:repeat(4,1fr);margin:32px 0;border-block:1px solid var(--line)}
.metric{padding:20px 20px 20px 0}.metric+.metric{padding-left:20px;border-left:1px solid var(--line)}
.metric strong{display:block;font-size:30px;font-weight:600;line-height:1.2;letter-spacing:-.02em}
.metric span{font-size:14px;color:var(--soft)}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:24px;margin-bottom:20px;min-width:0}
.columns{display:grid;grid-template-columns:1.15fr 1fr;gap:20px}
.scroll{overflow-x:auto;margin-top:16px}.scroll:focus-visible,summary:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.chart{display:block;width:100%;min-width:680px;height:auto}
.chart text{fill:var(--soft);font:12px system-ui,sans-serif}.chart .peak{fill:var(--ink);font-weight:600}
.grid{stroke:var(--line)}.bar{fill:var(--accent)}.hit{fill:transparent}.slot:hover .bar{opacity:.7}
.out{fill:none;stroke:var(--line)}.l0{fill:var(--l0);background:var(--l0)}.l1{fill:var(--l1);background:var(--l1)}.l2{fill:var(--l2);background:var(--l2)}
.l3{fill:var(--l3);background:var(--l3)}.l4{fill:var(--l4);background:var(--l4)}
rect[class^=l]:hover{stroke:var(--ink);stroke-width:1.5}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;margin-top:14px;font-size:13px;color:var(--soft)}
.legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:10px 8px;border-bottom:1px solid var(--line)}th{color:var(--soft);font-weight:500}
tbody tr:last-child>*{border-bottom:0}.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
td,.artists span{overflow-wrap:anywhere}td.n,.artists .n{overflow-wrap:normal}small{display:block;font-size:13px}
.artists{list-style:none;padding:0;margin:18px 0 0}.artists li{margin-bottom:18px;font-size:14px}
.artists div{display:flex;justify-content:space-between;gap:16px;margin-bottom:6px}
.track{display:block;height:8px;background:var(--l0);border-radius:0 4px 4px 0}
.track b{display:block;height:100%;background:var(--accent);border-radius:0 4px 4px 0}
dl{display:grid;grid-template-columns:repeat(3,1fr);gap:22px 20px;margin:18px 0}dt{font-size:14px;color:var(--soft)}
dd{margin:2px 0 0;font-size:18px;font-weight:600}dd small{font-weight:400}
details{margin-top:16px;font-size:14px}summary{cursor:pointer;color:var(--soft);width:fit-content}
footer{font-size:13px;color:var(--soft);margin-top:28px}
@media(max-width:760px){main{padding:24px 16px}.metrics{grid-template-columns:repeat(2,1fr)}
.metric:nth-child(3){padding-left:0;border-left:0}.metric:nth-child(n+3){border-top:1px solid var(--line)}
.columns{display:block}section{padding:18px}dl{grid-template-columns:1fr 1fr}}
@media print{.columns{display:block}section{break-inside:avoid}.chart{min-width:0}}
"""


def json_report(report: dict[str, Any]) -> str:
    return json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"


def _day(value: date) -> str:
    return f"{value.day} {MONTHS[value.month - 1]} {value.year}"


def _month(value: str) -> str:
    return f"{MONTHS[int(value[5:7]) - 1]} {value[:4]}"


def _duration(milliseconds: float) -> str:
    minutes = round(milliseconds / MINUTE)
    if minutes < 1:
        return "under 1 min" if milliseconds else "0 min"
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f"{rest} min"
    return f"{hours:,} h {rest} min" if rest else f"{hours:,} h"


def _count(value: int, noun: str) -> str:
    return f"{value:,} {noun}{'' if value == 1 else 's'}"


def _scroll(label: str, content: str) -> str:
    # Focusable so keyboard users can scroll a chart wider than the screen.
    return f'<div class="scroll" role="region" aria-label="{label}" tabindex="0">{content}</div>'


def _table(caption: str, headings: list[str], rows: list[list[str]]) -> str:
    head = "".join(
        f'<th scope="col"{" class=n" if i else ""}>{heading}</th>'
        for i, heading in enumerate(headings)
    )
    body = "".join(
        f'<tr><th scope="row">{row[0]}</th>'
        + "".join(f'<td class="n">{cell}</td>' for cell in row[1:])
        + "</tr>"
        for row in rows
    )
    table = f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"
    return f"<details><summary>{caption}</summary>{_scroll(caption, table)}</details>"


def _ticks(peak: float) -> list[float]:
    """Zero-based axis ticks on a 1/2/5 step; the last is at or above the peak."""
    if peak <= 0:
        return [0, 1]
    magnitude = 10 ** math.floor(math.log10(peak / 4))
    step = next(m * magnitude for m in (1, 2, 5, 10) if m * magnitude * 4 >= peak * 0.999999)
    return [i * step for i in range(math.ceil(peak / step - 1e-6) + 1)]


def _columns(label: str, bars: list[tuple[str, str, float, str]]) -> str:
    """Column chart. Each bar is (axis label, period, value, formatted value)."""
    left, top, width, height = 48, 26, 880, 170
    ticks = _ticks(max(value for _, _, value, _ in bars))
    base, slot = top + height, width / len(bars)
    thickness = max(1.0, min(24.0, slot - 2))
    parts = []
    for tick in ticks:
        y = base - tick / ticks[-1] * height
        parts.append(f'<path class="grid" d="M{left} {y:.1f}H{left + width}"/>')
        parts.append(f'<text x="{left - 8}" y="{y + 4:.1f}" text-anchor="end">{tick:,g}</text>')
    peak = max(range(len(bars)), key=lambda i: bars[i][2])
    every = math.ceil(len(bars) / 9)
    for i, (axis, period, value, shown) in enumerate(bars):
        x = left + slot * i
        middle = x + slot / 2
        tall = value / ticks[-1] * height
        radius = min(4.0, thickness / 2, tall)
        parts.append(f'<g class="slot"><title>{period}: {shown}</title>')
        if value:
            parts.append(
                f'<path class="bar" d="M{middle - thickness / 2:.2f} {base}v{radius - tall:.2f}'
                f"q0 {-radius:.2f} {radius:.2f} {-radius:.2f}h{thickness - 2 * radius:.2f}"
                f'q{radius:.2f} 0 {radius:.2f} {radius:.2f}V{base}z"/>'
            )
        parts.append(
            f'<rect class="hit" x="{x:.2f}" y="{top}" width="{slot:.2f}" height="{height}"/></g>'
        )
        if i == peak and value:
            anchor = "start" if middle < 75 else "end" if middle > 880 else "middle"
            parts.append(
                f'<text class="peak" x="{middle:.1f}" y="{base - tall - 7:.1f}" '
                f'text-anchor="{anchor}">{shown}</text>'
            )
        if i % every == 0:
            parts.append(
                f'<text x="{middle:.1f}" y="{base + 20}" text-anchor="middle">{axis}</text>'
            )
    return _scroll(
        label,
        f'<svg class="chart" viewBox="0 0 940 224" role="img" aria-label="{label}">'
        + "".join(parts)
        + "</svg>",
    )


def _trend(daily: list[dict[str, Any]]) -> str:
    """Listening over time, bucketed so any history length stays legible."""
    if not daily:
        return (
            '<h2>Listening over time</h2><p class="soft">No plays match the selected filters.</p>'
        )
    unit = "day" if len(daily) <= 62 else "week" if len(daily) <= 371 else "month"
    totals: dict[date, int] = {}
    for row in daily:
        day = date.fromisoformat(row["date"])
        if unit == "week":
            # Clamped so the first bar is never dated before the data.
            day = max(day - timedelta(days=day.weekday()), date.fromisoformat(daily[0]["date"]))
        elif unit == "month":
            day = day.replace(day=1)
        totals[day] = totals.get(day, 0) + row["milliseconds"]
    scale, name = (HOUR, "Hours") if max(totals.values()) >= 2 * HOUR else (MINUTE, "Minutes")
    bars = []
    for day, total in totals.items():
        month = _month(day.isoformat())
        axis = month if unit == "month" else f"{day.day} {MONTHS[day.month - 1]}"
        period = {"day": _day(day), "week": f"From {_day(day)}", "month": month}[unit]
        bars.append((axis, period, total / scale, _duration(total)))
    partial = "" if unit == "day" else f" The first and last {unit}s can be incomplete."
    return (
        f'<h2>Listening over time</h2><p class="soft">{name} per {unit}.{partial}</p>'
        + _columns(f"{name} listened per {unit}", bars)
        + _table(
            "Show as a table",
            [unit.capitalize(), "Listening time"],
            [[period, shown] for _, period, _, shown in bars],
        )
    )


def _thresholds(values: list[int]) -> list[int]:
    """Upper bounds of the four shades: quartiles, so one marathon does not flatten the rest."""
    ordered = sorted(v for v in values if v > 0)
    if not ordered:
        return []
    return [ordered[math.ceil(len(ordered) * q / 4) - 1] for q in range(1, 5)]


def _level(value: int, bounds: list[int]) -> int:
    if value <= 0:
        return 0
    return next(i for i, bound in enumerate(bounds, 1) if value <= bound)


def _legend(bounds: list[int]) -> str:
    items = ['<span><i class="l0"></i>None</span>']
    previous = 0
    for i, bound in enumerate(bounds, 1):
        if bound > previous:
            items.append(f'<span><i class="l{i}"></i>Up to {_duration(bound)}</span>')
        previous = bound
    return f'<div class="legend">{"".join(items)}</div>'


def _year(year: str, rows: list[dict[str, Any]], bounds: list[int]) -> str:
    offset = date(int(year), 1, 1).weekday()
    recorded = {row["date"]: row["milliseconds"] for row in rows}
    parts = [f'<text x="0" y="{33 + d * 16.5:.1f}">{WEEKDAYS[d]}</text>' for d in (0, 2, 4)]
    for month in range(1, 13):
        week = (date(int(year), month, 1).timetuple().tm_yday - 1 + offset) // 7
        parts.append(f'<text x="{36 + week * 16.5:.1f}" y="13">{MONTHS[month - 1]}</text>')
    for index in range((date(int(year), 12, 31) - date(int(year), 1, 1)).days + 1):
        day = date(int(year), 1, 1) + timedelta(days=index)
        value = recorded.get(day.isoformat())
        place = (
            f'x="{36 + (index + offset) // 7 * 16.5:.1f}" y="{22 + day.weekday() * 16.5:.1f}" '
            'width="14" height="14" rx="3"'
        )
        if value is None:
            parts.append(f'<rect class="out" {place}/>')
        else:
            parts.append(
                f'<rect class="l{_level(value, bounds)}" {place}>'
                f"<title>{_day(day)}: {_duration(value)}</title></rect>"
            )
    total = _duration(sum(row["milliseconds"] for row in rows))
    label = f"Listening on each day of {year}"
    return f'<h3>{year} <span class="soft">{total}</span></h3>' + _scroll(
        label,
        f'<svg class="chart" viewBox="0 0 940 140" role="img" aria-label="{label}">'
        + "".join(parts)
        + "</svg>",
    )


def _calendar(daily: list[dict[str, Any]]) -> str:
    if not daily:
        return ""
    bounds = _thresholds([row["milliseconds"] for row in daily])
    years: dict[str, list[dict[str, Any]]] = {}
    for row in daily:
        years.setdefault(row["date"][:4], []).append(row)
    charts = [_year(year, rows, bounds) for year, rows in reversed(years.items())]
    older = charts[RECENT_YEARS:]
    return (
        '<section><h2>Every day</h2><p class="soft">One square per day; stronger colour means '
        "more listening. Shades split listening days into four equal groups. "
        "Outlined days fall outside the data.</p>"
        + "".join(charts[:RECENT_YEARS])
        + _legend(bounds)
        + (
            f"<details><summary>Show {_count(len(older), 'earlier year')}</summary>"
            f"{''.join(older)}</details>"
            if older
            else ""
        )
        + "</section>"
    )


def _heatmap(grid: list[list[int]]) -> str:
    bounds = _thresholds([value for row in grid for value in row])
    parts = [f'<text x="{42 + h * 37}" y="16">{h:02d}:00</text>' for h in range(0, 24, 3)]
    for day, label in enumerate(WEEKDAYS):
        parts.append(f'<text x="0" y="{41 + day * 26}">{label}</text>')
        for hour, value in enumerate(grid[day]):
            parts.append(
                f'<rect class="l{_level(value, bounds)}" x="{42 + hour * 37}" y="{26 + day * 26}" '
                f'width="35" height="24" rx="3">'
                f"<title>{label} {hour:02d}:00: {_duration(value)}</title></rect>"
            )
    label = "Listening time by weekday and hour"
    return (
        _scroll(
            label,
            f'<svg class="chart" viewBox="0 0 940 210" role="img" aria-label="{label}">'
            + "".join(parts)
            + "</svg>",
        )
        + _legend(bounds)
        + _table(
            "Show as a table (minutes)",
            ["Hour", *WEEKDAYS],
            [
                [f"{hour:02d}:00", *(f"{grid[day][hour] / MINUTE:,.0f}" for day in range(7))]
                for hour in range(24)
            ],
        )
    )


def _discovery(monthly: list[dict[str, Any]]) -> str:
    if len(monthly) < 3:
        return ""
    bars = [
        (
            _month(row["month"]),
            _month(row["month"]),
            float(row["new_artists"]),
            _count(row["new_artists"], "new artist"),
        )
        for row in monthly
    ]
    return (
        '<section><h2>New artists</h2><p class="soft">Artists by the month they first appear in '
        "the selected plays. The opening months run high because everything is new.</p>"
        + _columns("New artists per month", bars)
        + _table(
            "Show as a table",
            ["Month", "New artists", "Plays", "Listening time"],
            [
                [
                    _month(row["month"]),
                    f"{row['new_artists']:,}",
                    f"{row['plays']:,}",
                    _duration(row["milliseconds"]),
                ]
                for row in monthly
            ],
        )
        + "</section>"
    )


def _facts(report: dict[str, Any]) -> str:
    s, highlights = report["summary"], report["highlights"]
    facts = []
    if (busiest := highlights["busiest_day"]) is not None:
        when = _day(date.fromisoformat(busiest["date"]))
        facts.append(("Busiest day", when, _duration(busiest["milliseconds"])))
    if (session := highlights["longest_session"]) is not None:
        zone = ZoneInfo(report["parameters"]["timezone"])
        when = _day(datetime.fromisoformat(session["start"]).astimezone(zone).date())
        detail = f"{when}, {_count(session['plays'], 'play')}"
        facts.append(("Longest session", _duration(session["milliseconds"]), detail))
    if (began := highlights["longest_streak_start"]) is not None:
        length = _count(s["longest_streak_days"], "day")
        facts.append(("Longest streak", length, f"from {_day(date.fromisoformat(began))}"))
    if s["active_days"]:
        average = _duration(s["milliseconds"] / s["active_days"])
        facts.append(("Average listening day", average, "mean over days with plays"))
    facts.append(("Top artist", f"{s['top_artist_share']:.1%}", "of listening time"))
    facts.append(("Artist variety", f"{s['effective_artists']:.1f}", "effective artists"))
    return "".join(
        f"<div><dt>{name}</dt><dd>{value}<small>{detail}</small></dd></div>"
        for name, value, detail in facts
    )


def html_report(report: dict[str, Any]) -> str:
    s, audit, params = report["summary"], report["audit"], report["parameters"]
    if s["first_date"]:
        first, last = (date.fromisoformat(s[k]) for k in ("first_date", "last_date"))
        span = f"{_day(first)} to {_day(last)}"
    else:
        span = "No dates"
    headline = f"{s['hours']:,.0f} hours of music" if s["hours"] >= 10 else "Your listening history"
    metrics = "".join(
        f'<div class="metric"><strong>{value:,}</strong><span>{label}</span></div>'
        for value, label in (
            (s["plays"], "plays"),
            (s["unique_tracks"], "tracks"),
            (s["unique_artists"], "artists"),
            (s["active_days"], f"of {s['calendar_days']:,} days with music"),
        )
    )
    tracks = "".join(
        f'<tr><td class="n">{i}</td><td>{escape(r["track"])}<small>{escape(r["artist"])}</small></td>'
        f'<td class="n">{r["plays"]:,}</td><td class="n">{r["milliseconds"] / MINUTE:,.0f}</td></tr>'
        for i, r in enumerate(report["tracks"], 1)
    )
    peak = max((r["milliseconds"] for r in report["artists"]), default=0) or 1
    artists = "".join(
        f"<li><div><span>{escape(r['artist'])}</span>"
        f'<span class="n">{_duration(r["milliseconds"])}</span></div>'
        f'<span class="track"><b style="width:{r["milliseconds"] / peak * 100:.2f}%"></b></span></li>'
        for r in report["artists"]
    )
    diagnostics = "".join(f"<li>{escape(e)}</li>" for e in audit["examples"])
    zone = escape(params["timezone"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Listening report · Spotify Data Visualiser</title>
<style>{CSS}</style></head><body><main>
<div class="brand">{MARK}Spotify Data Visualiser</div>
<h1>{headline}</h1><p class="soft">{span} · {zone} time</p>
<div class="metrics">{metrics}</div>
<section>{_trend(report["daily"])}</section>
{_calendar(report["daily"])}
<div class="columns"><section><h2>Top tracks</h2><p class="soft">Ranked by minutes played.</p>
<table><thead><tr><th scope="col" class="n">#</th><th scope="col">Track</th><th scope="col" class="n">Plays</th>
<th scope="col" class="n">Minutes</th></tr></thead><tbody>{tracks}</tbody></table></section>
<section><h2>Top artists</h2><p class="soft">Ranked by listening time.</p><ul class="artists">{artists}</ul></section></div>
<section><h2>When you listen</h2><p class="soft">Total time by weekday and hour, {zone} time.</p>
{_heatmap(report["weekday_hour_ms"])}</section>
{_discovery(report["monthly"])}
<section><h2>Records and habits</h2><dl>{_facts(report)}</dl>
<p class="soft">Effective artists is 2 raised to the Shannon entropy of artist play counts: the number of equally
played artists that would give the same variety. {_count(s["session_count"], "session")} inferred, split where playback
stops for more than {params["session_gap_minutes"]} minutes. Overlapping device activity is not removed.</p></section>
<section><h2>About this data</h2><p class="soft">{_count(audit["files"], "file")}, {_count(audit["rows"], "row")} read:
{audit["accepted"]:,} plays accepted before filters, {audit["invalid"]:,} invalid,
{audit["non_music"]:,} non-music, {audit["duplicates"]:,} duplicates removed.
Minimum duration {params["min_ms"]:,} ms. Dates: {escape(str(params["start"] or "first play"))} to {escape(str(params["end"] or "last play"))}.
A play counts in full towards the day and hour it ended.</p>
{f'<ul class="soft">{diagnostics}</ul>' if diagnostics else ""}</section>
<footer>Generated offline by Spotify Data Visualiser {__version__}. No scripts, network requests or tracking.
Not affiliated with Spotify.</footer>
</main></body></html>"""


def write_report(report: dict[str, Any], output: Path, format: str) -> None:
    content = html_report(report) if format == "html" else json_report(report)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(content, encoding="utf-8")
