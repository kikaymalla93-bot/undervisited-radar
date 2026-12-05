# Undervisited Radar v2

[![Undervisited Radar](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/kikaymalla93-bot/undervisited-radar/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/kikaymalla93-bot/undervisited-radar/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

A [make.fun](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4) entry: read one snapshot of Roblox games and rank the under-25,000-visit games most likely to pass 100,000 visits within the next 30 days.

## How it works

`main.py` (Python 3.13, standard library only, deterministic, ~0.05 s per
snapshot) scores every eligible game with a product of bell curves fitted
on the 12 public practice snapshots:

- **Platform drift gate** — the log-slope of the whole platform's daily
  visits. Below 0.010/day the week is a no-breakout week and the answer
  is the empty list (in practice: no-breakout weeks drift −0.003…0.003,
  breakout weeks ≥ 0.017).
- **Steady-growth bells** — log-slope of daily visits in each half of the
  14-day window, bell centred at 0.20/day. Spikes fade and flat games
  never get there; games launched inside the window use the slope over
  their non-zero days instead, so a launch ramp does not fake a trend.
- **Level bell** — mean of the last 7 days (one-day spikes clipped to 5x
  the median), log10 bell centred at 3.0 (~1,000 visits/day).
- **Staying power** — a (1 + 5 · favorites/visits) multiplier, a bell on
  average session length centred at 22 minutes, and a tail factor from
  the last-3-days / previous-days ratio (recent acceleration).
- **List length** — every game scoring at least half the best score, at
  most 10; extra picks dilute the DCG score, so quiet weeks stay short.
- **Launch bonus** — brand-new games (≤ 5 days old, ≤ 4 days of history)
  whose first day drew ~1,000 visits break out ~25% of the time, so the
  best one (two in a strongly drifting week) is appended at the end.

## Run

```sh
python3 main.py <snapshot.in> <answer.out>
# or, as the grader runs it (single case mounted under /input):
python3 main.py
#   reads /input/<id>.in, writes /output/<id>.out
```

## Dev results (kit checker, bar 0.4)

| case | score | case | score |
| ---- | ----- | ---- | ----- |
| ex1  | 1.000 | p07  | 0.482 |
| p01  | 0.531 | p08  | 0.715 |
| p02  | 0.765 | p09  | 0.524 |
| p03  | 0.586 | p10  | 1.000 |
| p04  | 0.509 | p11  | 1.000 |
| p05  | 0.832 | p12  | 1.000 |
| p06  | 0.630 |      |       |

12/12 practice cases pass plus the example: **100/100 dev points**.

## License

MIT — see [LICENSE](LICENSE).
