╔════════════════════════════════════════════════════════════════════════════════╗
║                                                                                ║
║                    INTEGRATION TESTING GUIDE                                   ║
║                   Trading App Kite v4 — Phase 4                               ║
║                                                                                ║
║                        Run & Pass All Tests                                    ║
║                                                                                ║
╚════════════════════════════════════════════════════════════════════════════════╝

═══════════════════════════════════════════════════════════════════════════════════
UNDERSTANDING TEST STATUS
═══════════════════════════════════════════════════════════════════════════════════

There are THREE types of test results:

✅ PASS — Test ran successfully
❌ FAIL — Test ran but failed assertion
⏭️  SKIP — Test skipped (expected, preconditions not met)

SKIPPED tests are NOT failures. They're designed to skip when:
- No open positions logged (IT-006)
- Less than 20 closed trades (IT-007)
- Insufficient historical data (IT-008)

This is EXPECTED in the first run.

═══════════════════════════════════════════════════════════════════════════════════
INTEGRATION TESTS BREAKDOWN (13 Tests)
═══════════════════════════════════════════════════════════════════════════════════

GROUP 1: DATA FLOW (5 Tests)
────────────────────────────

✅ IT-001: Kite OHLCV → Filter Engine
   Status: Should PASS
   Prerequisites: Kite connection
   What it does:
   - Fetch Nifty 500 from Kite
   - Apply filters → 50-100 stock shortlist
   - Validate OHLCV data
   Success: Shortlist has 40-120 stocks in <30s

✅ IT-002: Filters → 6 Technical Indicators
   Status: Should PASS
   Prerequisites: Filtered stocks
   What it does:
   - Calculate EMA, RSI, MACD, BB, OBV, VMA
   - Validate against TradingView ±0.5%
   Success: All indicators match TradingView

✅ IT-003: Indicators → News (Parallel)
   Status: Should PASS
   Prerequisites: Indicators calculated
   What it does:
   - Fetch news from Finnhub, NSE, Google RSS
   - 3 sources in parallel
   Success: All news fetched in <10s

✅ IT-004: News → Haiku Phase 1
   Status: Should PASS
   Prerequisites: News data
   What it does:
   - Haiku scan 5-20 stocks
   - Score 1-10, verdict TAKE TRADE/WAIT/AVOID
   - Check cache_read_input_tokens > 0
   Success: Scores returned, caching verified

✅ IT-005: Haiku → Sonnet Phase 2
   Status: Should PASS
   Prerequisites: Haiku results
   What it does:
   - Sonnet deep dive on TAKE TRADE stocks
   - Entry, SL, Target prices
   - Cost tracking
   Success: Sonnet analysis complete, cost <$0.15

GROUP 2: JOURNAL & SELF-LEARNING (3 Tests)
──────────────────────────────────────────

⏭️  IT-006: AI Scan → Journal Intelligence
   Status: May SKIP (no open positions)
   Prerequisites: Open positions in journal
   What it does:
   - Analyze open positions vs live data
   - Hold/Add/Exit recommendations
   Success: Recommendations returned (or SKIP if no positions)
   
   How to make it PASS:
   1. Log a trade in Journal tab
   2. Run test again

⏭️  IT-007: Closed Trades → Self-Learning
   Status: May SKIP (need 20+ closed trades)
   Prerequisites: 20+ closed trades
   What it does:
   - Calculate win rate by pattern
   - Update knowledge.md
   Success: Win rates calculated (or SKIP if <20 trades)
   
   How to make it PASS:
   1. Complete 20+ trades
   2. Close them with outcomes
   3. Run test again

⏭️  IT-008: Self-Learning → Dynamic Context
   Status: May SKIP (insufficient data)
   Prerequisites: Win rate data
   What it does:
   - Pass live context to Claude
   - Personalized verdicts
   Success: Context passed (or SKIP if no data)
   
   How to make it PASS:
   1. Close 20+ trades with outcomes
   2. Run test again

GROUP 3: ALERTS (2 Tests)
────────────────────────

✅ IT-009: Scanner → Telegram Event Alerts
   Status: Should PASS
   Prerequisites: Telegram bot configured
   What it does:
   - Simulate SL hit
   - Send Telegram alert
   Success: Alert received on Telegram

