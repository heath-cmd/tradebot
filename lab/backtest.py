"""Lab: backtest the two starter setups from the rules file on real hourly data.
Data: Yahoo Finance hourly bars (regular US market hours), via yfinance.
Costs: $0 commission, 0.05% slippage on every entry and exit.
Account rules: $1,000 start, 1% risk per trade, max 50% of account per position, max 2 open,
one position per stock, stop new trades for the day at -3% (realized) or after 3 losses in a row.
Entries fill at the next bar's open after a signal bar closes. If a bar touches both stop and
target, the stop is assumed to hit first (conservative). Fractional shares allowed (as on Alpaca)."""
import json, sys
import pandas as pd, yfinance as yf

WATCH = ["AAPL","AMZN","AMD","NVDA","MSFT","GOOGL","META","TSLA","NFLX","JPM",
         "BAC","XOM","INTC","PFE","KO","DIS","UBER","PLTR","SOFI","F"]
SLIP, START, RISK, MAXPOS, MAXOPEN = 0.0005, 1000.0, 0.01, 0.5, 2

def load():
    raw = yf.download(WATCH, period="730d", interval="1h", progress=False, auto_adjust=False, group_by="ticker")
    out = {}
    for s in WATCH:
        d = raw[s][["Open","High","Low","Close","Volume"]].dropna()
        d = d[d.Volume > 0].copy()
        d["sma10"] = d.Close.rolling(10).mean(); d["sma20"] = d.Close.rolling(20).mean()
        d["sma50"] = d.Close.rolling(50).mean()
        hh20 = d.High.shift(1).rolling(20).max(); av20 = d.Volume.shift(1).rolling(20).mean()
        d["ll5"] = d.Low.rolling(5).min()
        d["brk"] = (d.Close > hh20) & (d.Volume >= 1.5 * av20)
        d["pb"] = ((d.Close.shift(1) > d.sma50.shift(1)) & (d.Low <= d.sma20)
                   & (d.Close > d.sma20) & (d.Close > d.Close.shift(1)))
        out[s] = d
    return out

def run(data, setups, start=None, end=None):
    times = sorted(set().union(*[d.index for d in data.values()]))
    times = [t for t in times if (start is None or t >= start) and (end is None or t < end)]
    eq = START; pos = {}; pending = {}; trades = []; peak = START; maxdd = 0.0
    day = None; day_start = eq; streak = 0; halted = False; halts = 0
    def close(s, p, px, t):
        nonlocal eq, streak
        pl = p["sh"] * (px - p["entry"]); p["pnl"] += pl; eq += pl
        trades.append(dict(sym=s, setup=p["setup"], t_in=str(p["t_in"]), t_out=str(t),
                           pnl=round(p["pnl"], 2), R=round(p["pnl"] / p["risk"], 2)))
        streak = streak + 1 if p["pnl"] < 0 else 0
        del pos[s]
    for t in times:
        if t.date() != day:
            day, day_start, streak, halted = t.date(), eq, 0, False
        bars = {s: d.loc[t] for s, d in data.items() if t in d.index}
        for s in [s for s, p in pos.items() if p.get("exit_next") and s in bars]:
            close(s, pos[s], bars[s].Open * (1 - SLIP), t)
        for s in list(pending):
            if s not in bars: continue
            sig = pending.pop(s)
            if halted or len(pos) >= MAXOPEN or s in pos: continue
            if t.hour == 15 and t.minute >= 30: continue
            entry = bars[s].Open * (1 + SLIP); rps = entry - sig["stop"]
            if rps <= 0: continue
            sh = min(eq * RISK / rps, eq * MAXPOS / entry)
            pos[s] = dict(setup=sig["setup"], entry=entry, stop=sig["stop"], target=entry + 2 * rps,
                          sh=sh, risk=sh * rps, half=False, t_in=t, pnl=0.0)
        for s in list(pos):
            if s not in bars: continue
            p, r = pos[s], bars[s]
            if r.Low <= p["stop"]:
                close(s, p, min(r.Open, p["stop"]) * (1 - SLIP), t); continue
            if not p["half"] and r.High >= p["target"]:
                px = max(r.Open, p["target"]) * (1 - SLIP); q = p["sh"] / 2
                p["pnl"] += q * (px - p["entry"]); eq += q * (px - p["entry"]); p["sh"] -= q; p["half"] = True
            trail = r.sma10 if p["setup"] == "breakout" else r.sma20
            if r.Close < trail: p["exit_next"] = True
        if eq <= day_start * 0.97 or streak >= 3:
            if not halted: halts += 1
            halted = True
        if not halted:
            for s, r in bars.items():
                if s in pos or s in pending: continue
                if "breakout" in setups and r.brk: pending[s] = dict(setup="breakout", stop=r.Low - 0.01)
                elif "pullback" in setups and r.pb: pending[s] = dict(setup="pullback", stop=r.ll5 - 0.01)
        mark = eq + sum(p["sh"] * (bars[s].Close - p["entry"]) for s, p in pos.items() if s in bars)
        peak = max(peak, mark); maxdd = max(maxdd, (peak - mark) / peak)
    return trades, eq, maxdd, halts

def stats(trades, eq, maxdd, halts):
    df = pd.DataFrame(trades)
    if df.empty: return dict(trades=0)
    w, l = df[df.pnl > 0], df[df.pnl <= 0]
    s = 0; worst = 0
    for x in df.pnl:
        s = s + 1 if x <= 0 else 0; worst = max(worst, s)
    return dict(trades=len(df), win_rate=round(len(w) / len(df) * 100, 1),
                avg_win=round(w.pnl.mean(), 2) if len(w) else 0, avg_loss=round(l.pnl.mean(), 2) if len(l) else 0,
                avg_R=round(df.R.mean(), 3), total_pnl=round(eq - START, 2), end_balance=round(eq, 2),
                worst_losing_streak=worst, max_drawdown_pct=round(maxdd * 100, 1), days_halted=halts)

if __name__ == "__main__":
    data = load()
    first = min(d.index[0] for d in data.values()); last = max(d.index[-1] for d in data.values())
    mid = first + (last - first) / 2
    res = dict(source="Yahoo Finance hourly bars via yfinance", first_bar=str(first), last_bar=str(last),
               pulled_at=pd.Timestamp.now(tz="UTC").isoformat(), watchlist=WATCH, split_date=str(mid))
    for name, setups in [("breakout", ["breakout"]), ("pullback", ["pullback"]), ("both", ["breakout", "pullback"])]:
        tr, eq, dd, h = run(data, setups)
        res[name] = dict(full=stats(tr, eq, dd, h),
                         first_half=stats(*run(data, setups, end=mid)),
                         second_half=stats(*run(data, setups, start=mid)))
        pd.DataFrame(tr).to_csv(f"/mnt/project-files/tradebot/lab/trades_{name}.csv", index=False)
    json.dump(res, open("/mnt/project-files/tradebot/lab/results.json", "w"), indent=2, default=str)
    print(json.dumps(res, indent=2, default=str))
