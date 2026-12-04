# Undervisited Radar

[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/kikaymalla93-bot/undervisited-radar/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/kikaymalla93-bot/undervisited-radar/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

A forecaster for the make.fun bounty
[Undervisited Radar: Rank the Next Roblox Breakout](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
($500, 15 paid places). Given one snapshot of Roblox games, it ranks the
games under 25,000 total visits most likely to pass 100,000 visits within
the next 30 days, likeliest first.

## How it works

`main.py` (Python 3.13, standard library only, no network, fully
deterministic) scores every eligible game with a ridge regression fitted
on the 12 public practice snapshots, whose 30-day outcomes are known.
The model predicts each game's log 30-day visit gain from:

- **Robust recent level** — median of the last 5 daily counts, so a
  one-day spike cannot inflate it (spike games fade within days and
  almost never break out).
- **Growth slopes** — log-linear slopes over the last 5 and 14 days,
  plus their difference (acceleration).
- **A 30-day projection** — exponential growth at the recent slope,
  decaying with a time constant stretched by staying power (favorites
  share and session length), capped at 12x the current level.
- **Staying power** — share of visits that became favorites, and
  average session length.
- **Shape** — age, new-launch indicators, last-day momentum, and how
  consistently recent days sit above the game's own median.
- **The week itself** — the mean log drift of established (≥ 25k
  visits) games' daily totals. In viral weeks the whole platform drifts
  up and growing games grow faster; in a shrinking week nothing breaks
  out.

A game is ranked by the probability that its predicted gain covers the
visits it still needs to reach 100,000. When the platform drift is
negative the answer is the empty list — the only passing answer on a
week where nothing broke out. The list length follows the drift (2 picks
on the quietest weeks, up to 10 on viral weeks), because extra picks
dilute the score when few games break out.

## Practice results

Scored with the kit's own checker (`examples/reference/checker`) at the
0.4 bar used for the dev phase:

| case | week | score | pass |
| --- | --- | --- | --- |
| ex1 | brief example | 1.000 | ✓ |
| p01 | quiet (2 breakouts) | 0.613 | ✓ |
| p02 | quiet (2) | 0.339 | ✗ |
| p03 | quiet (3) | 0.765 | ✓ |
| p04 | normal (5) | 0.553 | ✓ |
| p05 | normal (4) | 0.316 | ✗ |
| p06 | normal (7) | 0.413 | ✓ |
| p07 | viral (15) | 0.702 | ✓ |
| p08 | viral (14) | 0.797 | ✓ |
| p09 | viral (16) | 0.586 | ✓ |
| p10 | nothing broke out | 1.000 | ✓ |
| p11 | nothing broke out | 1.000 | ✓ |
| p12 | nothing broke out | 1.000 | ✓ |

10 of 12 practice snapshots pass (plus the brief example); total score
8.08 out of 12. The misses are mostly games the snapshot cannot show:
flat games that only start rising after the snapshot, and brand-new
launches with a single day of history.

## Run it

```sh
# one snapshot (as the grader does: /input/<id>.in -> /output/<id>.out)
python3 main.py /input/p01.in /output/p01.out

# or: every *.in file under /input, answered under /output
python3 main.py
```

Each run takes well under a second per snapshot. The answer is JSON:
`{"ranked": ["g123", ...]}`, at most 10 ids, only eligible games, no
duplicates — or `{"ranked": []}` on a shrinking week.

## License

MIT — see [LICENSE](LICENSE).
