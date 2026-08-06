@echo off
REM Setup Windows Task Scheduler for FII & Market Mood daily fetch at 7:30 PM IST
REM Run this script once as Administrator

echo Creating scheduled task: TradeAI_FII_Mood
echo Schedule: Daily at 19:30 (7:30 PM IST)
echo.

schtasks /create /tn "TradeAI_FII_Mood" /tr "python C:\trading-app-kite\scheduler\fii_mood_scheduler.py" /sc daily /st 19:30 /f

if %ERRORLEVEL% == 0 (
    echo.
    echo ✓ Task created successfully!
    echo.
    echo To verify: schtasks /query /tn "TradeAI_FII_Mood"
    echo To run now: schtasks /run /tn "TradeAI_FII_Mood"
    echo To delete:  schtasks /delete /tn "TradeAI_FII_Mood" /f
) else (
    echo.
    echo ✗ Failed to create task. Run this script as Administrator.
)

pause
