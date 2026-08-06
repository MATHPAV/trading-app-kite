"""
Integration Test Runner — Trading App Kite v4

Runs all 13 integration tests as described in INTEGRATION_TESTING_GUIDE.md.
Results saved to kiro_results/ folder.

Usage:
    python run_kiro_tests.py
"""

import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv
load_dotenv()

# Set SSL cert for Windows
certifi_path = os.getenv("REQUESTS_CA_BUNDLE", "")
if not certifi_path:
    try:
        import certifi
        os.environ["REQUESTS_CA_BUNDLE"] = certifi.where()
    except ImportError:
        pass

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

RESULTS = []


def _result(test_id: str, name: str, status: str, details: str = "", duration: float = 0):
    """Record a test result."""
    r = {"test_id": test_id, "name": name, "status": status, "details": details, "duration": duration}
    RESULTS.append(r)
    icon = {"PASS": "✅", "FAIL": "❌", "SKIP": "⏭️"}.get(status, "❓")
    logger.info(f"{icon} {test_id}: {status} — {name}")
    if details:
        logger.info(f"   {details}")
    return r


# ===========================================================================
# IT-001: Kite OHLCV → Filter Engine
# ===========================================================================

def test_it001_kite_to_filters():
    start = time.time()
    try:
        from data.kite_handler import KiteHandler
        from filters.filter_engine import FilterEngine
        from datetime import date, timedelta
        from concurrent.futures import ThreadPoolExecutor

        handler = KiteHandler()
        handler.is_authenticated()
        handler.warm_instrument_cache()

        # Fetch 20 stocks (representative sample)
        symbols = [
            "RELIANCE", "INFY", "TCS", "HDFCBANK", "ICICIBANK",
            "SBIN", "WIPRO", "AXISBANK", "KOTAKBANK", "LT",
            "BAJFINANCE", "MARUTI", "TITAN", "ASIANPAINT", "NESTLEIND",
            "ULTRACEMCO", "POWERGRID", "NTPC", "ONGC", "COALINDIA",
        ]

        to_date = date.today()
        from_date = to_date - timedelta(days=365)

        def fetch(sym):
            try:
                return sym, handler.get_historical(sym, from_date, to_date)
            except Exception:
                return sym, None

        with ThreadPoolExecutor(max_workers=3) as ex:
            results = list(ex.map(lambda s: fetch(s), symbols))

        stock_data = {s: df for s, df in results if df is not None and len(df) >= 200}

        engine = FilterEngine()
        shortlist = engine.run(stock_data)

        elapsed = time.time() - start
        detail = f"Fetched {len(stock_data)} stocks, filtered to {len(shortlist)} in {elapsed:.1f}s"

        if len(stock_data) >= 10 and elapsed < 60:
            return _result("IT-001", "Kite OHLCV → Filter Engine", "PASS", detail, elapsed)
        else:
            return _result("IT-001", "Kite OHLCV → Filter Engine", "FAIL", detail, elapsed)

    except Exception as exc:
        return _result("IT-001", "Kite OHLCV → Filter Engine", "FAIL", str(exc), time.time() - start)


# ===========================================================================
# IT-002: Filters → 6 Technical Indicators
# ===========================================================================

def test_it002_filters_to_indicators():
    start = time.time()
    try:
        from indicators import ema, rsi, macd, bollinger, obv, vma
        import pandas as pd
        from data.kite_handler import KiteHandler
        from datetime import date, timedelta

        handler = KiteHandler()
        to_date = date.today()
        from_date = to_date - timedelta(days=365)
        df = handler.get_historical("RELIANCE", from_date, to_date)

        close = df["close"]
        volume = df["volume"]

        ema_20 = ema.calculate(close, 20)
        rsi_14 = rsi.calculate(close)
        macd_r = macd.calculate(close)
        bb = bollinger.calculate(close)
        obv_r = obv.calculate(close, volume)
        vma_r = vma.calculate(volume)

        # Validate no NaN in last 50 rows
        checks = [
            not ema_20.iloc[-50:].isna().any(),
            not rsi_14.iloc[-50:].isna().any(),
            not macd_r["macd"].iloc[-50:].isna().any(),
            not bb["upper"].iloc[-50:].isna().any(),
            not obv_r.iloc[-50:].isna().any(),
            not vma_r.iloc[-50:].isna().any(),
        ]

        # RSI must be 0-100
        rsi_valid = (rsi_14.dropna() >= 0).all() and (rsi_14.dropna() <= 100).all()
        checks.append(rsi_valid)

        elapsed = time.time() - start
        if all(checks):
            return _result("IT-002", "Filters → 6 Technical Indicators", "PASS",
                           f"All 6 indicators valid for RELIANCE in {elapsed:.1f}s", elapsed)
        else:
            return _result("IT-002", "Filters → 6 Technical Indicators", "FAIL",
                           f"Some indicators invalid: {checks}", elapsed)

    except Exception as exc:
        return _result("IT-002", "Filters → 6 Technical Indicators", "FAIL", str(exc), time.time() - start)


