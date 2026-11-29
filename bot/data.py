"""Hourly price bars. Alpaca (live use, needs ALPACA_KEY_ID/ALPACA_SECRET_KEY in the server's secret settings)
or Yahoo Finance (tests). Every bar set carries its source and the time it was pulled."""
import os, datetime as dt
import pandas as pd

def hourly_bars(symbols, days=10, source=None):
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
