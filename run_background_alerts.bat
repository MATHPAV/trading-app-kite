@echo off
title TradeAI v4.0 - Background Telegram Alert Daemon
cd /d "c:\trading-app-kite"
echo ========================================================
echo TradeAI Headless Background Telegram Alert Daemon
echo Real-time Monitoring: Open Positions & Watchlist Candidates
echo ========================================================
python monitor/background_alert_daemon.py --interval 30
pause
