"""Scout: finds heavy-volume breakouts on the latest completed hourly bar. Never trades."""
import pandas as pd

def scan(bars, rules, now=None, market_up=True):
    r = rules["setup_heavy_volume_breakout"]
    if not r.get("enabled"): return [], []
    if r.get("only_when_spy_above_its_daily_average_days") and not market_up: return [], []  # market filter: no new breakouts
    same_hr = r.get("compare_volume_with_same_hour_on_last_days")
    lo, hi = r["price_between_dollars"]; n = r["close_above_highest_high_of_last_bars"]
    k = r["volume_at_least_times_average"]; m = r["average_volume_over_last_bars"]
    max_age = pd.Timedelta(minutes=rules["data"]["max_data_age_minutes_for_alerts"])
    now = now or pd.Timestamp.now(tz="UTC")
    alerts, stale = [], []
    for s, d in bars.items():
        if len(d) < max(n, m) + 1: stale.append((s, "not enough data")); continue
        last = d.iloc[-1]; t = d.index[-1]
        bar_end = t + pd.Timedelta(hours=1)
        if now - bar_end > max_age: stale.append((s, f"newest bar {t} is too old")); continue
        prior = d.iloc[-1 - n:-1]
        if same_hr:  # average volume of the same hour of day on earlier days
            hod = d.index.strftime("%H:%M"); earlier = d.Volume.iloc[:-1][hod[:-1] == hod[-1]].iloc[-same_hr:]
            if len(earlier) < 5: stale.append((s, "not enough earlier days for same-hour volume")); continue
            vol_avg = earlier.mean()
        else:
            vol_avg = d.Volume.iloc[-1 - m:-1].mean()
        if lo <= last.Close <= hi and last.Close > prior.High.max() and last.Volume >= k * vol_avg:
            stop = round(last.Low - 0.01, 2)
            alerts.append(dict(symbol=s, setup="heavy-volume breakout", bar_time=str(t),
                               close=round(float(last.Close), 2), entry_hint=round(float(last.Close), 2), stop=stop,
                               volume_multiple=round(float(last.Volume / vol_avg), 1),
                               prior_high=round(float(prior.High.max()), 2),
                               reason=f"Closed ${last.Close:.2f} above the {n}-bar high ${prior.High.max():.2f} "
                                      f"on {last.Volume / vol_avg:.1f}x normal volume"
                                      + (" for this hour" if same_hr else "")))
    return alerts, stale