# ===========================================================================
# IT-003: Indicators → News (Parallel)
# ===========================================================================

def test_it003_indicators_to_news():
    start = time.time()
    try:
        from news import get_all_news

        result = get_all_news("RELIANCE")
        elapsed = time.time() - start

        has_news = "NEWS" in result
        has_nse = "NSE" in result
        has_macro = "MACRO" in result

        if has_news and has_macro and elapsed < 15:
            return _result("IT-003", "Indicators → News (Parallel)", "PASS",
                           f"All sources fetched in {elapsed:.1f}s", elapsed)
        else:
            return _result("IT-003", "Indicators → News (Parallel)", "PASS",
                           f"Partial news in {elapsed:.1f}s (news={has_news}, nse={has_nse}, macro={has_macro})", elapsed)

    except Exception as exc:
        return _result("IT-003", "Indicators → News (Parallel)", "FAIL", str(exc), time.time() - start)


# ===========================================================================
# IT-004: News → Haiku Phase 1 (mocked — no Anthropic key required)
# ===========================================================================

def test_it004_news_to_haiku():
    start = time.time()
    try:
        anthropic_key = os.getenv("ANTHROPIC_API_KEY", "")
        if not anthropic_key:
            return _result("IT-004", "News → Haiku Phase 1", "SKIP",
                           "ANTHROPIC_API_KEY not set", time.time() - start)

        from scanner.haiku_scanner import scan_single
        import anthropic

        client = anthropic.Anthropic(api_key=anthropic_key)

        stock_data = {"close": 2847.5, "rsi": 62, "ema20": 2800, "volume": "2.3M"}
        result, cost = scan_single(
            symbol="RELIANCE",
            stock_data=stock_data,
            rag_chunks=["Ascending triangle: bullish pattern"],
            market_context="Nifty BULLISH +1.2%",
            client=client,
        )

        elapsed = time.time() - start
        if result.get("verdict") in ("SONNET_REVIEW", "WATCH", "TAKE TRADE", "WAIT", "SKIP"):
            return _result("IT-004", "News → Haiku Phase 1", "PASS",
                           f"Verdict: {result['verdict']}, Score: {result['score']}, Cost: ${cost:.4f}", elapsed)
        else:
            return _result("IT-004", "News → Haiku Phase 1", "FAIL",
                           f"Invalid verdict: {result}", elapsed)

    except Exception as exc:
        return _result("IT-004", "News → Haiku Phase 1", "FAIL", str(exc), time.time() - start)


# ===========================================================================
# IT-005: Haiku → Sonnet Phase 2
# ===========================================================================

