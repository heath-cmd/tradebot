"""Lab: Joseph's daily relative-strength breakout (Nov 29, 2026 rules).
Universe each day: close $5-$50, 50-day average volume > 1M shares, top 20% by 90-day return among those stocks.
Entry: close at a new 50-day closing high, RS line (stock / SPY) higher than 10 days ago, volume > 150% of its
50-day average. Buy next day's open. Stop: entry - 2 x ATR(14). Exit: next open after a close below the 20-day EMA.
Risk 0.5% of the account, max 50% of the account in one stock, one trade slot (its own slot, side by side with
the hourly breakout). If several signals fire the same day, take the one with the strongest 90-day return.
Costs: 0.05% slippage each way, $0 commission. Data: Yahoo daily bars, split and dividend adjusted.
Caveat: Yahoo has no data for stocks that were delisted, so failed companies are missing (survivorship bias)."""
import sys, json, math, pickle
import pandas as pd, numpy as np

START, RISK, MAXPOS, SLIP = 1000.0, 0.005, 0.5, 0.0005
src = sys.argv[1] if len(sys.argv) > 1 else "daily.pkl"
out_dir = sys.argv[2] if len(sys.argv) > 2 else "/mnt/project-files/tradebot/lab"
data = pickle.load(open(src, "rb")); spy = data.pop("SPY")
W = lambda f: pd.DataFrame({s: d[f] for s, d in data.items()}).sort_index()
O, H, L, C, V = W("Open"), W("High"), W("Low"), W("Close"), W("Volume")
idx = C.index; spyc = spy.Close.reindex(idx).ffill()
adv = V.shift(1).rolling(50, min_periods=40).mean()
ret90 = C / C.shift(90) - 1
elig = (C >= 5) & (C <= 50) & (adv > 1e6) & ret90.notna()
rank = ret90.where(elig).rank(axis=1, pct=True)
rs = C.div(spyc, axis=0)
hi50 = C.shift(1).rolling(50, min_periods=50).max()
tr = pd.concat([H - L, (H - C.shift(1)).abs(), (L - C.shift(1)).abs()]).groupby(level=0).max()
atr = tr.rolling(14).mean()
ema20 = C.ewm(span=20, adjust=False).mean()
sig = elig & (rank >= 0.8) & (C > hi50) & (rs > rs.shift(10)) & (V > 1.5 * adv)
first = idx[0] + pd.Timedelta(days=200)

def trade_from(s, i):
    """Signal on day i -> enter day i+1 open. Returns trade dict in R terms and prices, or None."""
    if i + 1 >= len(idx): return None
    e = O[s].iloc[i + 1]
    if not e == e: return None
    entry = e * (1 + SLIP); stop = entry - 2 * atr[s].iloc[i]; rps = entry - stop
    if not rps > 0: return None
    for j in range(i + 1, len(idx)):
        lo, op, cl = L[s].iloc[j], O[s].iloc[j], C[s].iloc[j]
        if not cl == cl: continue
        if j > i + 1 and lo <= stop: px = min(op, stop); how = "stop"; break
        if j == i + 1 and lo <= stop: px = stop; how = "stop"; break
        if cl < ema20[s].iloc[j]:
            if j + 1 < len(idx) and O[s].iloc[j + 1] == O[s].iloc[j + 1]: px = O[s].iloc[j + 1]; j += 1
            else: px = cl
            how = "below 20 EMA"; break
    else:
        px = C[s].iloc[-1]; j = len(idx) - 1; how = "still open"
    px *= (1 - SLIP)
    return dict(sym=s, t_sig=idx[i], t_in=idx[i + 1], t_out=idx[j], entry=entry, stop=stop, rps=rps, exit=px, how=how,
                R=(px - entry) / rps, strength=float(ret90[s].iloc[i]))

# every signal on its own (no account), to judge the rule itself
rows = np.argwhere(sig.loc[first:].values)
off = idx.get_loc(sig.loc[first:].index[0])
allsig = [t for t in (trade_from(sig.columns[c], r + off) for r, c in rows) if t]
A = pd.DataFrame(allsig)

def account(start=None, end=None):
    eq = START; free = None; done = []; peak = START; dd = 0
    by_day = A.sort_values(["t_in", "strength"], ascending=[True, False])
    if start is not None: by_day = by_day[by_day.t_in >= start]
    if end is not None: by_day = by_day[by_day.t_in < end]
    for t in by_day.itertuples():
        if free is not None and t.t_in <= free: continue
        sh = math.floor(min(eq * RISK / t.rps, eq * MAXPOS / t.entry))
        if sh < 1: continue
        pnl = sh * (t.exit - t.entry); eq += pnl; free = t.t_out
        peak = max(peak, eq); dd = max(dd, (peak - eq) / peak)
        done.append(dict(sym=t.sym, t_in=str(t.t_in.date()), t_out=str(t.t_out.date()), shares=sh, entry=round(t.entry, 2),
                         stop=round(t.stop, 2), exit_price=round(t.exit, 2), pnl=round(pnl, 2), R=round(t.R, 2), exit=t.how))
    df = pd.DataFrame(done)
    if df.empty: return dict(trades=0), df
    w = df[df.pnl > 0]; l = df[df.pnl <= 0]; s = worst = 0
    for x in df.pnl: s = s + 1 if x <= 0 else 0; worst = max(worst, s)
    return dict(trades=len(df), win_rate=round(len(w) / len(df) * 100, 1), avg_win=round(w.pnl.mean(), 2) if len(w) else 0,
                avg_loss=round(l.pnl.mean(), 2) if len(l) else 0, avg_R=round(df.R.mean(), 2), total_pnl=round(eq - START, 2),
                worst_losing_streak=worst, max_drawdown_pct=round(dd * 100, 1), best5_pnl=round(df.pnl.nlargest(5).sum(), 2),
                avg_days_held=round((pd.to_datetime(df.t_out) - pd.to_datetime(df.t_in)).dt.days.mean(), 1)), df

full, df = account()
res = dict(source="Yahoo Finance daily bars (adjusted) for %d listed US stocks + SPY" % len(data), first_day=str(idx[0].date()),
           last_day=str(idx[-1].date()), tested_from=str(first.date()), full=full,
           all_signals=dict(count=len(A), win_rate=round((A.R > 0).mean() * 100, 1), avg_R=round(A.R.mean(), 3),
                            median_R=round(A.R.median(), 2), avg_days=round((A.t_out - A.t_in).dt.days.mean(), 1)),
           per_day_signals=round(len(A) / sig.loc[first:].shape[0], 2))
wins = []; t0 = pd.Timestamp(first.year, 1 if first.month <= 6 else 7, 1)
while t0 < idx[-1]:
    t1 = t0 + pd.DateOffset(months=6); st, _ = account(max(t0, first), t1)
    a = A[(A.t_in >= t0) & (A.t_in < t1)]
    wins.append(dict(window=f"{t0:%Y-%m} to {(t1 - pd.Timedelta(days=1)):%Y-%m}", account_pnl=st.get("total_pnl"), trades=st.get("trades"),
                     win_rate=st.get("win_rate"), all_signals=len(a), all_signals_avg_R=round(a.R.mean(), 2) if len(a) else None))
    t0 = t1
res["six_month_windows"] = wins
df.to_csv(f"{out_dir}/trades_rs_daily.csv", index=False); A.to_csv(f"{out_dir}/signals_rs_daily.csv", index=False)
json.dump(res, open(f"{out_dir}/results_rs_daily.json", "w"), indent=2, default=str)
print(json.dumps(res, indent=2, default=str))