✅ IT-010: EOD → Telegram Briefs
   Status: Should PASS
   Prerequisites: Telegram bot configured
   What it does:
   - Morning brief (9 AM)
   - EOD summary (5:30 PM)
   Success: Alerts sent to Telegram

GROUP 5: END-TO-END (2 Tests)
────────────────────────────

✅ IT-016: Complete EOD Flow
   Status: Should PASS
   Prerequisites: All layers working
   What it does:
   - Full pipeline: Kite → Filters → Indicators → News → Haiku → Sonnet
   - Generate reports (PDF/CSV)
   Success: Complete in <10 min, cost <$0.20

✅ IT-017: Live Monitoring
   Status: Should PASS (requires market hours)
   Prerequisites: WebSocket connection
   What it does:
   - KiteTicker WebSocket
   - Alert on price changes
   Success: Real-time prices updated

═══════════════════════════════════════════════════════════════════════════════════
HOW TO RUN INTEGRATION TESTS
═══════════════════════════════════════════════════════════════════════════════════

OPTION A: Run via KIRO
──────────────────────

cd C:\trading-app-kite\

# Run integration tests
kiro run --spec kiro.spec.yaml

# Watch live
kiro dashboard --live

# Results saved to:
kiro_results/integration_test_YYYYMMDD_HHMMSS.json
kiro_results/integration_test_YYYYMMDD_HHMMSS.txt

OPTION B: Run via Python directly
──────────────────────────────────

cd C:\trading-app-kite\

python run_kiro_tests.py

# Or manually
python << 'EOF'
from kiro_tests import *

results = []
results.append(test_it001_kite_to_filters())
results.append(test_it002_filters_to_indicators())
results.append(test_it003_indicators_to_news())
results.append(test_it004_news_to_haiku())
results.append(test_it005_haiku_to_sonnet())
results.append(test_it006_journal_intelligence())
results.append(test_it007_self_learning())
results.append(test_it008_dynamic_context())
results.append(test_it009_telegram_alerts())
results.append(test_it010_eod_briefs())
results.append(test_it016_eod_flow())
results.append(test_it017_live_monitoring())

print("\n" + "="*70)
print("RESULTS SUMMARY")
print("="*70)
for r in results:
    status = r.get('status', 'UNKNOWN')
    test_id = r.get('test_id', '?')
    print(f"{test_id}: {status}")
EOF

═══════════════════════════════════════════════════════════════════════════════════
EXPECTED RESULTS
═══════════════════════════════════════════════════════════════════════════════════

FIRST RUN (No trades logged):

IT-001: ✅ PASS (Kite + Filters working)
IT-002: ✅ PASS (Indicators match TradingView)
IT-003: ✅ PASS (News from 3 sources)
IT-004: ✅ PASS (Haiku scan working)
IT-005: ✅ PASS (Sonnet deep dive working)
IT-006: ⏭️  SKIP (No open positions)
IT-007: ⏭️  SKIP (No trade history)
IT-008: ⏭️  SKIP (No learning data)
IT-009: ✅ PASS (Telegram alerts sent)
IT-010: ✅ PASS (EOD briefs sent)
IT-016: ✅ PASS (Complete flow <10 min)
IT-017: ✅ PASS (WebSocket connected)

Summary:
✅ PASS: 10
❌ FAIL: 0
⏭️  SKIP: 3 (Expected — no data yet)

Result: ✅ READY FOR TRADING

AFTER 20+ TRADES CLOSED:

All 13 tests should PASS (including IT-006, IT-007, IT-008)

═══════════════════════════════════════════════════════════════════════════════════
HANDLING SKIPPED TESTS
═══════════════════════════════════════════════════════════════════════════════════

Skipped tests are NORMAL in early stages:

IT-006 (Journal Intelligence) SKIPS because:
  ✓ No trades logged yet
  ✓ Test expects: Has open positions
  ✓ Action: Log a trade → Test will PASS next time

IT-007 (Self-Learning) SKIPS because:
  ✓ Less than 20 closed trades
  ✓ Test expects: 20+ closed trades with outcomes
  ✓ Action: Complete 20+ trades → Test will PASS next time

