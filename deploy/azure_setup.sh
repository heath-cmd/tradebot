#!/usr/bin/env bash
# TradeBot setup for an Ubuntu VM (Azure B1s). Run once with: sudo bash ~/tradebot/deploy/azure_setup.sh
# It installs Python, asks for your keys with hidden typing, stores them in a locked file
# (/etc/tradebot.env, readable only by the system), and runs the bot as a service that
# restarts itself after any crash or reboot.
set -euo pipefail
APP_USER="${SUDO_USER:-$(whoami)}"
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
DATA_DIR=/var/lib/tradebot

echo "== Installing Python (takes a few minutes) =="
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3-venv python3-pip git >/dev/null

echo "== Adding 1 GB of swap so the small VM doesn't run out of memory =="
if [ ! -f /swapfile ]; then
  fallocate -l 1G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "== Installing the bot's libraries =="
sudo -u "$APP_USER" python3 -m venv "$APP_DIR/.venv"
sudo -u "$APP_USER" "$APP_DIR/.venv/bin/pip" install -q --upgrade pip
sudo -u "$APP_USER" "$APP_DIR/.venv/bin/pip" install -q -r "$APP_DIR/requirements.txt"

if [ ! -f /etc/tradebot.env ]; then
  echo
  echo "== Your keys. Typing is hidden: paste each one and press Enter =="
  ask() {  # keeps asking until something is entered; strips stray spaces from pasting
    local v=""
    while [ -z "$v" ]; do
      if [ "$2" = hidden ]; then read -r -s -p "$1" v; echo; else read -r -p "$1" v; fi
      v="$(printf '%s' "$v" | tr -d '[:space:]')"
    done
    printf '%s' "$v"
  }
  K=$(ask "Alpaca PAPER API Key ID: " hidden)
  S=$(ask "Alpaca PAPER Secret Key: " hidden)
  T=$(ask "Telegram bot token (the new one): " hidden)
  C=""
  while ! [[ "$C" =~ ^-?[0-9]+$ ]]; do C=$(ask "Your Telegram chat ID (numbers only, from @userinfobot): " shown); done
  umask 077
  printf 'ALPACA_KEY_ID=%s\nALPACA_SECRET_KEY=%s\nTELEGRAM_BOT_TOKEN=%s\nTELEGRAM_CHAT_ID=%s\nDATA_DIR=%s\n' "$K" "$S" "$T" "$C" "$DATA_DIR" > /etc/tradebot.env
  chmod 600 /etc/tradebot.env; unset K S T C
else
  echo "== Keys already saved in /etc/tradebot.env (delete that file and rerun to change them) =="
fi

mkdir -p "$DATA_DIR" && chown "$APP_USER" "$DATA_DIR"

cat > /etc/systemd/system/tradebot.service <<UNIT
[Unit]
Description=TradeBot (paper trading)
After=network-online.target
Wants=network-online.target

[Service]
User=$APP_USER
WorkingDirectory=$APP_DIR
EnvironmentFile=/etc/tradebot.env
ExecStart=$APP_DIR/.venv/bin/python bot/main.py
Restart=always
RestartSec=15

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable --now tradebot
sleep 5
echo
if systemctl is-active --quiet tradebot; then
  echo "== TradeBot is RUNNING. You should get 'TradeBot started (PAPER)' in Telegram. =="
else
  echo "== TradeBot did not start. Copy the lines below and send them to Claude (they contain no keys): =="
  journalctl -u tradebot -n 30 --no-pager
fi
