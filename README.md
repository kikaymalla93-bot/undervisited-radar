[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/kikaymalla93-bot/undervisited-radar/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/kikaymalla93-bot/undervisited-radar/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

# Undervisited Radar

A program that reads one snapshot of game records and ranks the games
under 25,000 visits most likely to pass 100,000 visits within the next
30 days. Python 3.13, standard library only, deterministic.

## Run

```sh
python3 main.py            # reads /input/<id>.in, writes /output/<id>.out
python3 main.py in.json out.json   # explicit paths, for local testing
```

## How it ranks

The model was built from the kit's 12 practice snapshots (2,325 eligible
games, 68 breakouts) and checked against them with the kit's own checker.

1. **Spike cleaning.** A day more than 5x a game's own median day is
   replaced by that median. One-day spikes fade within days and must not
   carry a pick; without this step they dominate the growth estimate.
2. **Two growth slopes.** On the cleaned daily visits (log scale) the
   program measures the slope over the first half of the 14-day window
   and over the second half. Breakouts cluster where the early slope is
   0.10–0.20 per day: slower games rarely reach 100,000 in 30 days, and
   much steeper ones are usually launches that fizzle. Each slope is
   scored by a bell centred on 0.20.
3. **Level sweet spot.** The current level is the median of the last 7
   cleaned days, scored by a bell centred on log10(level) = 2.9 (about
   800 visits a day). Games below ~100 a day need a miracle; games above
   ~1,500 a day almost never break out in the practice data.
4. **Staying power.** The score is multiplied by
   `(1 + 5 * favorites / visits)`: a game's share of visits that became
   favorites is the noisiest but realest quality signal in the snapshot.
5. **Week kind.** In a week where nothing broke out, the whole
   platform's daily visits are flat or falling; in a week with breakouts
   the platform drifts up. The program measures the log slope of the
   platform's total daily visits and answers with an empty list when it
   is below 0.010 per day. On the practice data this separates the three
   no-breakout weeks (drift −0.003 to +0.003) from every breakout week
   (drift +0.017 and up).
6. **Cut by quality.** Only games scoring at least half as much as the
   best game are listed, at most 10. A quiet week yields a short list, a
   viral week a full one.

## Practice results (kit checker, bar 0.4)

| example | score | | example | score |
| --- | --- | --- | --- | --- |
| ex1 | 1.000 pass | | p07 | 0.486 pass |
| p01 | 0.085 fail | | p08 | 0.857 pass |
| p02 | 0.613 pass | | p09 | 0.573 pass |
| p03 | 0.162 fail | | p10 | 1.000 pass |
| p04 | 0.699 pass | | p11 | 1.000 pass |
| p05 | 0.448 pass | | p12 | 1.000 pass |
| p06 | 0.442 pass | | | |

11 of 13 pass. The two misses are quiet weeks (2–3 breakouts) whose
winners are mostly new launches and flat games that start rising only
after the snapshot — the kind of breakout nothing in the data shows.

## Files

- `main.py` — the whole program.
- `LICENSE` — MIT.
