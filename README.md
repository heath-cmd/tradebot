# TradeBot (paper trading)

A team of small agents that trade the heavy-volume breakout rule on an Alpaca **paper** account.
Version 1 has no real-money connection at all.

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
