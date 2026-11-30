"""Daily relative-strength breakout (Joseph's rules, Nov 29, 2026). Paper only.
After the close: scan every US-listed stock on daily bars and plan tomorrow's buys and sells.
Next morning (Pilot, through Shield): sell positions that closed below their 20-day EMA, then buy the planned stocks.
Rules (rules.yaml setup_daily_rs_breakout): price $5-$50, 50-day average volume > 1M, top 20% by 90-day return,
close at a new 50-day closing high, relative strength vs SPY higher than 10 days ago, volume > 150% of average.
Stop 2 x ATR(14) below the entry. Exit: next open after a close below the 20-day EMA. 0.5% risk per trade.
If more stocks qualify than there are free slots, the bot picks at random (the Lab showed picking the strongest
90-day gainer did worse than random)."""
import os, re, json, random
import pandas as pd, numpy as np

ET = "America/New_York"
PLAN = os.path.join(os.environ.get("DATA_DIR", os.path.join(os.path.dirname(__file__), "..", "logs")), "rs_plan.json")
STOCK_EXCHANGES = {"NYSE", "NASDAQ", "AMEX"}

def universe():
    """Active, tradable US common stocks on NYSE, Nasdaq and NYSE American (no warrants, units or rights)."""
    from alpaca.trading.client import TradingClient
    from alpaca.trading.requests import GetAssetsRequest
    from alpaca.trading.enums import AssetStatus, AssetClass
    c = TradingClient(os.environ["ALPACA_KEY_ID"], os.environ["ALPACA_SECRET_KEY"], paper=True)
    out = []
    for a in c.get_all_assets(GetAssetsRequest(status=AssetStatus.ACTIVE, asset_class=AssetClass.US_EQUITY)):
        s = a.symbol; ex = getattr(a.exchange, "value", str(a.exchange))
        if a.tradable and ex in STOCK_EXCHANGES and re.fullmatch(r"[A-Z]{1,5}", s) and not (len(s) == 5 and s[-1] in "WURZ"):
            out.append(s)
    return sorted(out)

def daily_bars(symbols, days=200):
    """Daily bars, all exchanges (SIP), split and dividend adjusted. The free plan allows SIP data older than
    15 minutes, so this runs after the close. Returns ({symbol: DataFrame}, source, pulled)."""
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    from alpaca.data.enums import Adjustment
    c = StockHistoricalDataClient(os.environ["ALPACA_KEY_ID"], os.environ["ALPACA_SECRET_KEY"])
    pulled = pd.Timestamp.now(tz="UTC"); out = {}
    for i in range(0, len(symbols), 200):
        df = c.get_stock_bars(StockBarsRequest(symbol_or_symbols=symbols[i:i + 200], timeframe=TimeFrame.Day, feed="sip",
                              start=pulled - pd.Timedelta(days=days), end=pulled - pd.Timedelta(minutes=16), adjustment=Adjustment.ALL)).df
        if df.empty: continue
        df = df.reset_index()
        for s, g in df.groupby("symbol"):
            g = g.set_index(pd.to_datetime(g.timestamp).dt.tz_convert(ET).dt.normalize().dt.tz_localize(None))
            out[s] = g.rename(columns=str.title)[["Open", "High", "Low", "Close", "Volume"]]
    return out, "Alpaca daily bars (all exchanges, adjusted)", pulled

