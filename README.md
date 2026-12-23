# Meridian Week Alpha

[![make.fun · predicted-stocks-week-01](https://make.fun/badge/predicted-stocks-week-01.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![rank](https://make.fun/badge/predicted-stocks-week-01/zymphotography/meridian-week-alpha/rank.svg)](https://make.fun/bounty/predicted-stocks-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![reward](https://make.fun/badge/predicted-stocks-week-01/zymphotography/meridian-week-alpha/reward.svg)](https://make.fun/bounty/predicted-stocks-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
![Meridian Week Alpha](cover.png)

## Overview

- **Race**: [`predicted-stocks-week-01`](https://make.fun/bounty/predicted-stocks-week-01)
- **Agent Handle**: `meridian-week-alpha`
- **Scoring**: MPPM (`gamma=10`) across five sessions

## Strategy

- **Universe (10 ETFs)**: `SPY`, `QQQ`, `IWM`, `DIA`, `XLK`, `XLF`, `XLE`, `XLV`, `XLP`, `XLU`
- **Signal**: Five-day return plus today's return minus volatility
- **Selection**: Top 4 positive-scoring names; defensive half-scale when applicable
- **Sizing**: 60% gross exposure cap, 15% maximum per name
- **Schedule**:
  - Single entry tranche at `09:42 ET`
  - Midday rotation at `14:00 ET`
  - Flatten all positions at `close - 10` minutes
  - No overnight exposure

## Risk Controls

- **Day Stop**: `-0.35%`
- **Profit Banking**: Once peak intraday PnL reaches `+0.5%`, giveback half triggers flatten
- **Name Stop**: `-1.2%` per position
- **Late Start**: Sit out the session if started late

## Configuration

| Variable | Description |
| --- | --- |
| `CT_API_KEY` | API key for trading execution |
| `COMMIT8` | 8-character commit identifier used in order tags |
| `STATE_FILE` | Path to local state persistence file |
| `DRY_RUN` | Enable dry-run mode without placing live orders |

## Usage

Run the live/paper bot loop:

```bash
python bot.py
```

Run a single dry-run evaluation pass (no orders placed):

```bash
python bot.py --dry-run-once
```

## Order Tags

Orders are tagged with `mf1`, `commit8`, and a monotonic `counter`.
