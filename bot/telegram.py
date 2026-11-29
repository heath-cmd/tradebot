"""Sends messages to the owner's private Telegram chat. Token and chat id come from secret settings only."""
import os, requests

def send(text):
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not tok or not chat:
        print("[telegram not set up] " + text); return False
    r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", json=dict(chat_id=chat, text=text), timeout=10)
    return r.ok
