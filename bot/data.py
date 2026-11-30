"""Hourly price bars. Alpaca (live use, needs ALPACA_KEY_ID/ALPACA_SECRET_KEY in the server's secret settings)
or Yahoo Finance (tests). Every bar set carries its source and the time it was pulled."""
import os, datetime as dt
import pandas as pd

def hourly_bars(symbols, days=21, source=None):  # 21 days covers 10+ earlier trading days of each hour
    source = source or ("alpaca" if os.environ.get("ALPACA_KEY_ID") else "yahoo")
    pulled = pd.Timestamp.now(tz="UTC")
    if source == "alpaca":
        from alpaca.data.historical import StockHistoricalDataClient
        from alpaca.data.requests import StockBarsRequest
        from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
        c = StockHistoricalDataClient(os.environ["ALPACA_KEY_ID"], os.environ["ALPACA_SECRET_KEY"])
        # 30-minute bars rebuilt into hourly bars that start at :30, matching the bars Lab tested on
        req = StockBarsRequest(symbol_or_symbols=symbols, timeframe=TimeFrame(30, TimeFrameUnit.Minute),
                               start=pulled - pd.Timedelta(days=days), feed="iex")
        df = c.get_stock_bars(req).df.reset_index()
        out = {}
        for s, g in df.groupby("symbol"):
            g = g.set_index("timestamp").tz_convert("America/New_York").between_time("09:30", "15:59")
            g = g.rename(columns=str.title)[["Open","High","Low","Close","Volume"]]
            h = g.resample("60min", offset="30min").agg(dict(Open="first", High="max", Low="min", Close="last", Volume="sum")).dropna()
            out[s] = h[h.index + pd.Timedelta(minutes=60) <= pulled]  # only finished bars (15:30 bar ends at 16:00)
        return out, f"Alpaca market data (IEX feed)", pulled
    import yfinance as yf
    raw = yf.download(symbols, period=f"{days}d", interval="1h", progress=False, auto_adjust=False, group_by="ticker")
    out = {}
    for s in symbols:
        try: d = raw[s][["Open","High","Low","Close","Volume"]].dropna()
        except KeyError: continue
        out[s] = d[d.Volume > 0]
    return out, "Yahoo Finance hourly bars", pulled

def latest_price(symbol):
    """Latest trade price and its time, for Shield's 2-minute freshness check."""
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockLatestTradeRequest
    c = StockHistoricalDataClient(os.environ["ALPACA_KEY_ID"], os.environ["ALPACA_SECRET_KEY"])
    t = c.get_stock_latest_trade(StockLatestTradeRequest(symbol_or_symbols=symbol, feed="iex"))[symbol]
    return float(t.price), pd.Timestamp(t.timestamp)

def spy_uptrend(avg_days=50, source=None):
    """True when SPY's last completed daily close is above the average of its last avg_days closes.
    Today's unfinished bar is never used. Returns (is_up, detail dict with the numbers and their source)."""
    source = source or ("alpaca" if os.environ.get("ALPACA_KEY_ID") else "yahoo")
    today = pd.Timestamp.now(tz="America/New_York").date()
    if source == "alpaca":
        from alpaca.data.historical import StockHistoricalDataClient
        from alpaca.data.requests import StockBarsRequest
        from alpaca.data.timeframe import TimeFrame
        c = StockHistoricalDataClient(os.environ["ALPACA_KEY_ID"], os.environ["ALPACA_SECRET_KEY"])
        df = c.get_stock_bars(StockBarsRequest(symbol_or_symbols="SPY", timeframe=TimeFrame.Day,
                              start=pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=avg_days * 2 + 20), feed="iex")).df
        closes = df.reset_index().set_index("timestamp").close.tz_convert("America/New_York"); src = "Alpaca daily bars (IEX feed)"
    else:
        import yfinance as yf
        d = yf.download("SPY", period="1y", interval="1d", progress=False, auto_adjust=False)
        d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
        closes = d.Close; closes.index = pd.to_datetime(closes.index).tz_localize("America/New_York"); src = "Yahoo daily bars"
    closes = closes[[t.date() < today for t in closes.index]]
    if len(closes) < avg_days: raise ValueError(f"only {len(closes)} SPY daily closes")
    last, avg = float(closes.iloc[-1]), float(closes.iloc[-avg_days:].mean())
    return last > avg, dict(spy_close=round(last, 2), spy_avg=round(avg, 2), close_date=str(closes.index[-1].date()), source=src)