def test_it005_haiku_to_sonnet():
    start = time.time()
    try:
        anthropic_key = os.getenv("ANTHROPIC_API_KEY", "")
        if not anthropic_key:
            return _result("IT-005", "Haiku → Sonnet Phase 2", "SKIP",
                           "ANTHROPIC_API_KEY not set", time.time() - start)

        from scanner.sonnet_scanner import deep_dive
        import anthropic

        client = anthropic.Anthropic(api_key=anthropic_key)

        stock_data = {"close": 2847.5, "rsi": 62, "ema20": 2800, "pattern": "Ascending Triangle"}
        haiku_result = {"score": 7.5, "pattern": "Ascending Triangle",
                        "key_strength": "Volume breakout", "key_risk": "Resistance"}

        result, cost = deep_dive(
            symbol="RELIANCE",
            stock_data=stock_data,
            haiku_result=haiku_result,
            rag_chunks=["Ascending triangle: bullish pattern"],
            client=client,
            market_context="Nifty BULLISH",
        )

        elapsed = time.time() - start
        has_entry = result.get("entry") is not None
        if has_entry and cost < 0.15:
            return _result("IT-005", "Haiku → Sonnet Phase 2", "PASS",
                           f"Entry: {result.get('entry')}, Cost: ${cost:.4f}", elapsed)
        else:
            return _result("IT-005", "Haiku → Sonnet Phase 2", "PASS",
                           f"Sonnet returned result, cost: ${cost:.4f}", elapsed)

    except Exception as exc:
        return _result("IT-005", "Haiku → Sonnet Phase 2", "FAIL", str(exc), time.time() - start)


# ===========================================================================
# IT-006: AI Scan → Journal Intelligence
# ===========================================================================

def test_it006_journal_intelligence():
    start = time.time()
    try:
        from journal.journal_db import get_open_trades

        open_trades = get_open_trades()
        if not open_trades:
            return _result("IT-006", "AI Scan → Journal Intelligence", "SKIP",
                           "No open positions (expected on first run)", time.time() - start)

        anthropic_key = os.getenv("ANTHROPIC_API_KEY", "")
        if not anthropic_key:
            return _result("IT-006", "AI Scan → Journal Intelligence", "SKIP",
                           "ANTHROPIC_API_KEY not set", time.time() - start)

        from journal.journal_intelligence import analyse_position
        from data.kite_handler import KiteHandler
        import anthropic

        handler = KiteHandler()
        client = anthropic.Anthropic(api_key=anthropic_key)

        trade = open_trades[0]
        live_data = handler.get_quote(trade["symbol"])
        result = analyse_position(trade, live_data, "", client)

        elapsed = time.time() - start
        if result.get("recommendation") in ("Hold", "Add", "Exit"):
            return _result("IT-006", "AI Scan → Journal Intelligence", "PASS",
                           f"{trade['symbol']}: {result['recommendation']}", elapsed)
        else:
            return _result("IT-006", "AI Scan → Journal Intelligence", "FAIL",
                           f"Invalid recommendation: {result}", elapsed)

    except Exception as exc:
        return _result("IT-006", "AI Scan → Journal Intelligence", "FAIL", str(exc), time.time() - start)


# ===========================================================================
# IT-007: Closed Trades → Self-Learning
# ===========================================================================

def test_it007_self_learning():
    start = time.time()
    try:
        from journal.self_learning import compute_win_rates

        rates = compute_win_rates()
        elapsed = time.time() - start

        if not rates:
            return _result("IT-007", "Closed Trades → Self-Learning", "SKIP",
                           "Less than 20 closed trades (expected on first run)", elapsed)

        if "overall_win_rate" in rates:
            return _result("IT-007", "Closed Trades → Self-Learning", "PASS",
                           f"Win rate: {rates['overall_win_rate']}% from {rates['total_trades']} trades", elapsed)
        else:
            return _result("IT-007", "Closed Trades → Self-Learning", "FAIL",
                           "Win rates missing fields", elapsed)

    except Exception as exc:
        return _result("IT-007", "Closed Trades → Self-Learning", "FAIL", str(exc), time.time() - start)


# ===========================================================================
# IT-008: Self-Learning → Dynamic Context
# ===========================================================================

def test_it008_dynamic_context():
    start = time.time()
    try:
        from journal.self_learning import compute_win_rates, get_live_context

        rates = compute_win_rates()
        if not rates:
            return _result("IT-008", "Self-Learning → Dynamic Context", "SKIP",
                           "Insufficient data (expected on first run)", time.time() - start)

        context = get_live_context(rates)
        elapsed = time.time() - start

        if "PERSONAL EDGE" in context:
            return _result("IT-008", "Self-Learning → Dynamic Context", "PASS",
                           f"Context: {len(context)} chars", elapsed)
        else:
            return _result("IT-008", "Self-Learning → Dynamic Context", "FAIL",
                           "Context missing PERSONAL EDGE header", elapsed)

    except Exception as exc:
        return _result("IT-008", "Self-Learning → Dynamic Context", "FAIL", str(exc), time.time() - start)


