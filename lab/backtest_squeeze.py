"""Lab: short squeeze strategy on 1-minute bars.
Watchlist (refreshed each FINRA short-interest report, usable from its publication date,
7 business days after the settlement date):
  listed US stock, days to cover >= 4, avg daily volume >= 500,000,
  short interest >= 20% of float, float < 100 million shares, price $2 to $50.
Trigger (1-minute bars, 9:35 AM to 3:30 PM Eastern):
  close above the day's high so far, volume >= 5x the average of the prior 30 bars, close above VWAP.
Trade: enter at the next bar's open. Stop just below the trigger bar's low. Sell half at 2x risk.
  Sell the rest at the next open after a close below the 9-bar average. Anything still open is sold at 3:55 PM ET.
Account: $1,000, 0.5% risk per trade, max 50% of the account per position, whole shares,
  one squeeze trade at a time, stop for the day at -3% or after 3 losses in a row.
Costs: $0 commission, 0.10% slippage each way (v2: 0.50%) (wider than the breakout test, since squeezing stocks have wider spreads).
Data: FINRA equity short interest files (cdn.finra.org); float from Yahoo Finance (TODAY's float, applied to the
  past, which flatters results a little); 1-minute bars from Alpaca (needs ALPACA_KEY_ID / ALPACA_SECRET_KEY).
Run on the VM (v2 is the default; takes 1 to 3 hours the first time, mostly float lookups):
  sudo bash -c 'set -a; . /etc/tradebot.env; set +a; nohup ~tradebot/tradebot/.venv/bin/python ~tradebot/tradebot/lab/backtest_squeeze.py v2 > /var/lib/tradebot/squeeze_v2.log 2>&1 &'
"""
import csv, io, json, math, os, sys, time, datetime as dt
import pandas as pd, requests

MONTHS = int(os.environ.get("SQUEEZE_MONTHS", "12"))
OUT = os.environ.get("SQUEEZE_OUT", os.path.join(os.environ.get("DATA_DIR", os.path.dirname(__file__)), "lab"))
START, RISK, MAXPOS, SLIP = 1000.0, 0.005, 0.5, 0.001
PRICE = (2, 50)
LISTED = {"NNM", "NYSE", "ARCA", "SC", "BZX", "AMEX", "TXSE", "NCM", "NGM", "NSC"}
ET = "America/New_York"
os.makedirs(OUT, exist_ok=True)
def say(*a): print(*a, flush=True)

# ---------- 1. FINRA short interest reports ----------
def bdays_back(d, n=5):
    for i in range(n):
        x = d - dt.timedelta(days=i)
        if x.weekday() < 5: yield x
def finra_file(d):
    url = f"https://cdn.finra.org/equity/otcmarket/biweekly/shrt{d:%Y%m%d}.csv"
    r = requests.get(url, timeout=60)
    return r.text if r.status_code == 200 and len(r.content) > 100000 else None
def reports(months):
    today = dt.date.today(); out = []
    first = (pd.Timestamp(today) - pd.DateOffset(months=months + 1)).date().replace(day=1)
    m = first
    while m <= today:
        last = (pd.Timestamp(m) + pd.offsets.MonthEnd(0)).date()
        for target in (m.replace(day=15), last):
            for d in bdays_back(target):
                if d > today: continue
                txt = finra_file(d)
                if txt: out.append((d, txt)); break
        m = (pd.Timestamp(m) + pd.DateOffset(months=1)).date()
    return out
def parse(txt):
    rows = list(csv.DictReader(io.StringIO(txt), delimiter="|"))
    keep = []
    for r in rows:
        try:
            if r["marketClassCode"] not in LISTED: continue
            keep.append(dict(sym=r["symbolCode"], mkt=r["marketClassCode"], short=float(r["currentShortPositionQuantity"] or 0),
                             adv=float(r["averageDailyVolumeQuantity"] or 0), dtc=float(r["daysToCoverQuantity"] or 0)))
        except (KeyError, ValueError): continue
    return keep

