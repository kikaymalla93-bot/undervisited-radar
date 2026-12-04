#!/usr/bin/env python3
"""Undervisited Radar: rank the games most likely to pass 100,000 visits.

Reads one snapshot ({"snapshot_date": ..., "games": [...]}) and writes a
ranked list of at most 10 eligible game ids (visits < 25,000), likeliest
first, as {"ranked": [...]}.

How it ranks a game (built and checked on the kit's 12 practice snapshots):

- One-day spikes lie. A single day far above the rest of a game's own
  14 days is replaced by that game's median day before anything else is
  measured, so a spike that fades within days cannot carry a pick.
- Two growth rates are measured on the cleaned daily visits (log scale):
  the slope over the first half of the window and the slope over the
  second half. Breakouts cluster where the early slope is around
  0.10-0.20 per day: slower games rarely get there in 30 days, and much
  steeper ones are usually launches that fizzle. Each slope is scored by
  a bell centred on 0.20, so both too-flat and too-steep games fall away.
- Level matters too: the median of the last 7 cleaned days, scored by a
  bell centred on log10(level) = 2.9 (roughly 800 visits a day). Games
  below ~100 a day need a miracle; games above ~1,500 a day almost never
  break out in the practice data.
- Staying power, noisily, shows in the share of visits that became
  favorites: the score is multiplied by (1 + 5 * favorites / visits).
- Weeks are not all alike. In a week where nothing broke out, the whole
  platform's daily visits are flat or falling, while in a week with
  breakouts the platform drifts up. The program measures the drift of
  the platform's total daily visits; when it is below 0.010 per day
  (log scale) it answers with an empty list instead of guessing.
- The list is cut by quality, not by a fixed length: only games scoring
  at least half as much as the best game are listed, at most 10. In a
  quiet week that is a short list; in a viral week it is a full one.

Python 3.13, standard library only, deterministic: the same snapshot
always produces the same bytes.
"""

import json
import math
import os
import sys

ELIGIBLE_VISITS = 25000
MAX_PICKS = 10
# Platform drift (log slope of total daily visits) below this: no breakout
# week, answer with an empty list.
QUIET_DRIFT = 0.010
# List only games scoring at least this fraction of the best game.
RELATIVE_CUT = 0.5


def clean_series(daily):
    """Replace one-day spikes (over 5x the game's own median day) by the median."""
    n = len(daily)
    if n == 0:
        return []
    ordered = sorted(daily)
    median = float(ordered[n // 2])
    if median == 0:
        nonzero = [v for v in daily if v > 0]
        if not nonzero:
            return [0.0] * n
        median = float(sorted(nonzero)[len(nonzero) // 2])
        if median == 0:
            median = 1.0
    return [median if v > 5.0 * median else float(v) for v in daily]


def log_slope(values):
    """Least-squares slope of log(values) against day index."""
    n = len(values)
    if n < 2:
        return 0.0
    mean_x = (n - 1) / 2.0
    mean_y = sum(values) / n
    num = 0.0
    den = 0.0
    for i, y in enumerate(values):
        dx = i - mean_x
        num += dx * (y - mean_y)
        den += dx * dx
    return num / den if den else 0.0


def bell(x, centre, width):
    """Gaussian bell, 1 at the centre, falling off with distance."""
    d = (x - centre) / width
    return math.exp(-0.5 * d * d)


def game_score(game):
    """How likely this game is to pass 100,000 visits in the next 30 days."""
    daily = game.get("daily_visits") or []
    cleaned = clean_series(daily)
    n = len(cleaned)
    if n == 0:
        return 0.0
    logs = [math.log(v + 1.0) for v in cleaned]

    # Current level: median of the last 7 cleaned days (mean of the last
    # few nonzero days when the median is 0, i.e. a very new launch).
    last = cleaned[-7:]
    ordered = sorted(last)
    level = float(ordered[len(ordered) // 2])
    if level == 0:
        nonzero = [v for v in last if v > 0]
        level = sum(nonzero) / len(nonzero) if nonzero else 0.0

    half = n // 2
    early = log_slope(logs[:half]) if half >= 3 else 0.0
    recent = log_slope(logs[half:]) if n - half >= 3 else 0.0

    visits = game.get("visits") or 0
    favorites = game.get("favorites") or 0
    fav_ratio = favorites / visits if visits > 0 else 0.0

    # A launch ramp can make the first-half slope huge without meaning the
    # game fizzles: when recent growth is still healthy, judge the early
    # slope as if it were 0.35 at most. A steep early slope followed by
    # fading recent growth still scores ~0, as before.
    early_for_bell = min(early, 0.35) if recent >= 0.05 else early
    # A game that did not exist in the first half of the window has no
    # meaningful recent log-slope: it jumps from 0 to ~1,000 visits, so
    # the slope explodes and the bell would deny it any staying-power
    # bonus. Give such a brand-new launch the full bonus instead.
    brand_new = half >= 3 and all(v == 0 for v in cleaned[:half])
    recent_bell = 1.0 if brand_new else bell(recent, 0.20, 0.12)
    return (
        bell(early_for_bell, 0.20, 0.12)
        * bell(math.log10(level + 1.0), 2.9, 0.45)
        * (1.0 + 5.0 * fav_ratio)
        * (1.0 + 0.5 * recent_bell)
    )


def platform_drift(games):
    """Log slope of the platform's total daily visits across all games."""
    if not games:
        return 0.0
    ndays = min(len(g.get("daily_visits") or []) for g in games)
    if ndays < 2:
        return 0.0
    totals = []
    for t in range(ndays):
        totals.append(sum((g.get("daily_visits") or [0] * ndays)[t] for g in games))
    return log_slope([math.log(v + 1.0) for v in totals])


def rank(snapshot):
    """Return the ranked list of game ids for one snapshot."""
    games = snapshot.get("games") or []
    if not games:
        return []
    if platform_drift(games) < QUIET_DRIFT:
        return []

    scored = []
    for game in games:
        visits = game.get("visits")
        if visits is None or visits >= ELIGIBLE_VISITS:
            continue
        gid = game.get("id")
        if not isinstance(gid, str):
            continue
        scored.append((game_score(game), gid))

    if not scored:
        return []
    # Likeliest first; id breaks ties so the output is deterministic.
    scored.sort(key=lambda item: (-item[0], item[1]))
    best = scored[0][0]
    if best <= 0.0:
        return []
    return [gid for score, gid in scored if score >= RELATIVE_CUT * best][:MAX_PICKS]


def find_input():
    """Locate the snapshot file: argv, /input, or the current directory."""
    if len(sys.argv) > 1:
        return sys.argv[1]
    for directory in ("/input", "."):
        try:
            names = sorted(os.listdir(directory))
        except OSError:
            continue
        for name in names:
            if name.endswith(".in"):
                return os.path.join(directory, name)
    return None


def main():
    in_path = find_input()
    if in_path is None:
        return 1
    with open(in_path, "r", encoding="utf-8") as handle:
        snapshot = json.load(handle)

    ranked = rank(snapshot)

    case_id = os.path.splitext(os.path.basename(in_path))[0]
    if len(sys.argv) > 2:
        out_path = sys.argv[2]
    else:
        out_dir = "/output"
        try:
            os.makedirs(out_dir, exist_ok=True)
        except OSError:
            out_dir = "."
        out_path = os.path.join(out_dir, case_id + ".out")

    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump({"ranked": ranked}, handle)
        handle.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