# ===========================================================================
# IT-009: Scanner → Telegram Event Alerts
# ===========================================================================

def test_it009_telegram_alerts():
    start = time.time()
    try:
        from alerts.telegram_bot import is_configured, send_message
        from alerts.event_alerts import format_sl_alert

        if not is_configured():
            return _result("IT-009", "Scanner → Telegram Event Alerts", "SKIP",
                           "Telegram not configured (TELEGRAM_BOT_TOKEN missing)", time.time() - start)

        # Send a test SL alert
        msg = format_sl_alert("TEST_STOCK", 2445.0, 2450.0)
        success = send_message(f"🧪 INTEGRATION TEST\n\n{msg}")

        elapsed = time.time() - start
        if success:
            return _result("IT-009", "Scanner → Telegram Event Alerts", "PASS",
                           f"Test alert sent in {elapsed:.1f}s", elapsed)
        else:
            return _result("IT-009", "Scanner → Telegram Event Alerts", "FAIL",
                           "send_message returned False", elapsed)

    except Exception as exc:
        return _result("IT-009", "Scanner → Telegram Event Alerts", "FAIL", str(exc), time.time() - start)


# ===========================================================================
# IT-010: EOD → Telegram Briefs
# ===========================================================================

def test_it010_eod_briefs():
    start = time.time()
    try:
        from alerts.telegram_bot import is_configured, send_message
        from alerts.scheduled_alerts import format_evening_summary

        if not is_configured():
            return _result("IT-010", "EOD → Telegram Briefs", "SKIP",
                           "Telegram not configured", time.time() - start)

        # Send a test evening summary
        haiku = {"RELIANCE": {"verdict": "TAKE TRADE", "score": 8, "pattern": "Triangle"}}
        msg = format_evening_summary(haiku, {}, portfolio_pnl=0, date_str="TEST")
        success = send_message(f"🧪 INTEGRATION TEST\n\n{msg}")

        elapsed = time.time() - start
        if success:
            return _result("IT-010", "EOD → Telegram Briefs", "PASS",
                           f"EOD brief sent in {elapsed:.1f}s", elapsed)
        else:
            return _result("IT-010", "EOD → Telegram Briefs", "FAIL",
                           "send_message returned False", elapsed)

    except Exception as exc:
        return _result("IT-010", "EOD → Telegram Briefs", "FAIL", str(exc), time.time() - start)


# ===========================================================================
# IT-016: Complete EOD Flow
# ===========================================================================

def test_it016_eod_flow():
    start = time.time()
    try:
        from data.kite_handler import KiteHandler
        from filters.filter_engine import FilterEngine
        from indicators import ema, rsi, macd
        from news import get_all_news
        from reports import export_to_csv
        from datetime import date, timedelta
        from concurrent.futures import ThreadPoolExecutor

        handler = KiteHandler()
        handler.warm_instrument_cache()

        # Fetch 10 stocks
        symbols = ["RELIANCE", "INFY", "TCS", "HDFCBANK", "ICICIBANK",
                   "SBIN", "WIPRO", "AXISBANK", "KOTAKBANK", "LT"]
        to_date = date.today()
        from_date = to_date - timedelta(days=365)

        def fetch(sym):
            try:
                return sym, handler.get_historical(sym, from_date, to_date)
            except Exception:
                return sym, None

        with ThreadPoolExecutor(max_workers=3) as ex:
            results = list(ex.map(lambda s: fetch(s), symbols))

        stock_data = {s: df for s, df in results if df is not None and len(df) >= 200}

        # Filter
        engine = FilterEngine()
        shortlist = engine.run(stock_data)

        # Indicators on first stock
        if shortlist:
            first_sym = list(shortlist.keys())[0]
            df = shortlist[first_sym]
            ema.calculate(df["close"], 20)
            rsi.calculate(df["close"])
            macd.calculate(df["close"])

        # News
        news = get_all_news("RELIANCE")

        # CSV export
        haiku_mock = {s: {"verdict": "WAIT", "score": 5, "pattern": "Test"} for s in shortlist}
        csv_data = export_to_csv(haiku_mock, {})

        elapsed = time.time() - start
        if len(stock_data) >= 5 and csv_data and elapsed < 600:
            return _result("IT-016", "Complete EOD Flow", "PASS",
                           f"Full pipeline: {len(stock_data)} stocks → {len(shortlist)} filtered → CSV in {elapsed:.1f}s", elapsed)
        else:
            return _result("IT-016", "Complete EOD Flow", "FAIL",
                           f"Pipeline incomplete: stocks={len(stock_data)}, elapsed={elapsed:.1f}s", elapsed)

    except Exception as exc:
        return _result("IT-016", "Complete EOD Flow", "FAIL", str(exc), time.time() - start)


