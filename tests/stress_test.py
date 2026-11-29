"""Stress tests for Shield and Pilot on a fake paper broker. No real or paper orders are sent."""
import os, sys, tempfile, yaml
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(here, "..", "bot"))
os.environ["SHIELD_STATE"] = os.path.join(tempfile.mkdtemp(), "state.json")
import pandas as pd
import shield, pilot
from broker import FakeBroker

rules = yaml.safe_load(open(os.path.join(here, "..", "rules.yaml")))
rules["account"]["starting_balance_dollars"] = 1000  # tests use the $1,000 real-money plan
NOW = pd.Timestamp("2026-12-01 16:00", tz="UTC")   # 10:00 AM Central, a Tuesday
def order(sym="SOFI", entry=10.0, stop=9.5, qty=None, now=NOW):
    eq = 1000.0; qty = shield.size(entry, stop, eq, rules) if qty is None else qty
    return dict(symbol=sym, entry=entry, stop=stop, qty=qty, price_time=str(now - pd.Timedelta(seconds=30)),
                client_id=f"{sym}-2026-12-01T09:30")
def fresh(): return dict(day="2026-12-01", day_start_equity=1000.0, losses_in_row=0, halted=False, halt_reason="")
results = []
def test(name, passed, what):
    results.append((name, passed, what)); print(("PASS " if passed else "FAIL ") + name + ": " + what)

# 1 duplicate order
b = FakeBroker(); o = order()
ok, _ = shield.check(o, b, rules, fresh(), NOW); r1 = pilot.place(o, ok, b)
ok2, why2 = shield.check(o, b, rules, fresh(), NOW); r2 = pilot.place(o, True, b)
buys = [x for x in b.orders.values() if x["side"] == "buy"]
test("Duplicate order", r1["status"] == "sent" and not ok2 and r2["status"] == "refused" and len(buys) == 1,
     f"first order sent; second blocked by Shield ({why2[0]}) and refused by Pilot; broker holds {len(buys)} buy order")

# 2 missed stop
stop = [x for x in b.open_orders() if x["type"] == "stop"][0]; b.cancel(stop["id"])
miss = shield.missing_stops(b)
pilot.restore_stop("SOFI", miss[0][1], 9.5, b) if miss else None
test("Missed stop", len(miss) == 1 and shield.missing_stops(b) == [],
     f"stop removed by hand; Shield found {len(miss)} unprotected position and Pilot put the stop back")

# 3 wrong position size
b = FakeBroker(); o = order(qty=100)  # 100 shares x $0.50 risk = $50 = 5%
ok, why = shield.check(o, b, rules, fresh(), NOW)
test("Wrong position size", not ok and any("limit" in w for w in why), f"5% risk order blocked: {why}")
test("Correct position size", shield.size(10.0, 9.5, 1000, rules) == 20, "1% of $1,000 / $0.50 risk = 20 shares ($200 position)")

# 4 stale price feed
o = order(); o["price_time"] = str(NOW - pd.Timedelta(hours=3))
ok, why = shield.check(o, b, rules, fresh(), NOW)
test("Stale price feed", not ok and any("old" in w for w in why), f"3-hour-old price blocked: {why}")

# 5 API timeout
b = FakeBroker(); b.timeout_next = True; o = order()
r = pilot.place(o, True, b); r_again = pilot.place(o, True, b)
buys = [x for x in b.orders.values() if x["side"] == "buy"]
test("API timeout", r["status"] == "check_after_error" and r["broker_has_order"] and r_again["status"] == "refused" and len(buys) == 1,
     "broker timed out; Pilot checked instead of resending, found the order, and a retry was refused (1 order total)")

# 6 timezone
cases = {"7:00 AM Central": "2026-12-01 13:00", "10:00 AM Central": "2026-12-01 16:00",
         "2:45 PM Central (last 30 min)": "2026-12-01 20:45", "3:30 PM Central": "2026-12-01 21:30",
         "10:00 AM Central in July (daylight time)": "2026-07-14 15:00"}
out = {}
for k, t in cases.items():
    t = pd.Timestamp(t, tz="UTC"); ok, why = shield.check(order(now=t), FakeBroker(), rules, fresh(), t); out[k] = ok
test("Timezone", out == {"7:00 AM Central": False, "10:00 AM Central": True, "2:45 PM Central (last 30 min)": False,
                          "3:30 PM Central": False, "10:00 AM Central in July (daylight time)": True},
     "entries allowed only 8:30 AM to 2:30 PM Central, winter and summer: " + str(out))

# 7 partial fill
b = FakeBroker(); b.partial_next = 3; o = order(qty=6)
pilot.place(o, True, b); filled = pilot.fix_partial_fill(o, b)
stops = [x for x in b.open_orders() if x["type"] == "stop"]
test("Partial fill", filled == 3 and len(stops) == 1 and stops[0]["qty"] == 3, "3 of 6 shares filled; stop now covers exactly 3")

# 8 daily limits
st = shield.daily_limits(fresh(), 969.0, rules)
ok, why = shield.check(order(), FakeBroker(equity=969), rules, st, NOW)
test("Daily loss limit", st["halted"] and not ok, f"down 3.1% today: stopped ({st['halt_reason']})")
st = fresh(); st["losses_in_row"] = 3; st = shield.daily_limits(st, 990.0, rules)
test("3 losses in a row", st["halted"], f"stopped ({st['halt_reason']})")

# 9 crash and restart keeps the stop
shield.save_state(st); st2 = shield.load_state()
test("Crash restart", st2["halted"], "after a restart, Shield reloads its saved state and stays stopped")

# 10 market closed
ok, why = shield.check(order(), FakeBroker(is_open=False), rules, fresh(), NOW)
test("Market closed", not ok and "market is closed" in why, "blocked when the broker says the market is closed")

# 11 paper account balance far above the plan (Alpaca paper starts at $100,000)
ok, why = shield.check(order(), FakeBroker(equity=100000), rules, fresh(), NOW)
test("Balance mismatch", not ok and any("planned-balance" in w for w in why), "blocked when the broker shows $100,000 instead of the planned $1,000")

# 12 planned balance: a $100,000 paper account is treated as $1,000
from broker import PlannedBalance
pb = PlannedBalance(FakeBroker(equity=100000), 1000, os.path.join(tempfile.mkdtemp(), "base.json"))
ok, why = shield.check(order(), pb, rules, fresh(), NOW); sz = shield.size(10.0, 9.5, pb.equity(), rules)
pb.b.eq = 99990  # a $10 loss at the broker
test("Planned balance", ok and sz == 20 and abs(pb.equity() - 990) < 0.01,
     f"$100,000 paper account sized as $1,000 (20 shares, $10 risk); a $10 loss shows as ${pb.equity():,.2f}")

print(f"\n{sum(p for _, p, _ in results)} of {len(results)} passed")
sys.exit(0 if all(p for _, p, _ in results) else 1)