def compute(frames, spy_close, r, day=None):
    """Same math as lab/backtest_rs_daily.py, for one day (default: the latest day in the data).
    Returns (signals list, metrics DataFrame). Only stocks with a bar on that day count."""
    W = lambda f: pd.DataFrame({s: d[f] for s, d in frames.items()}).sort_index()
    C, H, L, V = W("Close"), W("High"), W("Low"), W("Volume")
    if day is not None: C, H, L, V = (x.loc[:day] for x in (C, H, L, V))
    day = C.index[-1]; spyc = spy_close.reindex(C.index).ffill()
    lo, hi = r["price_between_dollars"]; n_hi = r["new_closing_high_of_last_days"]; k = r["volume_above_times_average"]
    adv = V.shift(1).rolling(r["average_volume_days"], min_periods=40).mean()
    ret = C / C.shift(r["strength_lookback_days"]) - 1
    elig = (C >= lo) & (C <= hi) & (adv > r["min_average_daily_volume"]) & ret.notna()
    rank = ret.where(elig).rank(axis=1, pct=True)
    rs = C.div(spyc, axis=0)
    hi50 = C.shift(1).rolling(n_hi, min_periods=n_hi).max()
    tr = pd.concat([H - L, (H - C.shift(1)).abs(), (L - C.shift(1)).abs()]).groupby(level=0).max()
    atr = tr.rolling(14).mean(); ema = C.ewm(span=r["exit_below_ema_days"], adjust=False).mean()
    m = pd.DataFrame(dict(close=C.iloc[-1], adv=adv.iloc[-1], ret90=ret.iloc[-1], rank=rank.iloc[-1], hi50=hi50.iloc[-1],
                          rs_now=rs.iloc[-1], rs_before=rs.iloc[-1 - r["rs_rising_over_days"]], vol=V.iloc[-1],
                          atr=atr.iloc[-1], ema=ema.iloc[-1], has_bar=C.iloc[-1].notna()))
    top = 1 - r["top_percent_by_strength"] / 100
    m["signal"] = (m.has_bar & elig.iloc[-1] & (m["rank"] >= top) & (m.close > m.hi50) & (m.rs_now > m.rs_before)
                   & (m.vol > k * m.adv) & (m.atr > 0))
    sigs = [dict(symbol=s, close=round(float(x.close), 2), atr=round(float(x.atr), 4), day=str(day.date()),
                 reason=f"New {n_hi}-day closing high ${x.close:.2f} (prior high ${x.hi50:.2f}), up {x.ret90 * 100:.0f}% in "
                        f"{r['strength_lookback_days']} days (top {100 - x['rank'] * 100:.0f}%), volume {x.vol / x.adv:.1f}x average")
            for s, x in m[m.signal].iterrows()]
    return sigs, m

def below_ema(m, symbols):
    """Held symbols whose latest close is below their 20-day EMA (sell at the next open)."""
    return [s for s in symbols if s in m.index and m.loc[s, "has_bar"] and m.loc[s, "close"] < m.loc[s, "ema"]]

def pick(signals, free, rng=random):
    """Random pick when more stocks qualify than there are free slots."""
    s = list(signals); rng.shuffle(s); return s[:max(free, 0)]

def save_plan(p): os.makedirs(os.path.dirname(PLAN), exist_ok=True); json.dump(p, open(PLAN, "w"), indent=1)
def load_plan():
    try: return json.load(open(PLAN))
    except Exception: return None

if __name__ == "__main__":
    # Dry run: scan only, no orders and no plan saved. On the server:
    #   sudo bash -c 'set -a; . /etc/tradebot.env; set +a; ~tradebot/tradebot/.venv/bin/python ~tradebot/tradebot/bot/rs_daily.py'
    import yaml, time
    t0 = time.time(); R = yaml.safe_load(open(os.path.join(os.path.dirname(__file__), "..", "rules.yaml")))
    syms = universe(); print(f"{len(syms):,} stocks in the universe")
    frames, src, pulled = daily_bars(sorted(set(syms) | {"SPY"})); spy = frames.pop("SPY")
    sigs, m = compute(frames, spy.Close, R["setup_daily_rs_breakout"])
    print(f"Latest day {spy.index[-1].date()}, {int(m.has_bar.sum()):,} stocks with a bar, {len(sigs)} qualified ({src}, {time.time() - t0:.0f}s)")
    for x in sigs[:10]: print(" ", x["symbol"], x["reason"])
    print("Dry run only: nothing was bought or saved.")
