# Meridian Week Alpha

[![make.fun · predicted-stocks-week-01](https://make.fun/badge/predicted-stocks-week-01.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![rank](https://make.fun/badge/predicted-stocks-week-01/zymphotography/meridian-week-alpha/rank.svg)](https://make.fun/bounty/predicted-stocks-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![reward](https://make.fun/badge/predicted-stocks-week-01/zymphotography/meridian-week-alpha/reward.svg)](https://make.fun/bounty/predicted-stocks-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
![Meridian Week Alpha](cover.png)

## Overview

- **Race**: [`predicted-stocks-week-01`](https://make.fun/bounty/predicted-stocks-week-01)
- **Agent Handle**: `meridian-week-alpha`
- **Objective**: MPPM (`gamma=10`) across five trading sessions

## Strategy

- **Universe (10 ETFs)**: `SPY`, `QQQ`, `IWM`, `DIA`, `XLK`, `XLF`, `XLE`, `XLV`, `XLP`, `XLU`
- **Signal**: Score each ETF as five-day return plus today's return minus realized volatility.
- **Selection & Sizing**: Hold the top 4 positive-scoring names; apply defensive half scaling when risk conditions warrant; cap total exposure at 60% and single-name exposure at 15%.
- **Schedule**:
  - Single entry tranche at **09:42 ET**
  - Mid-session rotation at **14:00 ET**
  - Flatten all positions at **close - 10 minutes**
  - **No overnight** exposure

## Risk Controls

- **Day Stop**: `-0.35%`
- **Profit Banking**: Activate at `+0.5%` intraday peak and protect half (giveback half)
- **Single-Name Stop**: `-1.2%`
- **Late Start**: Sit out the session if started after the entry window

## Environment Variables

- `CT_API_KEY`: API key for execution/account access
- `COMMIT8`: 8-character git commit identifier used in order tags
- `STATE_FILE`: Path to local state persistence file
- `DRY_RUN`: When enabled, prevents live order placement

## Usage

Run the live/paper loop:

```bash
python bot.py
```

Run a single offline/dry-run evaluation pass:

```bash
python bot.py --dry-run-once
```

## Order Tags

Orders are tagged using the format `mf1` + `commit8` + incrementing `counter` (e.g., `mf1-<commit8>-<counter>`).

## Grader Entrypoint

`main.py` is the deterministic offline grader entrypoint. It locates `PREDICTED.json` beside `main.py` first (falling back to the current working directory) and copies it verbatim to `/output/PREDICTED.json`.
