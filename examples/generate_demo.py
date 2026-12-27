"""Generate repeatable fictional listening history; never reads personal data."""

import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

rng = random.Random(42)
FIRST = "Glass Mira Night Atlas Soft Paper Copper Velvet Northern Hollow Salt Silver".split()
SECOND = "Harbour Vale Transit Minor Circuit Lanterns Coast Signal".split()
TITLES = [
    f"{a} {b}"
    for a in ("Slow", "Second", "Distant", "Borrowed", "Quiet", "Last")
    for b in ("Weather", "Light", "Motion", "Letters", "Summer", "Rooms", "Tide")
]
# Listening starts: (hour, weekday chance, weekend chance, most tracks in a row)
SLOTS = ((8, 0.8, 0.1, 9), (12, 0.3, 0.5, 8), (17, 0.7, 0.3, 10), (21, 0.5, 0.65, 18))

artists = [f"{a} {b}" for a in FIRST for b in SECOND]
rng.shuffle(artists)
artists = artists[:60]
catalogue = {artist: rng.sample(TITLES, rng.randint(4, 12)) for artist in artists}
origin = datetime(2023, 11, 6, tzinfo=UTC)
rows = []
for day in range(420):
    date = origin + timedelta(days=day)
    if rng.random() < 0.06 or 270 <= day < 279:  # quiet days and a holiday
        continue
    # The known pool grows over time; favourites stay near the front.
    known = artists[: 14 + day * 46 // 420]
    season = 1.25 if date.month in (11, 12, 1) else 0.85
    for hour, weekday, weekend, most in SLOTS:
        if rng.random() > (weekend if date.weekday() >= 5 else weekday) * season:
            continue
        clock = date + timedelta(hours=hour, minutes=rng.randint(0, 50))
        for _ in range(rng.randint(2, most)):
            artist = rng.choices(known, weights=[1 / (i + 3) for i in range(len(known))])[0]
            songs = catalogue[artist]
            title = rng.choices(songs, weights=[1 / (i + 1) for i in range(len(songs))])[0]
            skipped = rng.random() < 0.12
            played = rng.randint(4_000, 40_000) if skipped else rng.randint(150_000, 290_000)
            clock += timedelta(milliseconds=played, seconds=rng.randint(0, 6))
            rows.append(
                {
                    "ts": clock.isoformat(timespec="seconds"),
                    "ms_played": played,
                    "master_metadata_track_name": title,
                    "master_metadata_album_artist_name": artist,
                    "spotify_track_uri": "spotify:track:demo-"
                    f"{artists.index(artist)}-{TITLES.index(title)}",
                }
            )
output = Path("reports/demo-input.json")
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
print(f"Generated {len(rows)} fictional events in {output}")
