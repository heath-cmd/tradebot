"""Read-only diagnostics: open orders (are the stops there?) and the distinct errors in the journal.
Places no orders and changes nothing. Output is kept short for Azure run-command.
On the server: sudo bash -c 'set -a; . /etc/tradebot.env; set +a; .venv/bin/python bot/diag.py'"""
import os, csv, json, collections
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import GetOrdersRequest
from alpaca.trading.enums import QueryOrderStatus

c = TradingClient(os.environ["ALPACA_KEY_ID"], os.environ["ALPACA_SECRET_KEY"], paper=True)
print("OPEN ORDERS sym side type qty stop status cid")
for o in c.get_orders(GetOrdersRequest(status=QueryOrderStatus.OPEN, nested=False, limit=200)):
    print(o.symbol, o.side.value, o.order_type.value, o.qty, o.stop_price, o.status.value, (o.client_order_id or "")[:28])
print("POSITIONS", {p.symbol: (p.qty, p.qty_available) for p in c.get_all_positions()})

data = os.environ.get("DATA_DIR", "/var/lib/tradebot")
errs, first = collections.Counter(), {}
for r in csv.DictReader(open(os.path.join(data, "journal.csv"))):
    if r["event"] in ("error", "pilot_error"):
        d = r["details"]
        try: d = json.loads(d)
        except Exception: pass
        lines = [l.strip() for l in str(d).replace("\\n", "\n").splitlines() if l.strip()]
        where = [l for l in lines if l.startswith("File ")][-2:]
        key = (r["event"], " | ".join(where)[-260:], lines[-1][:200] if lines else "")
        errs[key] += 1; first.setdefault(key, r["logged_at_central"])
for (ev, where, msg), n in errs.most_common(8):
    print(f"\n{ev.upper()} x{n} first {first[(ev, where, msg)]}\n  {where}\n  {msg}")
for r in csv.DictReader(open(os.path.join(data, "journal.csv"))):
    if r["event"] in ("pilot_stop_restored", "shield_stop_all"):
        print(r["event"], r["logged_at_central"][5:16], r["symbol"], r["details"][:100])