# ---------- 2. float (today's) ----------
FLOAT_CACHE = os.path.join(OUT, "float_cache.json")
def floats(symbols):
    import yfinance as yf
    cache = {}
    for path in (os.path.join(os.path.dirname(os.path.abspath(__file__)), "float_cache.json"), FLOAT_CACHE):  # repo copy, then local
        try: cache.update({k: v for k, v in json.load(open(path)).items() if v is not None})
        except Exception: pass
    todo = [s for s in symbols if s not in cache]
    say(f"Looking up float for {len(todo)} stocks (cached {len(symbols) - len(todo)})...")
    for i, s in enumerate(todo):
        try: cache[s] = yf.Ticker(s.replace(".", "-")).info.get("floatShares") or 0  # 0 = Yahoo has no float for it
        except Exception: pass  # blocked or failed: not cached, so it is retried next run
        if i % 25 == 24: json.dump(cache, open(FLOAT_CACHE, "w")); say(f"  {i + 1}/{len(todo)}")
    json.dump(cache, open(FLOAT_CACHE, "w"))
    miss = sum(1 for s in symbols if s not in cache)
    say(f"  float found for {len(symbols) - miss}/{len(symbols)} stocks" + ("  WARNING: many missing, Yahoo may be limiting requests" if miss > len(symbols) * 0.3 else ""))
    return cache

# ---------- 3. 1-minute bars ----------
def minute_bars(sym, start, end, source, raw=False):
    if source == "yahoo":
        import yfinance as yf
        d = yf.download(sym, start=start, end=end, interval="1m", progress=False, auto_adjust=False)
        if d.empty: return d
        d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
        return d.tz_convert(ET)[["Open", "High", "Low", "Close", "Volume"]]
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    from alpaca.data.enums import Adjustment
    c = StockHistoricalDataClient(os.environ["ALPACA_KEY_ID"], os.environ["ALPACA_SECRET_KEY"])
    for feed in ("sip", "iex"):
        try:
            req = StockBarsRequest(symbol_or_symbols=sym, timeframe=TimeFrame.Minute, start=start, end=end,
                                   feed=feed, adjustment=Adjustment.RAW if raw else Adjustment.SPLIT)
            df = c.get_stock_bars(req).df
            break
        except Exception as e:
            err = e; df = None
    if df is None or df.empty: return pd.DataFrame()
    df = df.reset_index().set_index("timestamp").tz_convert(ET).rename(columns=str.title)
    return df[["Open", "High", "Low", "Close", "Volume"]]

# ---------- 4. trades for one stock in one window ----------
def trades_for(sym, d):
    d = d.between_time("09:30", "15:59").copy()
    if d.empty: return []
    day = d.index.date
    d["day_high_before"] = d.groupby(day).High.transform(lambda x: x.cummax().shift(1))
    d["vol30"] = d.Volume.shift(1).rolling(30).mean()
    tp = (d.High + d.Low + d.Close) / 3
    d["vwap"] = (tp * d.Volume).groupby(day).cumsum() / d.Volume.groupby(day).cumsum()
    d["sma9"] = d.Close.rolling(9).mean()
    rows = d.reset_index().to_dict("records"); tcol = d.index.name or "index"
    out, i, n = [], 0, len(rows)
    while i < n - 1:
        r = rows[i]; t = r[tcol]
        hm = t.strftime("%H:%M")
        sig = ("09:35" <= hm < "15:30" and PRICE[0] <= r["Close"] <= PRICE[1] and r["day_high_before"] == r["day_high_before"]
               and r["Close"] > r["day_high_before"] and r["vol30"] and r["Volume"] >= 5 * r["vol30"] and r["Close"] > r["vwap"])
        if not sig: i += 1; continue
        e = rows[i + 1]
        if e[tcol].date() != t.date(): i += 1; continue
        entry = e["Open"] * (1 + SLIP); stop = r["Low"] - 0.01; rps = entry - stop
        if rps <= 0: i += 1; continue
        target = entry + 2 * rps; half = False; parts = []; j = i + 1; exit_next = False
        while j < n:
            b = rows[j]; bt = b[tcol]
            if bt.date() != t.date(): break
            if exit_next: parts.append((1.0 if not half else 0.5, b["Open"] * (1 - SLIP), bt, "trail")); break
            if b["Low"] <= stop: parts.append((1.0 if not half else 0.5, min(b["Open"], stop) * (1 - SLIP), bt, "stop")); break
            if not half and b["High"] >= target: parts.append((0.5, max(b["Open"], target) * (1 - SLIP), bt, "target")); half = True
            if bt.strftime("%H:%M") >= "15:55": parts.append((1.0 if not half else 0.5, b["Close"] * (1 - SLIP), bt, "end of day")); break
            if b["sma9"] == b["sma9"] and b["Close"] < b["sma9"]: exit_next = True
            j += 1
        if not parts or sum(p[0] for p in parts) < 0.99:
            last = rows[min(j, n - 1) - 1]; parts.append((1.0 - sum(p[0] for p in parts), last["Close"] * (1 - SLIP), last[tcol], "data end"))
        out.append(dict(sym=sym, t_signal=t, t_in=e[tcol], t_out=parts[-1][2], entry=entry, stop=stop, rps=rps,
                        parts=[(f, px) for f, px, _, _ in parts], how=parts[-1][3]))
        i = max(j, i + 1)
    return out

