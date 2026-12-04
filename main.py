#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot ({"snapshot_date": ..., "games": [...]}) from
/input/<id>.in and writes {"ranked": [...]} (at most 10 eligible game ids,
likeliest first) to /output/<id>.out.

Method (fitted on the 12 public practice snapshots, whose outcomes are
known): a ridge regression predicts each eligible game's log 30-day visit
gain from robust growth signals -- a spike-resistant recent level (median
of the last 5 days), log-linear growth slopes over the last 5 and 14 days,
a 30-day exponential projection with a quality-stretched decay, the
favorites share and session length (staying power), age, and new-launch
indicators.  A game is scored by the probability that its predicted gain
covers the visits it still needs to reach 100,000.  The week type is read
off the platform itself: the mean log drift of established (>= 25k visits)
games' daily totals.  When that drift is negative the whole platform is
shrinking, no game is expected to break out, and the answer is the empty
list (the only passing answer on a week where nothing broke out).  The
list length grows with the drift, since viral weeks hold many more
breakouts than quiet ones.

Standard library only, no network, no randomness: two runs write the
same bytes.
"""

import json
import math
import os
import sys

# Ridge weights fitted on the 12 public practice snapshots (log 30-day
# gain as target, ridge 1.0).  Feature order is the order built in
# `features()`.  See README.md for the feature list.
WEIGHTS = [
    2.093476, 5.360996, 1.776003, -0.899606, -0.008664, 0.251385,
    0.289241, 0.235403, 0.280873, 0.044200, 0.569741, -0.809941,
    -0.025272, 2.477585, 0.707221, 0.221052, 1.266134, -2.680595,
    0.177119, 0.629177,
]
SIGMA = 0.632973  # residual std of log gain on the practice snapshots

ELIGIBLE_MAX_VISITS = 25000
BREAKOUT_VISITS = 100000
MAX_PICKS = 10


def median(xs):
    xs = sorted(xs)
    n = len(xs)
    if n == 0:
        return 0.0
    if n % 2:
        return float(xs[n // 2])
    return (xs[n // 2 - 1] + xs[n // 2]) / 2.0


def clip(x, lo, hi):
    return lo if x < lo else (hi if x > hi else x)


def log_slope(d):
    """Slope of log(daily visits) against day index, nonzero days only."""
    pts = [(i, math.log(x)) for i, x in enumerate(d) if x > 0]
    if len(pts) < 3:
        return None
    mx = sum(p[0] for p in pts) / len(pts)
    my = sum(p[1] for p in pts) / len(pts)
    var = sum((p[0] - mx) ** 2 for p in pts)
    if var == 0:
        return 0.0
    return sum((p[0] - mx) * (p[1] - my) for p in pts) / var


def project30(game):
    """Projected visits over the next 30 days: exponential growth at the
    recent log-slope, decaying with a time constant stretched by the
    game's favorites share and session length, capped at 12x the level."""
    d = game["daily_visits"]
    nz = [x for x in d if x > 0]
    level = median(d[-5:])
    if level <= 0:
        level = median(nz) if nz else 0.0
    s = log_slope(d[-7:])
    if s is None:
        s = log_slope(d)
    if s is None:
        s = 0.06
    if len(nz) <= 3:
        s = 0.5 * s + 0.03
    s = clip(s, -0.05, 0.13)
    fav = game["favorites"] / max(game["visits"], 1)
    sess = game["avg_session_min"]
    tau = clip(
        18.0 * (1.0 + clip(fav - 0.05, -0.05, 0.08) * 6.0
                + clip(sess - 15, -15, 15) / 60.0),
        6.0, 45.0,
    )
    total = 0.0
    lv = level
    cap = level * 12.0
    for t in range(1, 31):
        lv = min(lv * math.exp(s * math.exp(-t / tau)), cap)
        total += lv
    return total


