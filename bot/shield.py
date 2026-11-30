"""Shield: approves or blocks every order against the rules file. Fixed rules, no AI judgment.
It never places orders and can't be told to loosen a limit: limits come only from rules.yaml,
and max loss per trade is capped at 2% no matter what the file says."""
import json, os, math
import pandas as pd

STATE = os.environ.get("SHIELD_STATE", os.path.join(os.environ.get("DATA_DIR", os.path.join(os.path.dirname(__file__), "..", "logs")), "shield_state.json"))

def load_state():
    try: return json.load(open(STATE))
    except Exception: return dict(day="", day_start_equity=None, losses_in_row=0, halted=False, halt_reason="")

def save_state(s):
    os.makedirs(os.path.dirname(STATE), exist_ok=True); json.dump(s, open(STATE, "w"))

def new_day_check(state, equity, now_ct):
    d = now_ct.strftime("%Y-%m-%d")
    if state["day"] != d:
        state.update(day=d, day_start_equity=equity, losses_in_row=0, halted=False, halt_reason="")
    return state

def daily_limits(state, equity, rules):
    ds = rules["daily_stops"]
    if state["day_start_equity"] and equity <= state["day_start_equity"] * (1 - ds["stop_for_the_day_if_down_percent"] / 100):
        state.update(halted=True, halt_reason=f"account down {ds['stop_for_the_day_if_down_percent']}% today")
    if state["losses_in_row"] >= ds["stop_for_the_day_after_losses_in_a_row"]:
        state.update(halted=True, halt_reason=f"{state['losses_in_row']} losing trades in a row")
    return state

def size(entry, stop, equity, rules, risk_pct=None):
    a = rules["account"]; risk_pct = min(risk_pct or a["max_loss_per_trade_percent"], a["max_loss_per_trade_percent"], 2)
    rps = entry - stop
    if rps <= 0: return 0
    return math.floor(min(equity * risk_pct / 100 / rps, equity * a["max_percent_of_account_in_one_position"] / 100 / entry))

def check(order, broker, rules, state, now):
    """order: symbol, qty, entry, stop, price_time (UTC timestamp). Returns (approved, reasons)."""
    a = rules["account"]; reasons = []
    equity = broker.equity()
    now_ct = now.tz_convert(rules["time_zone"])
    if state.get("halted"): reasons.append(f"bot is stopped for the day: {state['halt_reason']}")
    planned = a["starting_balance_dollars"]
    if equity > planned * 2:
        reasons.append(f"broker account shows ${equity:,.0f} but the rules plan for ${planned:,.0f}; "
                       f"check the planned-balance setting before trading")
    if not order.get("stop"): reasons.append("order has no stop")
    else:
        risk = order["qty"] * (order["entry"] - order["stop"])
        max_risk = equity * min(a["max_loss_per_trade_percent"], 2) / 100
        if order["entry"] <= order["stop"]: reasons.append("stop is not below entry")
        elif risk > max_risk + 0.01: reasons.append(f"loss if stopped ${risk:.2f} is above the ${max_risk:.2f} limit")
    if order["qty"] < 1: reasons.append("position too small for 1 whole share within the risk limit")
    if order["qty"] * order["entry"] > equity * a["max_percent_of_account_in_one_position"] / 100 + 0.01:
        reasons.append(f"position ${order['qty'] * order['entry']:.2f} is above {a['max_percent_of_account_in_one_position']}% of the account")
    pos = broker.positions(); orders = broker.open_orders()
    if a.get("no_borrowing", True):
        held = sum(broker.position_values().values()) if hasattr(broker, "position_values") else 0
        if held + order["qty"] * order["entry"] > equity + 0.01:
            reasons.append(f"would need borrowed money: ${held:,.0f} already invested + ${order['qty'] * order['entry']:,.0f} new is above the ${equity:,.0f} account")
    if len(pos) >= a["max_open_positions"]: reasons.append(f"already {len(pos)} positions open")
    if order["symbol"] in pos or any(o["symbol"] == order["symbol"] and o["side"] == "buy" for o in orders):
        reasons.append(f"duplicate: already holding or buying {order['symbol']}")
    age = (now - pd.Timestamp(order["price_time"])).total_seconds() / 60
    if age > rules["data"]["max_data_age_minutes_for_orders"]: reasons.append(f"price data is {age:.0f} minutes old")
    if not broker.market_open(): reasons.append("market is closed")
    th = rules["trading_hours_central"]
    hm = now_ct.strftime("%H:%M")
    last_entry = (pd.Timestamp(f"2000-01-01 {th['end']}") - pd.Timedelta(minutes=th["no_new_entries_in_last_minutes"])).strftime("%H:%M")
    if not (th["start"] <= hm < last_entry): reasons.append(f"outside entry hours ({hm} Central)")
    return (len(reasons) == 0, reasons)

def missing_stops(broker):
    """Every open position must have a stop order covering all its shares."""
    out = []
    for s, q in broker.positions().items():
        covered = sum(o["qty"] for o in broker.open_orders() if o["symbol"] == s and o["type"] == "stop")
        if covered < q: out.append((s, q, covered))
    return out