# ---------- 4b. v3 gap and go ----------
def gap_go_trades(sym, d):
    """Opening range = 9:30-9:34. From 9:35 to 11:00 ET, the first 1-minute close above the range high and above VWAP
    triggers. Entry next open, stop just below the range low, half at 2x risk, rest on a close below the 9-bar average,
    out by 3:55 PM ET. One trade per stock per day."""
    d = d.between_time("09:30", "15:59").copy()
    if len(d) < 10: return []
    orng = d.between_time("09:30", "09:34")
    if len(orng) < 3: return []
    oh, ol = orng.High.max(), orng.Low.min()
    tp = (d.High + d.Low + d.Close) / 3; d["vwap"] = (tp * d.Volume).cumsum() / d.Volume.cumsum(); d["sma9"] = d.Close.rolling(9).mean()
    rows = d.reset_index().to_dict("records"); tcol = d.index.name or "index"
    for i, r in enumerate(rows[:-1]):
        hm = r[tcol].strftime("%H:%M")
        if hm < "09:35": continue
        if hm > "11:00": return []
        if r["Close"] > oh and r["Close"] > r["vwap"] and PRICE[0] <= r["Close"] <= PRICE[1]:
            e = rows[i + 1]; entry = e["Open"] * (1 + SLIP); stop = ol - 0.01; rps = entry - stop
            if rps <= 0: return []
            target = entry + 2 * rps; half = False; parts = []; exit_next = False
            for b in rows[i + 1:]:
                bt = b[tcol]
                if exit_next: parts.append((0.5 if half else 1.0, b["Open"] * (1 - SLIP))); break
                if b["Low"] <= stop: parts.append((0.5 if half else 1.0, min(b["Open"], stop) * (1 - SLIP))); break
                if not half and b["High"] >= target: parts.append((0.5, max(b["Open"], target) * (1 - SLIP))); half = True
                if bt.strftime("%H:%M") >= "15:55": parts.append((0.5 if half else 1.0, b["Close"] * (1 - SLIP))); break
                if b["sma9"] == b["sma9"] and b["Close"] < b["sma9"]: exit_next = True
            else:
                parts.append((0.5 if half else 1.0, rows[-1]["Close"] * (1 - SLIP))); bt = rows[-1][tcol]
            return [dict(sym=sym, t_signal=r[tcol], t_in=e[tcol], t_out=bt, entry=entry, stop=stop, rps=rps, parts=parts, how="gap-go")]
    return []

# ---------- 5. account simulation (one squeeze trade at a time) ----------
def simulate(cands):
    eq = START; free_at = None; day = None; streak = 0; day_start = eq; halted = False; done = []
    for c in sorted(cands, key=lambda x: x["t_in"]):
        if c["t_in"].date() != day: day, day_start, streak, halted = c["t_in"].date(), eq, 0, False
        if halted or (free_at is not None and c["t_in"] < free_at): continue
        sh = math.floor(min(eq * RISK / c["rps"], eq * MAXPOS / c["entry"]))
        if sh < 1: continue
        pnl = sum(f * sh * (px - c["entry"]) for f, px in c["parts"])
        eq += pnl; free_at = c["t_out"]
        streak = streak + 1 if pnl < 0 else 0
        if eq <= day_start * 0.97 or streak >= 3: halted = True
        done.append(dict(sym=c["sym"], t_in=str(c["t_in"]), t_out=str(c["t_out"]), shares=sh, entry=round(c["entry"], 4),
                         stop=round(c["stop"], 4), pnl=round(pnl, 2), R=round(pnl / (sh * c["rps"]), 2), exit=c["how"]))
    return done, eq

def stats(tr, eq):
    df = pd.DataFrame(tr)
    if df.empty: return dict(trades=0)
    w, l = df[df.pnl > 0], df[df.pnl <= 0]; s = worst = 0; peak = START; dd = 0; run = START
    for x in df.pnl:
        s = s + 1 if x <= 0 else 0; worst = max(worst, s); run += x; peak = max(peak, run); dd = max(dd, (peak - run) / peak)
    top5 = df.pnl.nlargest(5).sum()
    return dict(trades=len(df), win_rate=round(len(w) / len(df) * 100, 1), avg_win=round(w.pnl.mean(), 2) if len(w) else 0,
                avg_loss=round(l.pnl.mean(), 2) if len(l) else 0, total_pnl=round(eq - START, 2),
                worst_losing_streak=worst, max_drawdown_pct=round(dd * 100, 1), best5_trades_pnl=round(top5, 2))

