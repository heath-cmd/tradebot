"""Sends messages to the owner's private Telegram chat. Token and chat id come from secret settings only.
Failures are printed to the service log with the status code only (never the token)."""
import os, requests

def send(text):
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not tok or not chat:
        print("[telegram not set up] " + text, flush=True); return False
    try:
        r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", json=dict(chat_id=chat, text=text), timeout=10)
    except Exception as e:
        print(f"[telegram send failed: {type(e).__name__}]", flush=True); return False
    if not r.ok:
        desc = ""
        try: desc = r.json().get("description", "")
        except Exception: pass
        print(f"[telegram send failed: HTTP {r.status_code} {desc}]", flush=True)
    return r.ok
