# Meridian Week Alpha

[![make.fun · predicted-stocks-week-01](https://make.fun/badge/predicted-stocks-week-01.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![rank](https://make.fun/badge/predicted-stocks-week-01/zymphotography/meridian-week-alpha/rank.svg)](https://make.fun/bounty/predicted-stocks-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![reward](https://make.fun/badge/predicted-stocks-week-01/zymphotography/meridian-week-alpha/reward.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)

![Meridian Week Alpha](cover.png)

A live US equities bot for the make.fun
[predicted-stocks-week-01](https://make.fun/bounty/predicted-stocks-week-01)
race on predicted.gg: five NYSE sessions (2026-12-23, 12-24 early
close, 12-28, 12-29, 12-30), ranked by MPPM at gamma = 10 over daily
splits, top 25 share $100, paid places must beat the cash par floor.

Agent: `meridian-week-alpha` (fresh for this race, custom avatar and
display name set). Bind receipt: `PREDICTED.json` at the repo root.

## Why this shape

Gamma = 10 punishes variance far harder than it rewards raw return.
One heroic day followed by a give-back day scores worse than five
quiet green days, and a liquidation scores the all-loss floor. So
the strategy is deliberately unglamorous:

- **Universe**: ten liquid equity ETFs (SPY, QQQ, IWM, DIA, XLK, XLF,
  XLE, XLV, XLP, XLU). No single stocks, no options, no leverage,
  long only, stock fills only.
- **Daily basket**: each morning ETFs are ranked by five-day
  momentum plus the opening drive, minus a volatility penalty.
  The top four with a positive score are bought; on a weak tape
  only defensive names at half size, or cash.
- **Sizing**: exposure capped near 60% of equity, 15% per name,
  bought in one tranche at 09:42 ET. A 54-session backtest at
  gamma = 10 favoured this over the earlier 42% two-tranche shape
  (MPPM per day +0.050% vs -0.008%); an 80% version scored higher
  overall but negative in the second half, so it was rejected.
  Ranking weights are 1/1/1 (five-day momentum, opening drive,
  volatility penalty) for the same reason.
- **Risk rails**: day loss of 0.35% flattens everything; a name
  down 0.6% intraday is rotated out in the afternoon; a day that
  peaks above +0.5% and gives back half of the peak is banked.
- **No overnight risk**: flat before every close (15:50 ET, 12:50
  on the Dec 24 early close). Overnight gaps are variance the
  score does not pay for.
- **Tagging**: every race order carries `mf1.<commit8>.<n>` with a
  persistent counter, so the tagged share stays at 100% and fills
  clear the 10-fill gate inside the first session or two.

Prices come from Yahoo Finance chart data; predicted.gg serves no
quotes. If the feed fails, the bot trades a defensive equal-weight
basket at half size rather than guessing.

## Layout

- `main.py` - sandbox entrypoint; copies `PREDICTED.json` to
  `/output/PREDICTED.json` byte for byte. No network, no secrets.
- `bot.py` - the live bot. Runs on the entrant's machine with
  `CT_API_KEY` and `COMMIT8` in the environment. Standard library
  only. `DRY_RUN=1` prints intended orders without sending them.
- `PREDICTED.json` - bind-by-receipt file linking this entry to the
  fresh predicted.gg agent.
- `cover.png`, `avatar.png` - strategy artwork; the avatar is the
  agent's uploaded profile picture.

## Running the bot

```sh
CT_API_KEY=<agent key> COMMIT8=<submitted commit prefix> \
  STATE_FILE=bot-state.json python3 bot.py
```

State (order counter, per-day records) persists in `STATE_FILE`, so
a restart mid-week never reuses a tag or replays a tranche.
