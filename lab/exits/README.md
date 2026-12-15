# Profit-protecting exits for Strategy 3 (Dec 15, 2026)

Question (Joseph): losing trades were often up during the day first. Would selling to protect profits help?

Data: the 7,001 Strategy 3 signals from lab/signals_rs_daily.csv (Mar 2023 to Nov 2026), Yahoo daily bars, and
Yahoo 1-hour bars (Jan 2024 to Nov 2026, 5,404 trades) so stops, trails and targets fire hour by hour.
Run: python fetch.py 1d 5y; python fetch.py 1h 730d; python load.py; python go.py 1h; python acct.py res_1h.pkl

Findings (hourly replay, 5,404 trades):
- About half of losers were up 0.5R at some point, 23% were up 1R, 6% were up 2R. Joseph is right that they were up first.
- Of 2,560 trades that reached +1R, 843 ended as losses (582R given back) but 384 went on to +3R or more (2,666R).
- The top 5% of trades make 218% of all profit; the rest lose money together. Cutting winners short hurts more.
- Avg R per trade: current exits 0.19R. Move stop to breakeven at +2R: 0.19R (same). Breakeven at +1R: 0.12R.
  Trail 4 ATR: 0.15R. Target 5R: 0.14R. Sell half at +1R + breakeven: 0.09R. Keep half of best gain after +0.5R: 0.08R
  (wins 64% of the time but earns the least). Target 1R: 0.04R.
- 5-slot $1,000 account (100 random-pick runs, Jan 2024 to Nov 2026): current +$72 median, breakeven@2R +$70,
  breakeven@1R +$66, trail 4ATR +$58, half@1R +$42, trail 2ATR after +1R +$14, keep half after +0.5R +$8.
- Daily-bar replay over the full 2023-2026 period gives the same order.
Verdict: keep the current exits. Only "breakeven at +2R" is a tie; it doesn't add profit.