def main(source="alpaca"):
    say(f"Downloading FINRA short-interest reports for the last {MONTHS} months...")
    reps = reports(MONTHS); say(f"  got {len(reps)} reports, {reps[0][0]} to {reps[-1][0]}")
    parsed = [(d, parse(t)) for d, t in reps]
    pre = sorted({r["sym"] for _, rows in parsed for r in rows if r["dtc"] >= 4 and r["adv"] >= 500000})
    fl = floats(pre)
    windows = []
    for k, (d, rows) in enumerate(parsed):
        pub = pd.Timestamp(d) + pd.offsets.BDay(7)
        nxt = pd.Timestamp(parsed[k + 1][0]) + pd.offsets.BDay(7) if k + 1 < len(parsed) else pd.Timestamp(dt.date.today())
        if pub >= nxt: continue
        q = [r["sym"] for r in rows if r["dtc"] >= 4 and r["adv"] >= 500000 and fl.get(r["sym"])
             and fl[r["sym"]] < 100e6 and r["short"] / fl[r["sym"]] >= 0.20]
        windows.append((pub, nxt, q))
    say(f"  {len(windows)} watchlist periods, {sum(len(w[2]) for w in windows)} stock-periods qualify")
    cands = []
    for pub, nxt, q in windows:
        for s in q:
            try: bars = minute_bars(s, pub.tz_localize(ET), nxt.tz_localize(ET), source)
            except Exception as e: say(f"  no data {s}: {type(e).__name__}"); continue
            if not bars.empty: cands += trades_for(s, bars)
            if source == "alpaca": time.sleep(0.35)  # stay under the free plan's 200 requests a minute
        say(f"  period from {pub.date()}: {len(q)} stocks, {len(cands)} setups so far")
    tr, eq = simulate(cands)
    df = pd.DataFrame(tr)
    first = windows[0][0] if windows else None; mid = None
    res = dict(source=f"FINRA short interest + Yahoo float (today's) + {source} 1-minute bars",
               run_at=pd.Timestamp.now(tz="UTC").isoformat(), months=MONTHS, setups_found=len(cands), full=stats(tr, eq))
    if len(df):
        ti = pd.to_datetime(df.t_in, utc=True); mid = ti.min() + (ti.max() - ti.min()) / 2
        for name, part in (("first_half", df[ti < mid]), ("second_half", df[ti >= mid])):
            res[name] = stats(part.to_dict("records"), START + part.pnl.sum())
        res["split_date"] = str(mid.date())
    df.to_csv(os.path.join(OUT, "trades_squeeze.csv"), index=False)
    json.dump(res, open(os.path.join(OUT, "results_squeeze.json"), "w"), indent=2, default=str)
    say("\n===== SQUEEZE BACKTEST RESULTS (safe to share, no keys) =====")
    say(json.dumps(res, indent=2, default=str))

# ---------- v2 (revised after studying 10 runners): low-float runners ----------
# Watchlist: US-listed, today's float under 15 million shares, price $0.30 to $20. No days-to-cover or
# short-interest requirement (none of the 10 studied had days to cover above about 1, and 8 of 10 had short
# interest under 20%). In-play day: volume at least 10x the stock's normal daily volume (median of the prior
# 20 trading days). Minute bars are only pulled for in-play days. Same 1-minute trigger, exits and account rules
# as v1, plus: by the trigger bar, the day's volume so far must already be at least 10x normal.
def daily_bars(symbols, start, end):
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    from alpaca.data.enums import Adjustment
    c = StockHistoricalDataClient(os.environ["ALPACA_KEY_ID"], os.environ["ALPACA_SECRET_KEY"])
    out = {}
    for i in range(0, len(symbols), 100):
        chunk = symbols[i:i + 100]
        for feed in ("sip", "iex"):
            try:
                df = c.get_stock_bars(StockBarsRequest(symbol_or_symbols=chunk, timeframe=TimeFrame.Day, start=start, end=end,
                                                       feed=feed, adjustment=Adjustment.RAW)).df
                break
            except Exception: df = None
        if df is not None and not df.empty:
            for sym, g in df.reset_index().groupby("symbol"):
                out[sym] = g.set_index("timestamp").tz_convert(ET).rename(columns=str.title)
        time.sleep(0.35); say(f"  daily bars {min(i + 100, len(symbols))}/{len(symbols)}")
    return out

