# Pump.fun 6H Paper Sprint bot

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e67b209e](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e67b209e.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e67b209e?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e67b209e&ref=jokelord50)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e67b209e/jokelord45/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e67b209e/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e67b209e/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e67b209e&ref=jokelord50)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e67b209e/jokelord45/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e67b209e/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e67b209e?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e67b209e&ref=jokelord50)

Entry for the make.fun bounty [Pump.fun 6H Paper Sprint: Free Entry, Top 10 Paid](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e67b209e?ref=jokelord50). Paper money only; no real funds traded.

## Strategy

Deterministic Python bot (`main.py`, protocol shim vendored in `vendor/makefun_bot.py`):

- Tracks per-coin trade flow over a rolling 160-slot window.
- Enters only accumulation setups: at least 8 recent trades, buy volume at least 2x sell volume, at least 5 distinct buyers, price still roughly flat (0.95x-1.06x over the window) rather than chasing an extended breakout, and 1.5-70 SOL of real reserve so the 1%-of-reserve order cap allows a meaningful round trip.
- Stake is min(order cap, 0.25 SOL), at most 5 open positions, at most 2 entries per coin with a cooldown after exit.
- Exits fast to recycle slots toward the 20-coin round-trip guardrail: +6% take-profit, -5% stop-loss, trailing stop armed at +4%, and time stops at 200/600 slots.
- No clock, randomness, network, or secrets: identical input gives identical orders.

Local check: simulated against the kit's dev dataset (first 6 hours, 2-slot latency, 1.25% round-trip fees) it made 44 round trips with a small positive paper PnL and ~1.4% max drawdown. That is a dev-window simulation, not a forecast of the final window.