IT-008 (Dynamic Context) SKIPS because:
  ✓ Insufficient learning data
  ✓ Test expects: Historical win rates available
  ✓ Action: Close trades with outcomes → Test will PASS next time

This is EXPECTED and NOT a failure.

═══════════════════════════════════════════════════════════════════════════════════
INTERPRETING TEST OUTPUT
═══════════════════════════════════════════════════════════════════════════════════

✅ PASS Example:

IT-001: Kite OHLCV → Filter Engine
✓ Fetched 500 stocks in 8.2s
✓ Filtered to 87 stocks in 2.1s
✓ All 87 stocks have valid OHLCV
✅ IT-001 PASS
Total time: 10.3s (target: <30s)

→ Test PASSED ✓

❌ FAIL Example:

IT-001: FAIL: ConnectionError: Kite API unreachable
❌ IT-001 FAIL: Connection refused

→ Test FAILED ✗
→ Action: Check Kite connection, re-run

⏭️  SKIP Example:

IT-006: AI Scan → Journal Intelligence
⚠ No open positions (OK for testing)
⏭️  IT-006 SKIP
Reason: No open positions

→ Test SKIPPED (expected)
→ Action: Log a trade and re-run

═══════════════════════════════════════════════════════════════════════════════════
TROUBLESHOOTING FAILED TESTS
═══════════════════════════════════════════════════════════════════════════════════

If a test FAILS (❌), check:

1. KITE CONNECTION
   Error: "Kite API unreachable"
   → Run: python scripts/kite_login.py
   → Verify .env has KITE_ACCESS_TOKEN

2. ANTHROPIC API
   Error: "API key invalid"
   → Check .env has ANTHROPIC_API_KEY
   → Verify key is valid on Anthropic console

3. INDICATORS
   Error: "Indicator mismatch"
   → Indicators should match TradingView ±0.5%
   → Check indicator calculations vs TradingView

4. NEWS FETCHING
   Error: "Finnhub/NSE API failed"
   → Check internet connection
   → Verify Finnhub API key in .env

5. TELEGRAM
   Error: "Telegram bot not responding"
   → Check TELEGRAM_BOT_TOKEN in .env
   → Verify bot created via @BotFather

═══════════════════════════════════════════════════════════════════════════════════
SUCCESS CRITERIA
═══════════════════════════════════════════════════════════════════════════════════

✅ READY FOR TRADING if:

PASS count:     10+ (out of 13)
FAIL count:     0
SKIP count:     0-3 (normal for early stage)
Execution time: <20 min for full suite
Cost:           <$0.30

Example good result:
✅ IT-001: PASS
✅ IT-002: PASS
✅ IT-003: PASS
✅ IT-004: PASS
✅ IT-005: PASS
⏭️  IT-006: SKIP
⏭️  IT-007: SKIP
⏭️  IT-008: SKIP
✅ IT-009: PASS
✅ IT-010: PASS
✅ IT-016: PASS
✅ IT-017: PASS

= 10 PASS, 0 FAIL, 3 SKIP → ✅ READY

═══════════════════════════════════════════════════════════════════════════════════
TIMELINE
═══════════════════════════════════════════════════════════════════════════════════

TODAY (May 27):
- 6:00 PM → Run integration tests (20 min)
- Expected: 10 PASS, 3 SKIP, 0 FAIL
- Status: ✅ READY

TOMORROW (May 28):
- 8:00 AM → UI validation (20 min)
- 9:15 AM → MARKET OPENS → GO LIVE 🚀

═══════════════════════════════════════════════════════════════════════════════════
NEXT STEP
═══════════════════════════════════════════════════════════════════════════════════

Run integration tests now:

cd C:\trading-app-kite\
python run_kiro_tests.py

Wait for results. You should see:
✅ 10+ PASS
⏭️  0-3 SKIP (normal)
❌ 0 FAIL

If all pass/skip (no fails), you're ready for tomorrow! 🚀

═══════════════════════════════════════════════════════════════════════════════════
Document Version: 1.0
Status: Ready for Integration Testing
═══════════════════════════════════════════════════════════════════════════════════