def main_v2():
    global PRICE, SLIP
    PRICE, SLIP = (0.30, 20), 0.005  # 0.5% slippage each way: spreads on low-float stocks are wide
    say(f"v2 low-float runners. Downloading FINRA reports for the last {MONTHS} months...")
    reps = reports(MONTHS); parsed = [(d, {r["sym"]: r for r in parse(t)}) for d, t in reps]
    say(f"  got {len(reps)} reports, {reps[0][0]} to {reps[-1][0]}")
    import re
    stock_mkts = {"NNM", "NYSE", "SC", "AMEX", "TXSE", "NCM", "NGM", "NSC"}  # ARCA and BZX listings are mostly ETFs
    syms = sorted(s for s in set().union(*[{k for k, v in p.items() if v["mkt"] in stock_mkts} for _, p in parsed])
                  if re.fullmatch(r"[A-Z]{1,4}|[A-Z]{5}", s) and not (len(s) == 5 and s[-1] in "WURZ"))  # common stocks only, no warrants/units/rights
    fl = floats(syms)
    small = [s for s in syms if fl.get(s) and fl[s] < 15e6]
    say(f"  {len(small)} listed stocks with float under 15 million")
    start = (pd.Timestamp(reps[0][0]) + pd.offsets.BDay(7)).tz_localize(ET); end = pd.Timestamp.now(tz=ET) - pd.Timedelta(minutes=20)
    db = daily_bars(small, start, end)
    pubs = [(pd.Timestamp(d) + pd.offsets.BDay(7), p) for d, p in parsed]
    days = []
    for s, d in db.items():
        d = d.copy(); d["normal"] = d.Volume.shift(1).rolling(20, min_periods=10).median()  # normal = median of prior 20 days
        for t, r in d.iterrows():
            rep = [p for pub, p in pubs if pub.date() <= t.date()]
            si = rep[-1][s]["short"] / fl[s] if rep and s in rep[-1] else float("nan")
            adv = r.normal
            prevc = d.Close.shift(1).get(t)
            gap = (r.Open / prevc - 1) if prevc and prevc == prevc else 0
            inplay = adv == adv and adv > 0 and r.Volume >= 10 * adv
            if inplay and r.High >= 0.30 and r.Low <= 20:
                days.append((s, t.date(), adv, si, gap >= 0.30 and 0.5 <= r.Open <= 20))
    say(f"  {len(days)} in-play days to check minute by minute")
    cands = []; gap_cands = []
    for k, (s, day, adv, si, is_gap) in enumerate(days):
        try: bars = minute_bars(s, pd.Timestamp(day).tz_localize(ET), (pd.Timestamp(day) + pd.Timedelta(days=1)).tz_localize(ET), "alpaca", raw=True)
        except Exception as e: continue
        if bars.empty: continue
        if is_gap: gap_cands += gap_go_trades(s, bars)
        rth = bars.between_time("09:30", "15:59")
        cum = rth.Volume.cumsum()
        for c in trades_for(s, bars):
            if cum.loc[:c["t_signal"]].iloc[-1] >= 10 * adv:
                c["short_pct_float"] = round(si * 100, 1); cands.append(c)
        time.sleep(0.35)
        if k % 50 == 49: say(f"  {k + 1}/{len(days)} days checked, {len(cands)} setups")
    say(f"  {sum(1 for x in days if x[4])} gap-up days (30%+)")
    finish(gap_cands, "v3 gap and go: Yahoo float (today's) + Alpaca daily and 1-minute bars (raw prices)", "gap_go")
    finish(cands, "v2 low-float runners (revised): Yahoo float (today's) + Alpaca daily and 1-minute bars; FINRA short interest reported only", "squeeze_v2")

def finish(cands, source, tag):
    tr, eq = simulate(cands); df = pd.DataFrame(tr)
    res = dict(source=source, run_at=pd.Timestamp.now(tz="UTC").isoformat(), months=MONTHS, setups_found=len(cands), full=stats(tr, eq))
    if len(df):
        ti = pd.to_datetime(df.t_in, utc=True); mid = ti.min() + (ti.max() - ti.min()) / 2
        for name, part in (("first_half", df[ti < mid]), ("second_half", df[ti >= mid])):
            res[name] = stats(part.to_dict("records"), START + part.pnl.sum())
        res["split_date"] = str(mid.date())
        res["by_month"] = df.assign(m=df.t_in.str[:7]).groupby("m").pnl.agg(["count", "sum"]).round(2).to_dict()
    df.to_csv(os.path.join(OUT, f"trades_{tag}.csv"), index=False)
    json.dump(res, open(os.path.join(OUT, f"results_{tag}.json"), "w"), indent=2, default=str)
    say(f"\n===== {tag.upper()} BACKTEST RESULTS (safe to share, no keys) =====")
    say(json.dumps(res, indent=2, default=str))

if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "v2"
    main_v2() if arg == "v2" else main(arg)
