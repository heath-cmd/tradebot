"""TradeBot main loop (paper). Runs forever on the cloud server; the server restarts it after any crash.
Every minute: Shield checks stops and daily limits. At each hourly bar close (:30 past, plus 1 minute):
Scout scans, Shield checks each setup, Pilot places approved paper orders, exits are managed.
3:30 PM Central on trading days: the coordinator sends the daily message. Owner commands in Telegram:
/status, /stop (stops all new trading), /resume."""
import os, sys, json, math, time, threading, traceback, yaml, requests
sys.path.insert(0, os.path.dirname(__file__))
import pandas as pd
import data, scout, shield, pilot, journal, telegram, premarket, rs_daily
from broker import AlpacaPaper, PlannedBalance

ROOT = os.path.join(os.path.dirname(__file__), "..")
POS = os.path.join(os.environ.get("DATA_DIR", os.path.join(ROOT, "logs")), "positions.json")
def rules(): return yaml.safe_load(open(os.path.join(ROOT, "rules.yaml")))
def load_pos():
    try: return json.load(open(POS))
    except Exception: return {}
def save_pos(p): json.dump(p, open(POS, "w"), indent=1)

def hourly(b, R, now):
    st = shield.load_state()
    bars, src, pulled = data.hourly_bars(R["watchlist"])
    up, mk = True, None
    days = R["setup_heavy_volume_breakout"].get("only_when_spy_above_its_daily_average_days")
    if days:
        try: up, mk = data.spy_uptrend(days)
        except Exception as e: up, mk = False, dict(error=str(e))  # no market reading means no new trades
        journal.log("market_check", "SPY", details=dict(uptrend=up, **(mk or {})), price_source=(mk or {}).get("source", "none"), price_time=(mk or {}).get("close_date", ""))
    alerts, stale = scout.scan(bars, R, now=now, market_up=up)
    journal.log("scout_run", details=dict(scanned=len(bars), alerts=len(alerts), stale=len(stale)), price_source=src, price_time=str(pulled))
    if len(stale) > len(bars) / 2: telegram.send(f"Scout: stale data on {len(stale)} stocks. No new trades this hour.")
    tracked = load_pos()
    # exits for open positions (Pilot carries out the exit rules; exits only ever reduce risk)
    for s, p in list(tracked.items()):
        if p.get("strategy") == "rs": continue  # daily strategy positions have their own exit (rs_open)
        if s not in b.positions(): continue  # closes are recorded by every_minute
        d = bars.get(s)
        if d is None or len(d) < 10: continue
        last = d.iloc[-1]; qty = b.positions()[s]
        if not p.get("half") and last.High >= p["target"] and qty >= 2:
            for o in b.open_orders():
                if o["symbol"] == s and o["type"] == "stop": b.cancel(o["id"])
            half = int(qty // 2); b.sell(s, half, f"{s}-half-{d.index[-1]:%Y%m%d%H%M}")
            b.place_stop(s, qty - half, p["stop"], f"{s}-stop2-{d.index[-1]:%Y%m%d%H%M}"); p["half"] = True
            journal.log("took_half_profit", s, details=dict(shares=half, target=p["target"]), price_source=src, price_time=str(d.index[-1]))
        elif last.Close < d.Close.iloc[-10:].mean():
            for o in b.open_orders():
                if o["symbol"] == s and o["type"] == "stop": b.cancel(o["id"])
            b.sell(s, qty, f"{s}-exit-{d.index[-1]:%Y%m%d%H%M}")
            journal.log("exit_trailing", s, details=dict(shares=qty, close=float(last.Close)), price_source=src, price_time=str(d.index[-1]))
            telegram.send(f"Pilot (paper): sold {qty:g} {s}, closed below its 10-bar average.")
    save_pos(tracked)
    slots = R["setup_heavy_volume_breakout"].get("slots", 1)
    for a in alerts:
        journal.log("scout_alert", a["symbol"], a["setup"], a, src, a["bar_time"])
        held = [x for x, p in load_pos().items() if p.get("strategy", "hourly") == "hourly" and x in b.positions()]
        if len(held) >= slots:
            journal.log("slot_full", a["symbol"], a["setup"], dict(held=held, slots=slots)); continue
        try: price, ptime = data.latest_price(a["symbol"])
        except Exception as e: journal.log("price_error", a["symbol"], details=str(e)); continue
        qty = shield.size(price, a["stop"], b.equity(), R)
        o = dict(symbol=a["symbol"], entry=price, stop=a["stop"], qty=qty, price_time=str(ptime),
                 client_id=f"{a['symbol']}-{pd.Timestamp(a['bar_time']):%Y%m%d%H%M}")
        ok, why = shield.check(o, b, R, st, pd.Timestamp.now(tz="UTC"))
        journal.log("shield_" + ("approved" if ok else "blocked"), a["symbol"], a["setup"], dict(order=o, reasons=why), "Alpaca IEX", str(ptime))
        if not ok:
            telegram.send(f"Shield blocked {a['symbol']}: {'; '.join(why)}"); continue
        r = pilot.place(o, ok, b, journal)
        if r["status"] == "sent":
            tracked[a["symbol"]] = dict(strategy="hourly", entry=price, stop=a["stop"], target=round(price + 2 * (price - a["stop"]), 2), half=False, client_id=o["client_id"])
            save_pos(tracked); pilot.fix_partial_fill(o, b, journal)
            telegram.send(f"Pilot (paper): bought {qty} {a['symbol']} near ${price:.2f}, stop ${a['stop']}. Why: {a['reason']}.")
        else: telegram.send(f"Pilot: {a['symbol']} order not sent ({r.get('reason') or r.get('error')}). Checking with broker.")

def every_minute(b, R, now):
    st = shield.load_state(); eq = b.equity()
    st = shield.new_day_check(st, eq, now.tz_convert(R["time_zone"]))
    was = st["halted"]
    tracked = load_pos(); held = b.positions()
    for s, p in list(tracked.items()):
        if s in held or any(o["symbol"] == s and o["side"] == "buy" for o in b.open_orders()): continue
        px = b.last_sell_price(s); win = px is not None and px > p["entry"]
        st["losses_in_row"] = 0 if win or p.get("half") else st["losses_in_row"] + 1
        journal.log("position_closed", s, details=dict(p, exit_price=px, result="win" if win or p.get("half") else "loss"), price_source="broker fill")
        telegram.send(f"Closed {s} at ${px if px else '?'} (entry ${p['entry']:.2f}).")
        tracked.pop(s)
    save_pos(tracked); st = shield.daily_limits(st, eq, R); shield.save_state(st)
    if st["halted"] and not was:
        for o in b.open_orders():
            if o["side"] == "buy": b.cancel(o["id"])
        journal.log("shield_stop_all", details=st); telegram.send(f"SHIELD STOPPED ALL TRADING for today: {st['halt_reason']}.")
    for s, q, cov in shield.missing_stops(b):
        p = load_pos().get(s)
        telegram.send(f"Shield: {s} has no stop on {q - cov:g} shares. Restoring it now.")
        if p: pilot.restore_stop(s, q - cov, p["stop"], b, journal)

def rs_breakeven(b, R):
    """Daily strategy: once a stock is up 2 x its risk (2R), raise its stop to the buy price, so a big gain can't
    turn into a loss. Checked every minute. The Lab (lab/exits, Dec 15) found this costs nothing; selling early did."""
    k = (R.get("setup_daily_rs_breakout") or {}).get("move_stop_to_buy_price_after_times_risk")
    if not k: return
    tracked = load_pos(); held = b.positions()
    for s, p in list(tracked.items()):
        if p.get("strategy") != "rs" or p.get("breakeven") or s not in held: continue
        try:
            f = b.find(p.get("client_id")) or {}
            entry = f.get("filled_price") or p["entry"]; risk = p.get("risk") or (p["entry"] - p["stop"])
            if risk <= 0: continue
            price, ptime = data.latest_price(s)
            if price < entry + k * risk: continue
            new = math.ceil(entry * 100 - 1e-6) / 100  # the buy price, rounded up to the cent
            if new <= p["stop"]: p["breakeven"] = True; save_pos(tracked); continue
            p.update(stop=new, risk=risk, breakeven=True); save_pos(tracked)  # saved first: if anything below fails, Shield restores the stop at the new price
            for o in b.open_orders():
                if o["symbol"] == s and o["type"] == "stop": b.cancel(o["id"])
            pilot.wait_stop_gone(b, s)
            b.place_stop(s, held[s], new, f"{s}-rs-be-{pd.Timestamp.now(tz='UTC'):%Y%m%d%H%M}")
            journal.log("stop_to_buy_price", s, "daily strength", dict(shares=held[s], buy_price=entry, price=price, new_stop=new), "Alpaca IEX", str(ptime))
            telegram.send(f"Pilot (paper): {s} is up {(price - entry) / risk:.1f}R (${price:.2f} vs buy ${entry:.2f}). Stop raised to the buy price ${new:.2f}.")
        except Exception as e:  # never stop the loop; Shield puts back any missing stop within a minute
            journal.log("pilot_error", s, "daily strength", dict(action="stop to buy price", error=str(e)[:300]))

def rs_scan(b, R, ct):
    """After the close: scan all stocks on daily bars, plan tomorrow's sells and buys, and tell the owner."""
    r = R["setup_daily_rs_breakout"]; today = ct.tz_convert("America/New_York").date()
    syms = rs_daily.universe()
    frames, src, pulled = rs_daily.daily_bars(sorted(set(syms) | {"SPY"}))
    spy = frames.pop("SPY", None)
    if spy is None or spy.index[-1].date() != today:
        journal.log("rs_scan_skipped", details="no trading today (no SPY bar for today)", price_source=src, price_time=str(pulled)); return
    sigs, m = rs_daily.compute(frames, spy.Close, r)
    tracked = load_pos(); held = b.positions()
    mine = [s for s, p in tracked.items() if p.get("strategy") == "rs" and s in held]
    sells = rs_daily.below_ema(m, mine)
    sigs = [x for x in sigs if x["symbol"] not in held]
    free = r["slots"] - (len(mine) - len(sells))
    buys = rs_daily.pick(sigs, free)
    plan = dict(day=str(today), sells=sells, buys=buys, done=False, signals=len(sigs), checked=int(m.has_bar.sum()), free_slots=free)
    rs_daily.save_plan(plan)
    journal.log("rs_scan", details=dict(plan, all_signals=[x["symbol"] for x in sigs]), price_source=src, price_time=str(pulled))
    lines = [f"Daily strength scan (PAPER), {today}: {plan['checked']:,} stocks checked, {len(sigs)} qualified."]
    if sells: lines.append("Selling at the next open (closed below the 20-day EMA): " + ", ".join(sells))
    if buys:
        lines.append(f"Buying at the next open ({len(buys)} of {max(free, 0)} free slots" + (", picked at random" if len(sigs) > len(buys) else "") + "):")
        lines += [f"{x['symbol']}: {x['reason']}" for x in buys]
    elif free <= 0: lines.append("No free slots, so no new buys.")
    else: lines.append("No new buys.")
    telegram.send("\n".join(lines))

def rs_open(b, R):
    """Next trading morning: carry out the plan. Sells first, then buys through Shield and Pilot."""
    r = R["setup_daily_rs_breakout"]; plan = rs_daily.load_plan(); st = shield.load_state()
    plan["done"] = True; rs_daily.save_plan(plan)  # once only, even if something below fails
    tracked = load_pos(); held = b.positions()
    for s in plan["sells"]:
        if s not in held or tracked.get(s, {}).get("strategy") != "rs": continue
        try:
            for o in b.open_orders():
                if o["symbol"] == s and o["type"] == "stop": b.cancel(o["id"])
            pilot.wait_stop_gone(b, s)
            b.sell(s, held[s], f"{s}-rs-exit-{plan['day'].replace('-', '')}")
        except Exception as e:  # one failed sell must not stop the rest; Shield restores the stop within a minute
            journal.log("pilot_error", s, "daily strength", dict(action="sell", error=str(e)[:300]))
            telegram.send(f"Pilot: could not sell {s} ({str(e)[:120]}). Its stop will be put back; please check."); continue
        journal.log("exit_below_ema", s, "daily strength", dict(shares=held[s]), "broker", "")
        telegram.send(f"Pilot (paper): sold {held[s]:g} {s}, closed below its 20-day EMA yesterday.")
    mine = [s for s, p in load_pos().items() if p.get("strategy") == "rs" and s in held and s not in plan["sells"]]
    for x in plan["buys"]:
        s = x["symbol"]
        if len(mine) >= r["slots"]: journal.log("slot_full", s, "daily strength", dict(held=mine)); break
        try: price, ptime = data.latest_price(s)
        except Exception as e: journal.log("price_error", s, details=str(e)); continue
        stop = round(price - r["stop_atr_multiple"] * x["atr"], 2)
        qty = shield.size(price, stop, b.equity(), R, risk_pct=r["risk_percent"])
        o = dict(symbol=s, entry=price, stop=stop, qty=qty, price_time=str(ptime), client_id=f"{s}-rs-{plan['day'].replace('-', '')}")
        ok, why = shield.check(o, b, R, st, pd.Timestamp.now(tz="UTC"))
        journal.log("shield_" + ("approved" if ok else "blocked"), s, "daily strength", dict(order=o, reasons=why), "Alpaca IEX", str(ptime))
        if not ok: telegram.send(f"Shield blocked {s}: {'; '.join(why)}"); continue
        res = pilot.place(o, ok, b, journal)
        if res["status"] == "sent":
            t = load_pos(); t[s] = dict(strategy="rs", entry=price, stop=stop, risk=round(price - stop, 4), half=False, client_id=o["client_id"]); save_pos(t); mine.append(s)
            try: pilot.fix_partial_fill(o, b, journal)
            except Exception as e: journal.log("pilot_error", s, "daily strength", dict(action="partial fill check", error=str(e)[:300]))
            telegram.send(f"Pilot (paper): bought {qty} {s} near ${price:.2f}, stop ${stop} (2 x ATR). Why: {x['reason']}.")
        else: telegram.send(f"Pilot: {s} order not sent ({res.get('reason') or res.get('error')}). Checking with broker.")

def premarket_alert(b, R, ct):
    P = R.get("premarket_gap_alert") or {}
    snap, src = premarket.snapshot(R["watchlist"])
    rows = premarket.gaps(snap, P.get("min_gap_percent", 5))
    journal.log("premarket_gaps", details=dict(checked=len(snap), gaps=rows), price_source=src, price_time=str(pd.Timestamp.now(tz="UTC")))
    telegram.send(premarket.message(rows, P.get("min_gap_percent", 5), len(snap), ct.strftime("%-I:%M %p Central")))

def daily_message(b, R):
    log = pd.read_csv(journal.LOG) if os.path.exists(journal.LOG) else pd.DataFrame(columns=journal.FIELDS)
    today = pd.Timestamp.now(tz=R["time_zone"]).strftime("%Y-%m-%d"); t = log[log.logged_at_central.str.startswith(today)]
    st = shield.load_state(); eq = b.equity(); day_pl = eq - (st.get("day_start_equity") or eq)
    pos = b.positions(); tracked = load_pos()
    lines = [f"Daily report, {today} (PAPER)",
             f"Scout alerts: {(t.event == 'scout_alert').sum()}. Shield approved {(t.event == 'shield_approved').sum()}, blocked {(t.event == 'shield_blocked').sum()}.",
             f"Pilot orders: {(t.event == 'pilot_order').sum()}. Exits: {t.event.isin(['exit_trailing', 'took_half_profit']).sum()}.",
             "Open trades: " + (", ".join(f"{s} {q:g} sh, stop ${tracked.get(s, {}).get('stop', '?')}" for s, q in pos.items()) or "none"),
             f"Account: ${eq:,.2f}. Today: {'+' if day_pl >= 0 else '-'}${abs(day_pl):,.2f}.",
             f"Shield: {'STOPPED, ' + st['halt_reason'] if st.get('halted') else 'no limits hit'}.",
             "Decision needed: none today."]
    blocked = t[t.event == "shield_blocked"]
    if len(blocked): lines.insert(5, "Blocked: " + "; ".join(f"{r.symbol} ({json.loads(r.details)['reasons'][0]})" for r in blocked.itertuples()))
    telegram.send("\n".join(lines))

def listen(b):
    tok, owner = os.environ.get("TELEGRAM_BOT_TOKEN"), str(os.environ.get("TELEGRAM_CHAT_ID"))
    off = 0
    while tok:
        try:
            r = requests.get(f"https://api.telegram.org/bot{tok}/getUpdates", params=dict(offset=off, timeout=50), timeout=60).json()
            for u in r.get("result", []):
                off = u["update_id"] + 1; m = u.get("message") or {}
                if str(m.get("chat", {}).get("id")) != owner: continue  # only the owner
                txt = (m.get("text") or "").strip().lower(); st = shield.load_state()
                if txt == "/stop":
                    st.update(halted=True, halt_reason="owner pressed stop"); shield.save_state(st)
                    for o in b.open_orders():
                        if o["side"] == "buy": b.cancel(o["id"])
                    telegram.send("Stopped. No new trades until you send /resume. Stops on open trades stay in place.")
                elif txt == "/resume":
                    st.update(halted=False, halt_reason="", losses_in_row=0); shield.save_state(st); telegram.send("Resumed (paper).")
                elif txt == "/status": daily_message(b, rules())
                elif txt == "go live": telegram.send("Real money isn't connected yet. Your Schwab connection has to be added first, and every live trade will need your yes.")
                else: telegram.send("Commands: /status, /stop, /resume.")
        except Exception: time.sleep(10)

def main():
    R = rules()
    b = PlannedBalance(AlpacaPaper(), R["account"]["starting_balance_dollars"],
                       os.path.join(os.environ.get("DATA_DIR", os.path.join(ROOT, "logs")), "balance_base.json"))
    telegram.send(f"TradeBot started (PAPER). Treating the account as ${b.equity():,.2f}.")
    threading.Thread(target=listen, args=(b,), daemon=True).start()
    last_hour = last_daily = last_pre = last_rs = None
    while True:
        try:
            R = rules(); now = pd.Timestamp.now(tz="UTC"); et = now.tz_convert("America/New_York"); ct = now.tz_convert(R["time_zone"])
            if b.market_open():
                every_minute(b, R, now)
                if (R.get("setup_daily_rs_breakout") or {}).get("enabled"): rs_breakeven(b, R)
                key = et.strftime("%Y%m%d%H")
                if et.minute >= 31 and key != last_hour and (et.hour, et.minute) >= (10, 31): hourly(b, R, now); last_hour = key
                rs = R.get("setup_daily_rs_breakout") or {}; plan = rs_daily.load_plan()
                if rs.get("enabled") and plan and not plan.get("done") and (et.hour, et.minute) >= (9, 31) \
                        and plan["day"] < str(et.date()) and (et.date() - pd.Timestamp(plan["day"]).date()).days <= 4:
                    rs_open(b, R)
            P = R.get("premarket_gap_alert") or {}
            if P.get("enabled") and ct.weekday() < 5 and last_pre != ct.date() and P.get("send_at_central", "08:00") <= ct.strftime("%H:%M") < "08:30":
                last_pre = ct.date()
                if b.opens_today(): premarket_alert(b, R, ct)
            rs = R.get("setup_daily_rs_breakout") or {}
            if rs.get("enabled") and ct.weekday() < 5 and last_rs != ct.date() and rs.get("scan_at_central", "15:20") <= ct.strftime("%H:%M") < "20:00":
                last_rs = ct.date()
                p = rs_daily.load_plan()
                if not (p and p.get("day") == str(ct.date())):
                    try: rs_scan(b, R, ct)
                    except Exception as e:
                        telegram.send(f"Daily strength scan failed, so no buys or sells are planned for tomorrow: {str(e)[:200]}"); raise
            if ct.strftime("%H:%M") >= "15:30" and ct.weekday() < 5 and last_daily != ct.date():
                daily_message(b, R); last_daily = ct.date()
        except Exception:
            journal.log("error", details=traceback.format_exc()[-1500:])
        time.sleep(60)

if __name__ == "__main__":
    main()
