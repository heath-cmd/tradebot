"""Broker connection. Version 1 supports the Alpaca PAPER account only: there is no real-money code path,
so the bot cannot trade real money until a live connection is added after the owner types "go live".
FakeBroker is used by the stress tests."""
import os, time

class TimeoutErr(Exception): pass

class AlpacaPaper:
    def __init__(self):
        from alpaca.trading.client import TradingClient
        self.c = TradingClient(os.environ["ALPACA_KEY_ID"], os.environ["ALPACA_SECRET_KEY"], paper=True)  # paper only
    def equity(self): return float(self.c.get_account().equity)
    def market_open(self): return bool(self.c.get_clock().is_open)
    def opens_today(self):
        """True on a trading day before the open (False on weekends and market holidays)."""
        import pandas as pd
        k = self.c.get_clock(); today = pd.Timestamp.now(tz="America/New_York").date()
        return (not k.is_open) and pd.Timestamp(k.next_open).tz_convert("America/New_York").date() == today
    def positions(self): return {p.symbol: float(p.qty) for p in self.c.get_all_positions()}
    def position_values(self): return {p.symbol: abs(float(p.market_value or 0)) for p in self.c.get_all_positions()}
    def open_orders(self):
        from alpaca.trading.requests import GetOrdersRequest
        return [dict(id=str(o.id), symbol=o.symbol, side=o.side.value, type=o.order_type.value, qty=float(o.qty),
                     client_id=o.client_order_id, stop=float(o.stop_price) if o.stop_price else None)
                for o in self.c.get_orders(GetOrdersRequest(status="open", nested=True))]
    def find(self, client_id):
        try:
            o = self.c.get_order_by_client_id(client_id)
            return dict(status=o.status.value, filled_qty=float(o.filled_qty or 0), qty=float(o.qty),
                        filled_price=float(o.filled_avg_price) if o.filled_avg_price else None)
        except Exception: return None
    def buy_with_stop(self, symbol, qty, stop, client_id):
        # GTC so the attached stop stays in place overnight (a DAY stop expired every evening).
        # Shield only allows entries during market hours, so the market entry fills right away.
        from alpaca.trading.requests import MarketOrderRequest, StopLossRequest
        from alpaca.trading.enums import OrderSide, TimeInForce, OrderClass
        self.c.submit_order(MarketOrderRequest(symbol=symbol, qty=qty, side=OrderSide.BUY, time_in_force=TimeInForce.GTC,
                            order_class=OrderClass.OTO, stop_loss=StopLossRequest(stop_price=stop), client_order_id=client_id))
    def cancel(self, order_id): self.c.cancel_order_by_id(order_id)
    def last_sell_price(self, symbol):
        from alpaca.trading.requests import GetOrdersRequest
        os_ = self.c.get_orders(GetOrdersRequest(status="closed", symbols=[symbol], limit=20))
        sells = [o for o in os_ if o.side.value == "sell" and o.filled_avg_price]
        return float(sells[0].filled_avg_price) if sells else None
    def sell(self, symbol, qty, client_id):
        from alpaca.trading.requests import MarketOrderRequest
        from alpaca.trading.enums import OrderSide, TimeInForce
        self.c.submit_order(MarketOrderRequest(symbol=symbol, qty=qty, side=OrderSide.SELL, time_in_force=TimeInForce.DAY, client_order_id=client_id))
    def place_stop(self, symbol, qty, stop, client_id):
        from alpaca.trading.requests import StopOrderRequest
        from alpaca.trading.enums import OrderSide, TimeInForce
        self.c.submit_order(StopOrderRequest(symbol=symbol, qty=qty, side=OrderSide.SELL, time_in_force=TimeInForce.GTC, stop_price=stop, client_order_id=client_id))

class FakeBroker:
    """In-memory paper broker for tests. Can simulate timeouts and partial fills."""
    def __init__(self, equity=1000.0, is_open=True):
        self.eq, self.is_open, self.orders, self.pos = equity, is_open, {}, {}
        self.timeout_next = False; self.partial_next = None; self.n = 0
        self.unfilled_next = False; self.fail_sell_next = False
    def equity(self): return self.eq
    def market_open(self): return self.is_open
    def opens_today(self): return not self.is_open
    def positions(self): return {s: q for s, q in self.pos.items() if q > 0}
    def position_values(self): return {s: q * 10.0 for s, q in self.positions().items()}  # fake fills are at $10
    def open_orders(self): return [o for o in self.orders.values() if o["status"] == "open"]
    def find(self, cid):
        o = self.orders.get(cid); return None if o is None else dict(status=o["status"], filled_qty=o.get("filled_qty", 0), qty=o["qty"], filled_price=o.get("price"))
    def buy_with_stop(self, symbol, qty, stop, client_id):
        if client_id in self.orders: raise ValueError("duplicate client_order_id")  # brokers refuse duplicates
        filled = 0 if self.unfilled_next else (self.partial_next or qty); self.partial_next = None; self.unfilled_next = False
        self.orders[client_id] = dict(id=client_id, client_id=client_id, symbol=symbol, side="buy", type="market", qty=qty,
                                      status="filled" if filled == qty else ("new" if filled == 0 else "partially_filled"), filled_qty=filled, price=10.0)
        if not filled: return  # entry still waiting at the broker (paper fills at the open can take minutes)
        self.pos[symbol] = self.pos.get(symbol, 0) + filled
        self.place_stop(symbol, qty, stop, client_id + "-stop")
        if self.timeout_next: self.timeout_next = False; raise TimeoutErr("broker did not answer")
    def cancel(self, oid): self.orders[oid]["status"] = "canceled"
    def last_sell_price(self, symbol): return None
    def sell(self, symbol, qty, client_id):
        if self.fail_sell_next: self.fail_sell_next = False; raise ValueError("insufficient qty available for order")
        self.orders[client_id] = dict(id=client_id, client_id=client_id, symbol=symbol, side="sell", type="market", qty=qty, status="filled")
        self.pos[symbol] -= qty
    def place_stop(self, symbol, qty, stop, client_id):
        if qty <= 0: raise ValueError("qty must be > 0")  # what Alpaca answers
        self.n += 1; cid = client_id if client_id not in self.orders else f"{client_id}-{self.n}"
        self.orders[cid] = dict(id=cid, client_id=cid, symbol=symbol, side="sell", type="stop", qty=qty, stop=stop, status="open")

class PlannedBalance:
    """Makes the broker look like an account of the planned size (rules: starting_balance_dollars).
    Alpaca paper accounts start at $100,000; this records the broker balance the first time the bot runs,
    then reports planned balance + profit/loss since then. Everything else passes straight through."""
    def __init__(self, broker, planned, path):
        import json
        self.b, self.planned, self.path = broker, float(planned), path
        try: self.base = json.load(open(path))["broker_equity_at_start"]
        except Exception:
            self.base = broker.equity(); os.makedirs(os.path.dirname(path), exist_ok=True)
            json.dump(dict(broker_equity_at_start=self.base, planned=self.planned), open(path, "w"))
    def equity(self): return self.planned + (self.b.equity() - self.base)
    def __getattr__(self, name): return getattr(self.b, name)
