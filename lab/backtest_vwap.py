"""Lab: Joseph's VWAP pullback day trade (Nov 29, 2026), on 5-minute bars, long only.
Exact rules used (decided before seeing results):
  Stocks: prior close above $10 and 20-day average volume above 1M shares (point in time, so no hindsight list).
  Relative volume > 2: volume so far today is at least 2x the average volume by the same time over the prior 10 days.
  Strong move above VWAP: earlier today a 5-minute bar closed at least 1% above VWAP.
  Pullback to VWAP: later, a bar's low comes within 0.2% of VWAP (or dips below it).
  Bullish reversal candle at VWAP: that same bar closes above VWAP, above its open, in the top 40% of its range.
  Signal bars that close 9:45 AM to 1:00 PM Eastern. Entry at the next bar's open.
  Stop 1 cent below the pullback low (lowest low of the signal bar and the 2 bars before it).
  Half off at 2R. The rest is sold at the next open after a 5-minute close below the 9 EMA, or at the stop.
  Flat by 3:55 PM Eastern. One trade per stock per day. Costs: 0.05% slippage each way, $0 commission.
Account: $1,000, 0.5% risk per trade, max 50% of the account per position, no borrowing, -3% / 3-losses daily stop.
Data: Alpaca 5-minute bars (all exchanges), 12 months; or Yahoo 5-minute bars (last 60 days) with the 'yahoo' argument.
Run on the VM:  python lab/backtest_vwap.py alpaca   (writes results_vwap.json and trades_vwap.csv to OUT)"""
import os, sys, json, math, time, re, random
import pandas as pd, numpy as np

ET = "America/New_York"; START, RISK, MAXPOS, SLIP = 1000.0, 0.005, 0.5, 0.0005
MONTHS = 12
OUT = os.environ.get("OUT", "/var/lib/tradebot/lab" if os.path.isdir("/var/lib/tradebot") else os.path.dirname(os.path.abspath(__file__)))
def say(*a): print(*a, flush=True)

def trades_for_symbol(sym, bars, eligible_days):
    """bars: 5-minute bars (ET index) for many days. eligible_days: set of dates passing price/volume filters."""
    bars = bars.between_time("09:30", "15:55")
    if bars.empty: return []
    day = bars.index.date; slot = bars.index.strftime("%H:%M")
    cum = bars.Volume.groupby(day).cumsum()
    piv = pd.DataFrame(dict(d=day, s=slot, c=cum.values)).pivot_table(index="d", columns="s", values="c")
    avg = piv.shift(1).rolling(10, min_periods=5).mean()
    out = []
    for d, g in bars.groupby(day):
        if d not in eligible_days or d not in avg.index or len(g) < 40: continue
        a = avg.loc[d]
        if a.isna().all(): continue
        g = g.copy(); s = g.index.strftime("%H:%M")
        g["rvol"] = g.Volume.cumsum().values / a.reindex(s).values
        tp = (g.High + g.Low + g.Close) / 3; g["vwap"] = (tp * g.Volume).cumsum() / g.Volume.cumsum()
        g["ema9"] = g.Close.ewm(span=9, adjust=False).mean()
        rows = g.reset_index().to_dict("records"); tcol = g.index.name or "index"
        strong = False
        for i, r in enumerate(rows[:-1]):
            if r["Close"] >= r["vwap"] * 1.01: strong = True; continue
            close_t = (r[tcol] + pd.Timedelta(minutes=5)).strftime("%H:%M")
            if not strong or close_t < "09:45": continue
            if close_t > "13:00": break
            rng_ = r["High"] - r["Low"]
            if (r["Low"] <= r["vwap"] * 1.002 and r["Close"] > r["vwap"] and r["Close"] > r["Open"] and rng_ > 0
                    and (r["Close"] - r["Low"]) >= 0.6 * rng_ and r["rvol"] >= 2 and r["Close"] > 10):
                e = rows[i + 1]; entry = e["Open"] * (1 + SLIP); stop = min(x["Low"] for x in rows[max(0, i - 2):i + 1]) - 0.01
                rps = entry - stop
                if rps <= 0: break
                target = entry + 2 * rps; half = False; parts = []; nxt = False; bt = e[tcol]
                for b in rows[i + 1:]:
                    bt = b[tcol]
                    if nxt: parts.append((0.5 if half else 1.0, b["Open"] * (1 - SLIP))); break
                    if b["Low"] <= stop: parts.append((0.5 if half else 1.0, min(b["Open"], stop) * (1 - SLIP))); break
                    if not half and b["High"] >= target: parts.append((0.5, max(b["Open"], target) * (1 - SLIP))); half = True
                    if bt.strftime("%H:%M") >= "15:50": parts.append((0.5 if half else 1.0, b["Close"] * (1 - SLIP))); break
                    if half and b["Close"] < b["ema9"]: nxt = True
                else: parts.append((0.5 if half else 1.0, rows[-1]["Close"] * (1 - SLIP)))
                R = sum(f * (px - entry) for f, px in parts) / rps
                out.append(dict(sym=sym, day=str(d), t_sig=r[tcol], t_in=e[tcol], t_out=bt, entry=entry, stop=stop, rps=rps, parts=parts, R=R))
                break  # one trade per stock per day
    return out

