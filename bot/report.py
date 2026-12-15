"""Read-only paper results report: account, filled orders, open positions and journal counts since a date.
Places no orders and changes nothing. Output is kept short (Azure run-command shows about 4 KB).
On the server: sudo bash -c 'set -a; . /etc/tradebot.env; set +a; .venv/bin/python bot/report.py 2026-11-30'"""
import os, sys, csv, json, collections
import pandas as pd
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import GetOrdersRequest
from alpaca.trading.enums import QueryOrderStatus

since = pd.Timestamp(sys.argv[1] if len(sys.argv) > 1 else "2026-11-30", tz="America/Chicago")
c = TradingClient(os.environ["ALPACA_KEY_ID"], os.environ["ALPACA_SECRET_KEY"], paper=True)
a = c.get_account()
print(f"ACCOUNT equity {float(a.equity):.2f} cash {float(a.cash):.2f} prev_close_equity {float(a.last_equity):.2f}")

def tag(cid):
    cid = cid or ""
    return "S3" if "-rs-" in cid else ("S1" if cid else "manual")

orders, after = [], since.to_pydatetime()
while True:
    batch = c.get_orders(GetOrdersRequest(status=QueryOrderStatus.CLOSED, after=after, limit=500, direction="asc", nested=False))
    orders += batch
    if len(batch) < 500: break
    after = batch[-1].submitted_at
print("FILLS date side sym qty price strat")
for o in orders:
    if not o.filled_at or not float(o.filled_qty or 0): continue
    t = pd.Timestamp(o.filled_at).tz_convert("America/Chicago").strftime("%m-%d %H:%M")
    print(f"{t} {o.side.value} {o.symbol} {float(o.filled_qty):g} {float(o.filled_avg_price):.2f} {tag(o.client_order_id)}")

print("OPEN sym qty avg now unreal")
for p in c.get_all_positions():
    print(f"{p.symbol} {float(p.qty):g} {float(p.avg_entry_price):.2f} {float(p.current_price):.2f} {float(p.unrealized_pl):.2f}")

data = os.environ.get("DATA_DIR", "/var/lib/tradebot")
try:
    rows = [r for r in csv.DictReader(open(os.path.join(data, "journal.csv")))
            if pd.Timestamp(r["logged_at_central"], tz="America/Chicago") >= since]
except FileNotFoundError:
    rows = []
ev = collections.Counter(r["event"] for r in rows)
print("JOURNAL events:", dict(ev))
for r in rows:
    if r["event"] == "rs_scan":
        d = json.loads(r["details"])
        print(f"SCAN {d.get('day')} signals {d.get('signals')} free {d.get('free_slots')} buys {[x['symbol'] for x in d.get('buys', [])]} sells {d.get('sells')} all {d.get('all_signals', [])[:15]}")
    elif r["event"] in ("shield_blocked", "price_error", "rs_scan_skipped"):
        d = r["details"]
        print(f"{r['event'].upper()} {r['logged_at_central'][5:16]} {r['symbol']} {d[:120]}")
try:
    print("TRACKED", json.dumps({s: dict(st=p.get("strategy"), e=round(p["entry"], 2), stop=p.get("stop"))
                                 for s, p in json.load(open(os.path.join(data, "positions.json"))).items()}))
except Exception as e:
    print("TRACKED none", e)
