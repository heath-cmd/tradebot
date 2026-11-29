"""Pilot: sends orders to the broker, only for orders Shield approved. Paper account only in version 1."""
import time

def place(order, approved, broker, journal=None):
    if not approved: return dict(status="refused", reason="not approved by Shield")
    cid = order["client_id"]  # unique per setup bar, so a repeated message can never create a second order
    if broker.find(cid): return dict(status="refused", reason="an order with this ID already exists")
    try:
        broker.buy_with_stop(order["symbol"], order["qty"], order["stop"], cid)
    except Exception as e:
        # timeout or error: never resend blindly. Check what the broker actually has.
        found = broker.find(cid)
        res = dict(status="check_after_error", error=str(e), broker_has_order=bool(found), order=found)
        if journal: journal.log("pilot_error", order["symbol"], details=res)
        return res
    found = broker.find(cid)
    if journal: journal.log("pilot_order", order["symbol"], details=dict(order=order, broker=found))
    return dict(status="sent", broker=found)

def fix_partial_fill(order, broker, journal=None):
    """If only part of the entry filled, make the stop cover exactly the filled shares."""
    f = broker.find(order["client_id"])
    if not f or f["filled_qty"] >= f["qty"]: return None
    for o in broker.open_orders():
        if o["symbol"] == order["symbol"] and o["type"] == "stop": broker.cancel(o["id"])
    broker.place_stop(order["symbol"], f["filled_qty"], order["stop"], order["client_id"] + "-stop-fix")
    if journal: journal.log("pilot_partial_fill", order["symbol"], details=dict(filled=f["filled_qty"], ordered=f["qty"]))
    return f["filled_qty"]

def restore_stop(symbol, qty, stop, broker, journal=None):
    broker.place_stop(symbol, qty, stop, f"{symbol}-restore-{int(time.time())}")
    if journal: journal.log("pilot_stop_restored", symbol, details=dict(qty=qty, stop=stop))