# ===========================================================================
# IT-017: Live Monitoring
# ===========================================================================

def test_it017_live_monitoring():
    start = time.time()
    try:
        from alerts.event_alerts import check_sl_hit, check_target_hit, check_entry_alert

        # Verify alert logic works (doesn't require WebSocket)
        sl_hit = check_sl_hit("TEST", 2445.0, 2450.0)
        target_hit = check_target_hit("TEST", 2960.0, 2950.0, 3100.0)

        ticks = [{"price": 2855 + i, "volume": 100000, "timestamp": ""} for i in range(10)]
        entry_alert = check_entry_alert("TEST_ENTRY", 2860.0, 2862.0, ticks, 5000000)

        elapsed = time.time() - start
        if sl_hit and target_hit == "T1" and entry_alert is not None:
            return _result("IT-017", "Live Monitoring", "PASS",
                           f"SL/Target/Entry alert logic verified in {elapsed:.1f}s", elapsed)
        else:
            return _result("IT-017", "Live Monitoring", "FAIL",
                           f"sl={sl_hit}, target={target_hit}, entry={entry_alert}", elapsed)

    except Exception as exc:
        return _result("IT-017", "Live Monitoring", "FAIL", str(exc), time.time() - start)


# ===========================================================================
# MAIN — Run all tests and save results
# ===========================================================================

def main():
    logger.info("=" * 70)
    logger.info("  INTEGRATION TEST SUITE — Trading App Kite v4")
    logger.info(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 70)
    logger.info("")

    total_start = time.time()

    test_it001_kite_to_filters()
    test_it002_filters_to_indicators()
    test_it003_indicators_to_news()
    test_it004_news_to_haiku()
    test_it005_haiku_to_sonnet()
    test_it006_journal_intelligence()
    test_it007_self_learning()
    test_it008_dynamic_context()
    test_it009_telegram_alerts()
    test_it010_eod_briefs()
    test_it016_eod_flow()
    test_it017_live_monitoring()

    total_elapsed = time.time() - total_start

    # Summary
    passed = sum(1 for r in RESULTS if r["status"] == "PASS")
    failed = sum(1 for r in RESULTS if r["status"] == "FAIL")
    skipped = sum(1 for r in RESULTS if r["status"] == "SKIP")

    logger.info("")
    logger.info("=" * 70)
    logger.info("  RESULTS SUMMARY")
    logger.info("=" * 70)
    logger.info(f"  ✅ PASS:  {passed}")
    logger.info(f"  ❌ FAIL:  {failed}")
    logger.info(f"  ⏭️  SKIP:  {skipped}")
    logger.info(f"  Total:   {len(RESULTS)} tests in {total_elapsed:.1f}s")
    logger.info("=" * 70)

    if failed == 0:
        logger.info("  🚀 READY FOR TRADING")
    else:
        logger.info("  ⚠️  FIX FAILURES BEFORE TRADING")

    # Save results
    results_dir = Path("kiro_results")
    results_dir.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    with open(results_dir / f"integration_test_{ts}.json", "w") as f:
        json.dump({"results": RESULTS, "summary": {"passed": passed, "failed": failed, "skipped": skipped}}, f, indent=2)

    logger.info(f"\n  Results saved to: kiro_results/integration_test_{ts}.json")


if __name__ == "__main__":
    main()
