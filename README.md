# TradeBot (paper trading)

A team of small agents that trade on an Alpaca **paper** account. Version 1 has no real-money connection at all.

Strategies (each has its own trade slots; daily stops cover both):
- Hourly heavy-volume breakout on the 59-stock watchlist: 1 slot, 1% risk. Scans at :31 past each hour.
- Daily relative-strength breakout on all US stocks: 5 slots, 0.5% risk. Scans at 3:20 PM Central, buys and sells at the next open (`bot/rs_daily.py`).
- Premarket gap alert at 8:00 AM Central: a Telegram list only, never trades (`bot/premarket.py`).

- `rules.yaml`: every rule, in plain words. Edit it to change how the bot trades.
- `bot/scout.py` finds setups. `bot/shield.py` checks risk. `bot/pilot.py` places paper orders.
  `bot/journal.py` keeps the log. `bot/main.py` runs it all and sends Telegram messages.
- `lab/` holds the backtests. `tests/stress_test.py` checks the safety rules.

## Secret settings (enter these yourself in the cloud server's Variables page, never in code or chat)

| Name | Where it comes from |
| --- | --- |
| ALPACA_KEY_ID | Alpaca dashboard, Paper account, API Keys |
| ALPACA_SECRET_KEY | Same place (shown once) |
| TELEGRAM_BOT_TOKEN | @BotFather |
| TELEGRAM_CHAT_ID | Your own chat id (Claude will show you how) |
| DATA_DIR | `/data` (a saved disk, so the log survives restarts) |

## Telegram commands
`/status` today's report, `/stop` stop all new trades, `/resume` start again.
