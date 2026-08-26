@echo off
REM Setup Windows Task Scheduler for TradeAI Daily & Weekly Post-Market Tasks
REM Run this script once as Administrator

echo Creating scheduled tasks for TradeAI...
echo 1. 7:30 PM IST: Kite Token Health Check
echo 2. 7:30 PM IST: FII & Market Mood Fetch
echo 3. 8:00 PM IST: Daily 4-Window Open Positions Review & Friday Weekly Opportunity Loss / Discovery Lab
echo.

schtasks /create /tn "TradeAI_730PM_TokenCheck" /tr "python C:\trading-app-kite\scheduler\post_market_scheduler.py --token-check" /sc daily /st 19:30 /f
schtasks /create /tn "TradeAI_FII_Mood" /tr "python C:\trading-app-kite\scheduler\fii_mood_scheduler.py" /sc daily /st 19:30 /f
schtasks /create /tn "TradeAI_800PM_PostMarket" /tr "python C:\trading-app-kite\scheduler\post_market_scheduler.py" /sc daily /st 20:00 /f

if %ERRORLEVEL% == 0 (
    echo.
    echo ✓ All Task Scheduler tasks created successfully!
    echo.
    echo To verify: schtasks /query /tn "TradeAI_800PM_PostMarket"
    echo To run now: schtasks /run /tn "TradeAI_800PM_PostMarket"
) else (
    echo.
    echo ✗ Failed to create tasks. Please run this script as Administrator.
)

pause