def features(game, drift):
    """20 features, in WEIGHTS order."""
    d = game["daily_visits"]
    v = game["visits"]
    nz = [x for x in d if x > 0]
    last5 = d[-5:]
    nz5 = [x for x in last5 if x > 0]
    level = median(last5) if len(nz5) >= 3 else (median(nz) if nz else 0.0)
    t14 = median(d[-7:]) / max(median(d[:7]), 1)
    s5 = log_slope(d[-5:])
    s5 = 0.0 if s5 is None else s5
    s14 = log_slope(d)
    s14 = 0.0 if s14 is None else s14
    decline = d[-1] / max(max(d[-5:]), 1) if d else 0.0
    spike = max(d) / max(median(nz), 1) if nz else 1.0
    fav = game["favorites"] / max(v, 1)
    sess = game["avg_session_min"]
    age = max(game["days_since_release"], 1)
    is_new = 1.0 if len(nz) <= 4 else 0.0
    log_level = math.log(level + 1) / 7.0
    proj = project30(game)
    med14 = median(nz) or 1.0
    cons = sum(1 for x in d[-7:] if x >= med14) / 7.0
    mom = clip(math.log((d[-1] + 1) / (level + 1)), -1.0, 1.0) if d else 0.0
    acc = clip(s5 - s14, -0.3, 0.3) * 3.0
    age_mid = 1.0 if 15 <= age <= 45 else 0.0
    return [
        1.0,
        log_level,
        clip(s5, -0.3, 0.4) * 3.0,
        clip(s14, -0.2, 0.4) * 3.0,
        clip(math.log(max(t14, 0.01)), -1.0, 2.0),
        clip(decline, 0.0, 1.5),
        -clip(math.log(spike), 0.0, 2.5),
        clip(fav, 0.0, 0.13) * 8.0,
        clip(sess, 0.0, 30.0) / 30.0,
        -clip(math.log(age), 0.0, 5.0) / 5.0,
        is_new,
        is_new * log_level,
        clip(s5, 0.0, 0.4) * 3.0 * log_level,
        math.log(max(proj, 1.0)) / 11.0,
        drift,
        cons,
        mom,
        acc,
        age_mid,
        drift * is_new,
    ]


def platform_drift(games):
    """Mean log drift of established (>= 25k visits) games: log of each
    game's last-7-days total over its first-7-days total, averaged.
    Negative means the whole platform is shrinking that week."""
    logs = []
    for g in games:
        if g["visits"] < ELIGIBLE_MAX_VISITS:
            continue
        d = g["daily_visits"]
        a = sum(d[:7])
        b = sum(d[-7:])
        if a > 0 and b > 0:
            logs.append(math.log(b / a))
    if not logs:
        return 0.0
    return sum(logs) / len(logs)


def phi(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def rank_snapshot(snapshot):
    games = snapshot["games"]
    drift = platform_drift(games)
    if drift < 0.0:
        # A shrinking platform: no breakout is expected.  Only the empty
        # list passes a week where nothing broke out.
        return []
    scored = []
    for g in games:
        if g["visits"] >= ELIGIBLE_MAX_VISITS:
            continue
        x = features(g, drift)
        mu = sum(w * xi for w, xi in zip(WEIGHTS, x))
        need = BREAKOUT_VISITS - g["visits"]
        p = 1.0 - phi((math.log(need) - mu) / SIGMA)
        scored.append((p, g["id"]))
    scored.sort(key=lambda item: -item[0])
    # How many breakouts a week holds grows with the drift, but listing
    # more than the week is likely to hold only dilutes the score: the
    # list length follows the drift in steps -- short on quiet weeks
    # (2-4 breakouts), longer on normal weeks (4-8), full on viral
    # weeks (11-18).
    if drift < 0.07:
        k = 2
    elif drift < 0.11:
        k = 3
    elif drift < 0.15:
        k = 5
    elif drift < 0.20:
        k = 8
    else:
        k = MAX_PICKS
    return [gid for _, gid in scored[:k]]


def process(in_path, out_path):
    with open(in_path, "r", encoding="utf-8") as f:
        snapshot = json.load(f)
    ranked = rank_snapshot(snapshot)
    parent = os.path.dirname(out_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"ranked": ranked}, f)
        f.write("\n")


def main(argv):
    if len(argv) >= 2:
        in_path = argv[1]
        if len(argv) >= 3:
            out_path = argv[2]
        else:
            stem = os.path.splitext(os.path.basename(in_path))[0]
            out_path = os.path.join("/output", stem + ".out") \
                if os.path.isdir("/output") \
                else os.path.join(os.path.dirname(in_path) or ".",
                                  stem + ".out")
        process(in_path, out_path)
        return 0
    in_dir = "/input"
    out_dir = "/output"
    names = sorted(n for n in os.listdir(in_dir) if n.endswith(".in"))
    for name in names:
        stem = name[:-3]
        process(os.path.join(in_dir, name),
                os.path.join(out_dir, stem + ".out"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
