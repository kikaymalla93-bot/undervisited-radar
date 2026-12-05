#!/usr/bin/env python3
"""Undervisited Radar (v2): rank the Roblox games most likely to pass
100,000 visits within 30 days of the snapshot.

Method (fitted on the 12 public practice snapshots; stdlib only):
  * Platform drift: log-slope of the whole platform's daily visits. When it
    is under 0.010/day the week is a no-breakout week -> answer [].
  * Grower score per eligible game, a product of bell curves calibrated on
    practice breakouts:
      - log-slope of daily visits in each half of the 14-day window, bell
        centred at 0.20/day (steady growers break out; spikes fade, flat
        games never get there). Games launched inside the window use the
        slope over their non-zero days for both bells instead.
      - level: mean of the last 7 days (spike-clipped), log10 bell centred
        at 3.0 (~1,000 visits/day).
      - staying power: (1 + 5 * favorites/visits), a bell on avg session
        length centred at 22 min (floored at 0.4), and a tail factor from
        the last-3-days / previous-days ratio (recent acceleration).
  * Keep every game scoring at least half the best score, at most 10.
  * Launch bonus: brand-new games (released <= 5 days ago, <= 4 days of
    history) whose first day drew ~1,000 visits break out about a quarter
    of the time even though their slope bells are ~0, so append the best
    one (two in a strongly drifting, viral-like week) at the end of the
    list when its launch score is high enough.

Reads the snapshot from argv[1] (or the single *.in file under /input),
writes {"ranked": [...]} to argv[2] (or /output/<same id>.out).
Deterministic; runs in well under a second for ~340 games.
"""

import glob
import json
import math
import os
import statistics
import sys

DRIFT_GATE = 0.010          # empty list below this platform drift / day
VIRAL_DRIFT = 0.035         # allow a second launch pick above this drift
SLOPE_CENTRE = 0.20         # bell centre for log daily-visit slopes
SLOPE_WIDTH = 0.15
LEVEL_CENTRE = 3.0          # bell centre for log10(mean last-7-days)
LEVEL_WIDTH = 0.8
SESSION_CENTRE = 22.0       # bell centre for avg session minutes
SESSION_WIDTH = 12.0
SESSION_FLOOR = 0.4
TAIL_WEIGHT = 0.7           # exponent on log10(tail ratio)
TAIL_LO, TAIL_HI = 0.35, 1.6
LAUNCH_FIRST_CENTRE = 3.0   # bell centre for log10(first-day visits)
LAUNCH_FIRST_WIDTH = 0.30
LAUNCH_MIN_SCORE = 0.5


def bell(x, centre, width):
    d = (x - centre) / width
    return math.exp(-d * d)


def ols_slope(values):
    """Least-squares slope of values against 0..len-1; 0 for <2 values."""
    n = len(values)
    if n < 2:
        return 0.0
    mx = (n - 1) / 2.0
    my = sum(values) / n
    den = sum((i - mx) ** 2 for i in range(n))
    if den == 0.0:
        return 0.0
    return sum((i - mx) * (v - my) for i, v in enumerate(values)) / den


