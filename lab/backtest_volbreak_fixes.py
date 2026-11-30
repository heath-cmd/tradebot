"""Lab: two fixes to the heavy-volume breakout, decided before looking at results.
Fix 1 (same-hour volume): volume must be 3x the average of the SAME hour of day over the prior 10 trading days,
so the opening hour is compared with other opening hours.
Fix 2 (market filter): only take breakouts on days when SPY's previous daily close was above its 50-day average.
Everything else matches backtest_volbreak.py (same 59 stocks, account rules, exits, costs)."""
import json, sys
sys.path.insert(0, "/mnt/project-files/tradebot/lab")
import pandas as pd, yfinance as yf
import backtest as bt
from backtest_volbreak import WATCH

def load():
    raw = yf.download(WATCH, period="730d", interval="1h", progress=False, auto_adjust=False, group_by="ticker")
    spy = yf.download("SPY", period="5y", interval="1d", progress=False, auto_adjust=False)
    spy.columns = [c[0] if isinstance(c, tuple) else c for c in spy.columns]
    up = (spy.Close > spy.Close.rolling(50).mean()).shift(1)  # yesterday's close vs its 50-day average: no peeking
    up.index = pd.to_datetime(up.index).date
    out = {}
    for s in WATCH:
        try: d = raw[s][["Open","High","Low","Close","Volume"]].dropna()
        except KeyError: continue
        d = d[d.Volume > 0].copy()
        if len(d) < 200: continue
        d["sma10"] = d.Close.rolling(10).mean(); d["sma20"] = d.Close.rolling(20).mean()
        hh20 = d.High.shift(1).rolling(20).max(); av20 = d.Volume.shift(1).rolling(20).mean()
        hod = d.index.strftime("%H:%M")
        same_hr = d.Volume.groupby(hod).transform(lambda v: v.shift(1).rolling(10, min_periods=5).mean())
        mkt = pd.Series([bool(up.get(t.date(), False)) for t in d.index], index=d.index)
        base = (d.Close > hh20) & d.Close.between(2, 50)
        d["v_now"] = base & (d.Volume >= 3 * av20)
        d["v_fix1"] = base & (d.Volume >= 3 * same_hr)
        d["v_fix2"] = d.v_now & mkt
        d["v_both"] = d.v_fix1 & mkt
        d["pb"] = False
        out[s] = d
    return out

if __name__ == "__main__":
    data = load()
    first = min(d.index[0] for d in data.values()); last = max(d.index[-1] for d in data.values())
    mid = first + (last - first) / 2; jun = pd.Timestamp("2026-06-01", tz=first.tz)
    res = dict(source="Yahoo Finance hourly bars (59 stocks) + SPY daily, via yfinance", first_bar=str(first), last_bar=str(last),
               pulled_at=pd.Timestamp.now(tz="UTC").isoformat(), split_date=str(mid))
    for v in ["v_now", "v_fix1", "v_fix2", "v_both"]:
        for d in data.values(): d["brk"] = d[v]
        tr, eq, dd, h = bt.run(data, ["breakout"]); df = pd.DataFrame(tr)
        r = dict(full=bt.stats(tr, eq, dd, h), first_half=bt.stats(*bt.run(data, ["breakout"], end=mid)),
                 second_half=bt.stats(*bt.run(data, ["breakout"], start=mid)),
                 since_jun_2026=bt.stats(*bt.run(data, ["breakout"], start=jun)))
        if len(df):
            r["by_month"] = df.assign(m=df.t_in.str[:7]).groupby("m").pnl.sum().round(0).to_dict()
            r["top5_pnl"] = round(df.pnl.nlargest(5).sum(), 2)
            r["opening_hour_share"] = round((pd.to_datetime(df.t_in, utc=True).dt.tz_convert("America/New_York").dt.strftime("%H:%M") == "10:30").mean() * 100, 1)
        res[v] = r
        df.to_csv(f"/mnt/project-files/tradebot/lab/trades_volbreak_{v}.csv", index=False)
    json.dump(res, open("/mnt/project-files/tradebot/lab/results_volbreak_fixes.json", "w"), indent=2, default=str)
    for v in ["v_now", "v_fix1", "v_fix2", "v_both"]:
        r = res[v]; print(v, {k: r[k] for k in ("full", "second_half", "since_jun_2026")}, r.get("top5_pnl"), r.get("opening_hour_share"))
