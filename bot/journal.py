"""Journal: append-only log of every alert, decision and fill. Never edits or deletes past rows."""
import csv, os, json
import pandas as pd

DATA = os.environ.get("DATA_DIR", os.path.join(os.path.dirname(__file__), "..", "logs"))
LOG = os.environ.get("JOURNAL_PATH", os.path.join(DATA, "journal.csv"))
FIELDS = ["logged_at_central", "event", "symbol", "setup", "details", "price_source", "price_time"]

def log(event, symbol="", setup="", details=None, price_source="", price_time=""):
    new = not os.path.exists(LOG)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        if new: w.writeheader()
        w.writerow(dict(logged_at_central=pd.Timestamp.now(tz="America/Chicago").strftime("%Y-%m-%d %H:%M:%S"),
                        event=event, symbol=symbol, setup=setup,
                        details=json.dumps(details or {}), price_source=price_source, price_time=price_time))
