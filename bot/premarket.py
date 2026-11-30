"""Premarket gap alert: before the open, lists watchlist stocks trading well above or below yesterday's close.
Alerts only. Nothing here places, sizes or approves a trade."""
import os
import pandas as pd

ET = "America/New_York"

def snapshot(symbols, now=None):
    """Yesterday's close, latest premarket price and premarket volume for each symbol (Alpaca IEX feed).
    Returns ({symbol: dict(prev_close, price, price_time, volume)}, source)."""
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    c = StockHistoricalDataClient(os.environ["ALPACA_KEY_ID"], os.environ["ALPACA_SECRET_KEY"])
    now = now or pd.Timestamp.now(tz=ET); today = now.date()
    daily = c.get_stock_bars(StockBarsRequest(symbol_or_symbols=symbols, timeframe=TimeFrame.Day,
                             start=now - pd.Timedelta(days=10), feed="iex")).df.reset_index()
    mins = c.get_stock_bars(StockBarsRequest(symbol_or_symbols=symbols, timeframe=TimeFrame.Minute,
                            start=now.normalize() + pd.Timedelta(hours=4), end=now, feed="iex")).df.reset_index()
    out = {}
    for s in symbols:
        d = daily[daily.symbol == s].copy()
        d = d[[pd.Timestamp(t).tz_convert(ET).date() < today for t in d.timestamp]]
        m = mins[mins.symbol == s] if len(mins) else mins
        if d.empty or m.empty: continue
        out[s] = dict(prev_close=float(d.close.iloc[-1]), price=float(m.close.iloc[-1]),
                      price_time=str(pd.Timestamp(m.timestamp.iloc[-1]).tz_convert(ET)), volume=int(m.volume.sum()))
    return out, "Alpaca 1-minute and daily bars (IEX feed: one exchange, so volume looks low premarket)"

def gaps(snap, min_gap_pct):
    rows = []
    for s, x in snap.items():
        g = (x["price"] / x["prev_close"] - 1) * 100
        if abs(g) >= min_gap_pct: rows.append(dict(symbol=s, gap_pct=round(g, 1), **x))
    return sorted(rows, key=lambda r: -abs(r["gap_pct"]))

def message(rows, min_gap_pct, checked, when):
    head = f"Premarket gaps, {when} (alerts only, no trades)"
    if not rows: return f"{head}\nNo watchlist stocks are {min_gap_pct:g}%+ above or below yesterday's close ({checked} with premarket trades)."
    def line(r): return f"{r['symbol']} {'+' if r['gap_pct'] > 0 else ''}{r['gap_pct']}% at ${r['price']:.2f} (prev ${r['prev_close']:.2f}), {r['volume']:,} sh"
    up = [line(r) for r in rows if r["gap_pct"] > 0]; dn = [line(r) for r in rows if r["gap_pct"] < 0]
    parts = [head] + (["UP:"] + up if up else []) + (["DOWN:"] + dn if dn else [])
    parts.append(f"{checked} watchlist stocks had premarket trades. Volume is from one exchange (IEX).")
    return "\n".join(parts)
