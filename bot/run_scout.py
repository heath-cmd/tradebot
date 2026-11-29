"""Runs Scout once: pull bars, scan, journal every alert and stale-data notice, message the owner."""
import os, sys, yaml
sys.path.insert(0, os.path.dirname(__file__))
import pandas as pd
from data import hourly_bars
from scout import scan
import journal, telegram

def main(now=None, source=None):
    rules = yaml.safe_load(open(os.path.join(os.path.dirname(__file__), "..", "rules.yaml")))
    bars, src, pulled = hourly_bars(rules["watchlist"], source=source)
    alerts, stale = scan(bars, rules, now=now)
    for a in alerts:
        journal.log("scout_alert", a["symbol"], a["setup"], a, src, a["bar_time"])
        telegram.send(f"Scout: {a['symbol']} heavy-volume breakout. {a['reason']}. "
                      f"Stop ${a['stop']}. Data: {src}, bar {a['bar_time']}.")
    if stale:
        journal.log("scout_stale_data", details=dict(count=len(stale), examples=stale[:5]), price_source=src)
    journal.log("scout_run", details=dict(stocks_scanned=len(bars), alerts=len(alerts), stale=len(stale)),
                price_source=src, price_time=str(pulled))
    return alerts, stale, src

if __name__ == "__main__":
    a, s, src = main()
    print(f"{len(a)} alerts, {len(s)} stale, source {src}")