def simulate(T, slots=1, seed=None):
    """Account: up to `slots` trades at once, random pick when several fire on the same bar."""
    rng = random.Random(seed); T = sorted(T, key=lambda x: (x["t_in"], rng.random()))
    eq = START; open_ = []; done = []; day = None; day_start = eq; streak = 0; halted = False; peak = eq; dd = 0
    for c in T:
        for x in [x for x in open_ if x[0] <= c["t_in"]]:
            eq += x[2]; open_.remove(x); streak = streak + 1 if x[2] < 0 else 0; peak = max(peak, eq); dd = max(dd, (peak - eq) / peak)
            if eq <= day_start * 0.97 or streak >= 3: halted = True
        if c["t_in"].date() != day:
            day, day_start, streak, halted = c["t_in"].date(), eq, 0, False
        if halted or len(open_) >= slots: continue
        used = sum(x[1] for x in open_)
        sh = math.floor(min(eq * RISK / c["rps"], eq * MAXPOS / c["entry"], max(eq - used, 0) / c["entry"]))
        if sh < 1: continue
        pnl = sum(f * sh * (px - c["entry"]) for f, px in c["parts"])
        open_.append((c["t_out"], sh * c["entry"], pnl))
        done.append(dict(sym=c["sym"], t_in=str(c["t_in"]), t_out=str(c["t_out"]), shares=sh, entry=round(c["entry"], 2),
                         stop=round(c["stop"], 2), pnl=round(pnl, 2), R=round(c["R"], 2)))
    for x in open_: eq += x[2]
    return done, eq, dd

def stats(done, eq, dd):
    df = pd.DataFrame(done)
    if df.empty: return dict(trades=0)
    w, l = df[df.pnl > 0], df[df.pnl <= 0]; s = worst = 0
    for x in df.pnl: s = s + 1 if x <= 0 else 0; worst = max(worst, s)
    return dict(trades=len(df), win_rate=round(len(w) / len(df) * 100, 1), avg_win=round(w.pnl.mean(), 2) if len(w) else 0,
                avg_loss=round(l.pnl.mean(), 2) if len(l) else 0, total_pnl=round(eq - START, 2), worst_losing_streak=worst,
                max_drawdown_pct=round(dd * 100, 1), best5_pnl=round(df.pnl.nlargest(5).sum(), 2))

# ---------- data ----------
def alpaca_data():
    from alpaca.trading.client import TradingClient
    from alpaca.trading.requests import GetAssetsRequest
    from alpaca.trading.enums import AssetStatus, AssetClass
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
    from alpaca.data.enums import Adjustment
    k, s_ = os.environ["ALPACA_KEY_ID"], os.environ["ALPACA_SECRET_KEY"]
    tc = TradingClient(k, s_, paper=True); dc = StockHistoricalDataClient(k, s_)
    syms = sorted(a.symbol for a in tc.get_all_assets(GetAssetsRequest(status=AssetStatus.ACTIVE, asset_class=AssetClass.US_EQUITY))
                  if a.tradable and getattr(a.exchange, "value", str(a.exchange)) in {"NYSE", "NASDAQ", "AMEX"}
                  and re.fullmatch(r"[A-Z]{1,5}", a.symbol) and not (len(a.symbol) == 5 and a.symbol[-1] in "WURZ"))
    end = pd.Timestamp.now(tz="UTC") - pd.Timedelta(minutes=20); start = end - pd.DateOffset(months=MONTHS) - pd.Timedelta(days=45)
    say(f"{len(syms)} stocks. Daily bars for the price and volume filter...")
    elig = {}
    for i in range(0, len(syms), 200):
        df = dc.get_stock_bars(StockBarsRequest(symbol_or_symbols=syms[i:i + 200], timeframe=TimeFrame.Day, start=start, end=end,
                               feed="sip", adjustment=Adjustment.RAW)).df
        if df.empty: continue
        for s, g in df.reset_index().groupby("symbol"):
            g = g.set_index(pd.to_datetime(g.timestamp).dt.tz_convert(ET).dt.date)
            ok = (g.close.shift(1) > 10) & (g.volume.shift(1).rolling(20, min_periods=15).mean() > 1e6)
            days = set(g.index[ok]);
            if days: elig[s] = days
    say(f"  {len(elig)} stocks were above $10 with 1M+ average volume at some point")
    test_start = (end - pd.DateOffset(months=MONTHS)).date()
    def bars_for(s):
        df = dc.get_stock_bars(StockBarsRequest(symbol_or_symbols=s, timeframe=TimeFrame(5, TimeFrameUnit.Minute), start=start, end=end,
                               feed="sip", adjustment=Adjustment.RAW)).df
        if df.empty: return df
        df = df.reset_index().set_index("timestamp").tz_convert(ET)
        return df.rename(columns=str.title)[["Open", "High", "Low", "Close", "Volume"]]
    return {s: {d for d in v if d >= test_start} for s, v in elig.items()}, bars_for, "Alpaca 5-minute and daily bars (all exchanges, raw prices)"

