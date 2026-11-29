"""Lab: heavy-volume breakout. Hourly bar closes above the highest high of the prior 20 bars,
on volume at least 3x the prior 20-bar average, with the close between $2 and $50.
Same account rules, stops, exits and costs as backtest.py. Data: Yahoo Finance hourly bars."""
import json, sys
sys.path.insert(0, "/mnt/project-files/tradebot/lab")
import pandas as pd, yfinance as yf
import backtest as bt

WATCH = ["SOFI","F","PLTR","INTC","NIO","RIVN","LCID","AAL","CCL","SNAP","HOOD","MARA","RIOT","CLSK",
 "SIRI","T","PFE","BAC","WBD","NU","GRAB","OPEN","PLUG","SOUN","BBAI","IONQ","RGTI","QBTS","RKLB","ACHR",
 "JOBY","HIMS","AFRM","UPST","DKNG","BB","NOK","VALE","KGC","AG","HL","CDE","AMC","GME","TLRY","SNDL",
 "LUMN","M","KSS","GAP","CLF","AA","DVN","RIG","ET","UBER","AMD","CSCO","KMI","CMCSA"]

def load():
    raw = yf.download(WATCH, period="730d", interval="1h", progress=False, auto_adjust=False, group_by="ticker")
    out = {}
    for s in WATCH:
        try: d = raw[s][["Open","High","Low","Close","Volume"]].dropna()
        except KeyError: continue
        d = d[d.Volume > 0].copy()
        if len(d) < 200: continue
        d["sma10"] = d.Close.rolling(10).mean(); d["sma20"] = d.Close.rolling(20).mean()
        hh20 = d.High.shift(1).rolling(20).max(); av20 = d.Volume.shift(1).rolling(20).mean()
        d["brk"] = (d.Close > hh20) & (d.Volume >= 3 * av20) & d.Close.between(2, 50)
        d["pb"] = False
        out[s] = d
    return out

if __name__ == "__main__":
    data = load()
    first = min(d.index[0] for d in data.values()); last = max(d.index[-1] for d in data.values())
    mid = first + (last - first) / 2
    tr, eq, dd, h = bt.run(data, ["breakout"])
    res = dict(source="Yahoo Finance hourly bars via yfinance", first_bar=str(first), last_bar=str(last),
               pulled_at=pd.Timestamp.now(tz="UTC").isoformat(), symbols_with_data=sorted(data), split_date=str(mid),
               full=bt.stats(tr, eq, dd, h), first_half=bt.stats(*bt.run(data, ["breakout"], end=mid)),
               second_half=bt.stats(*bt.run(data, ["breakout"], start=mid)))
    df = pd.DataFrame(tr); df.to_csv("/mnt/project-files/tradebot/lab/trades_volbreak.csv", index=False)
    res["by_year"] = df.assign(y=df.t_in.str[:4]).groupby("y").pnl.agg(["count","sum"]).round(2).to_dict()
    res["top5_share_of_profit"] = round(df.pnl.nlargest(5).sum(), 2)
    json.dump(res, open("/mnt/project-files/tradebot/lab/results_volbreak.json", "w"), indent=2, default=str)
    print(json.dumps(res, indent=2, default=str))