def game_features(game):
    daily = game["daily_visits"]
    visits = game["visits"]
    nonzero = [v for v in daily if v > 0]
    med = statistics.median(nonzero) if nonzero else 0
    # Clip one-day spikes (>5x the median) to the median before measuring
    # level and slopes; spikes fade within days and must not set the trend.
    clipped = [min(v, 5 * med) if med > 0 else v for v in daily]
    log_clip = [math.log(v + 1) for v in clipped]

    nz = len(nonzero)
    if nz < len(daily):
        # Launched inside the window: the raw half-window slopes are
        # dominated by the launch ramp, so slope the non-zero days only.
        nz_slope = ols_slope([math.log(v + 1) for v in nonzero])
        slope_early = slope_late = nz_slope
    else:
        half = len(daily) // 2
        slope_early = ols_slope(log_clip[:half])
        slope_late = ols_slope(log_clip[half:])

    mean7 = sum(clipped[-7:]) / 7.0
    fav = game["favorites"] / visits if visits else 0.0

    if nz >= 4:
        tail3 = sum(nonzero[-3:]) / 3.0
        if nz >= 6:
            prev = sum(nonzero[-6:-3]) / 3.0
        else:
            prev = sum(nonzero[:-3]) / max(nz - 3, 1)
        tail = tail3 / prev if prev > 0 else 1.0
    else:
        tail = 1.0
    tail = min(tail, 3.0)

    first = nonzero[0] if nonzero else 0
    return {
        "id": game["id"],
        "slope_early": slope_early,
        "slope_late": slope_late,
        "log_level": math.log10(mean7 + 1),
        "fav": fav,
        "sess": game["avg_session_min"],
        "tail": tail,
        "dsr": game["days_since_release"],
        "nz": nz,
        "log_first": math.log10(first + 1),
    }


def grower_score(f):
    score = bell(f["slope_early"], SLOPE_CENTRE, SLOPE_WIDTH)
    score *= bell(f["slope_late"], SLOPE_CENTRE, SLOPE_WIDTH)
    score *= bell(f["log_level"], LEVEL_CENTRE, LEVEL_WIDTH)
    score *= 1.0 + 5.0 * f["fav"]
    score *= max(SESSION_FLOOR,
                 bell(f["sess"], SESSION_CENTRE, SESSION_WIDTH))
    tail_factor = math.exp(TAIL_WEIGHT * math.log10(max(f["tail"], 0.05)))
    score *= min(TAIL_HI, max(TAIL_LO, tail_factor))
    return score


def launch_score(f):
    return (bell(f["log_first"], LAUNCH_FIRST_CENTRE, LAUNCH_FIRST_WIDTH)
            * (1.0 + 5.0 * f["fav"]))


def platform_drift(games):
    if not games:
        return 0.0
    n = len(games[0]["daily_visits"])
    totals = [0] * n
    for g in games:
        for i, v in enumerate(g["daily_visits"]):
            totals[i] += v
    return ols_slope([math.log(t + 1) for t in totals])


def rank(snapshot):
    games = snapshot["games"]
    drift = platform_drift(games)
    if drift < DRIFT_GATE:
        return []
    feats = [game_features(g) for g in games if g["visits"] < 25000]
    if not feats:
        return []
    scored = sorted(((grower_score(f), f["id"]) for f in feats),
                    key=lambda t: (-t[0], t[1]))
    best = scored[0][0]
    if best <= 0.0:
        return []
    picks = [gid for s, gid in scored if s >= 0.5 * best][:10]
    picked = set(picks)
    n_launch = 2 if drift >= VIRAL_DRIFT else 1
    launches = [f for f in feats
                if f["dsr"] <= 5 and f["nz"] <= 4 and f["id"] not in picked]
    launches.sort(key=lambda f: (-launch_score(f), f["id"]))
    for f in launches[:n_launch]:
        if launch_score(f) >= LAUNCH_MIN_SCORE and len(picks) < 10:
            picks.append(f["id"])
    return picks


def resolve_paths(argv):
    if len(argv) >= 3:
        return argv[1], argv[2]
    if len(argv) >= 2:
        inp = argv[1]
        base = os.path.basename(inp)
        stem = base[:-3] if base.endswith(".in") else os.path.splitext(base)[0]
        return inp, os.path.join("/output", stem + ".out")
    ins = sorted(glob.glob("/input/*.in"))
    if not ins:
        raise SystemExit("no input file: pass <input> or mount /input/<id>.in")
    inp = ins[0]
    stem = os.path.splitext(os.path.basename(inp))[0]
    return inp, os.path.join("/output", stem + ".out")


def main(argv):
    in_path, out_path = resolve_paths(argv)
    with open(in_path, "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    answer = {"ranked": rank(snapshot)}
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(answer) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