def yahoo_data(symbols):
    import yfinance as yf
    raw = yf.download(symbols, period="60d", interval="5m", progress=False, auto_adjust=False, group_by="ticker", prepost=False)
    cache = {}
    for s in symbols:
        try: d = raw[s][["Open", "High", "Low", "Close", "Volume"]].dropna()
        except KeyError: continue
        d.index = d.index.tz_convert(ET); cache[s] = d[d.Volume > 0]
    elig = {s: set(sorted(set(d.index.date))[10:]) for s, d in cache.items() if len(d) and d.Close.iloc[-1] > 10}  # liquid names, after 10 days of history
    return elig, lambda s: cache[s], "Yahoo 5-minute bars (last 60 days)"

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "alpaca"
    if mode == "yahoo":
        elig, bars_for, src = yahoo_data(sys.argv[2].split(","))
    else:
        elig, bars_for, src = alpaca_data()
    T = []
    for k, s in enumerate(sorted(elig)):
        try: b = bars_for(s)
        except Exception as e: say(f"  {s}: {str(e)[:80]}"); time.sleep(2); continue
        if len(b): T += trades_for_symbol(s, b, elig[s])
        if mode != "yahoo": time.sleep(0.3)
        if k % 100 == 99: say(f"  {k + 1}/{len(elig)} stocks checked, {len(T)} setups")
    A = pd.DataFrame(T)
    res = dict(source=src, run_at=pd.Timestamp.now(tz="UTC").isoformat(), stocks=len(elig), setups=len(T))
    if len(A):
        A["month"] = pd.to_datetime(A.day).dt.strftime("%Y-%m")
        res["all_setups"] = dict(count=len(A), win_rate=round((A.R > 0).mean() * 100, 1), avg_R=round(A.R.mean(), 3), median_R=round(A.R.median(), 2),
                                 avg_R_by_month=A.groupby("month").R.mean().round(2).to_dict(), count_by_month=A.groupby("month").size().to_dict(),
                                 top5pct_share_of_total_R=round(A.R.nlargest(max(1, len(A) // 20)).sum() / A.R.sum(), 2) if A.R.sum() else None)
        mid = pd.Timestamp(min(A.day)) + (pd.Timestamp(max(A.day)) - pd.Timestamp(min(A.day))) / 2
        res["avg_R_first_half"] = round(A[pd.to_datetime(A.day) < mid].R.mean(), 3); res["avg_R_second_half"] = round(A[pd.to_datetime(A.day) >= mid].R.mean(), 3)
        for slots in (1, 3):
            runs = [stats(*simulate(T, slots, seed)) for seed in range(100)]
            p = np.array([r.get("total_pnl", 0) for r in runs])
            res[f"account_{slots}_slot"] = dict(median_pnl=round(float(np.median(p)), 2), p10=round(float(np.percentile(p, 10)), 2),
                                                p90=round(float(np.percentile(p, 90)), 2), profitable_runs_pct=round(float((p > 0).mean() * 100)),
                                                example_run=runs[0])
        pd.DataFrame(simulate(T, 1, 0)[0]).to_csv(os.path.join(OUT, "trades_vwap.csv"), index=False)
        A.drop(columns=["parts"]).to_csv(os.path.join(OUT, "setups_vwap.csv"), index=False)
    os.makedirs(OUT, exist_ok=True)
    json.dump(res, open(os.path.join(OUT, "results_vwap.json"), "w"), indent=2, default=str)
    say("\n===== VWAP PULLBACK BACKTEST RESULTS (safe to share, no keys) =====")
    say(json.dumps(res, indent=2, default=str))
