#!/usr/bin/env bash
# Pull the latest version of the bot from GitHub and restart it: bash ~/tradebot/deploy/update.sh
set -e
cd "$(dirname "$0")/.."
git pull --ff-only
.venv/bin/pip install -q -r requirements.txt
sudo systemctl restart tradebot
sleep 3; systemctl is-active tradebot && echo "Updated and running."
