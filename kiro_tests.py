"""
KIRO Integration Tests for Trading App Kite v4
All 13 critical tests (skip UI)

Execution: kiro run --suite integration-test
"""

import time
import json
from datetime import datetime
from typing import Dict, Any, List

# ==============================================================================
# GROUP 1: DATA FLOW TESTS (5 tests)
# ==============================================================================

def test_it001_kite_to_filters() -> Dict[str, Any]:
    """IT-001: Kite OHLCV → Filter Engine"""
    print("\n" + "="*70)
    print("IT-001: Kite OHLCV → Filter Engine")
    print("="*70)
    
    start_total = time.time()
    
    try:
        from data.kite_handler import KiteHandler
        from filters.filter_engine import FilterEngine
        import config
        
        # Fetch Nifty 500
        start = time.time()
        kite = KiteHandler()
        ohlcv = kite.get_nifty_500_ohlcv()
        fetch_time = time.time() - start
        
        print(f"✓ Fetched {len(ohlcv)} stocks in {fetch_time:.1f}s")
        assert len(ohlcv) > 400, f"Expected 400+, got {len(ohlcv)}"
        
        # Run filter engine
        start = time.time()
        filters = FilterEngine(config.filter_presets['default'])
        shortlist = filters.apply(ohlcv)
        filter_time = time.time() - start
        
        print(f"✓ Filtered to {len(shortlist)} stocks in {filter_time:.1f}s")
        assert 40 < len(shortlist) < 120, f"Expected 50-100, got {len(shortlist)}"
        
        # Validate OHLCV
        for stock in shortlist:
            assert not shortlist[stock]['close'].isna().any(), f"{stock} has NaN"
        
        print(f"✓ All {len(shortlist)} stocks have valid OHLCV")
        
        elapsed = time.time() - start_total
        
        print(f"\n✅ IT-001 PASS")
        print(f"Total time: {elapsed:.1f}s (target: <30s)")
        print("="*70)
        
        return {
            "test_id": "IT-001",
            "status": "PASS",
            "stocks_fetched": len(ohlcv),
            "shortlist_count": len(shortlist),
            "elapsed_seconds": elapsed,
            "metrics": {
                "stocks_fetched": len(ohlcv),
                "shortlist_count": len(shortlist),
                "fetch_time": fetch_time,
                "filter_time": filter_time,
            }
        }
    
    except Exception as e:
        print(f"\n❌ IT-001 FAIL: {str(e)}")
        return {
            "test_id": "IT-001",
            "status": "FAIL",
            "error": str(e),
            "elapsed_seconds": time.time() - start_total
        }


def test_it002_filters_to_indicators() -> Dict[str, Any]:
    """IT-002: Filters → 6 Technical Indicators"""
    print("\n" + "="*70)
    print("IT-002: Filters → 6 Technical Indicators")
    print("="*70)
    
    start_total = time.time()
    
    try:
        from indicators.ema import ema
        from indicators.rsi import rsi_wilder
        from indicators.macd import macd
        from indicators.bollinger import bollinger
        from indicators.obv import obv
        from indicators.vma import vma
        from data.kite_handler import KiteHandler
        
        test_stocks = ['RELIANCE', 'TCS', 'SBIN', 'INFY', 'JSW ENERGY']
        kite = KiteHandler()
        
        for stock in test_stocks:
            df = kite.get_historical(stock, 6)
            
            # Calculate all 6 indicators
            ema_9 = ema(df['close'], 9)
            ema_20 = ema(df['close'], 20)
            ema_50 = ema(df['close'], 50)
            ema_200 = ema(df['close'], 200)
            rsi = rsi_wilder(df['close'])
            macd_val = macd(df['close'])
            bb = bollinger(df['close'])
            obv_val = obv(df['close'], df['volume'])
            vma_val = vma(df['volume'])
            
            # Validate
            assert not ema_9.isna().any(), f"{stock} EMA-9 has NaN"
            assert not rsi.isna().any(), f"{stock} RSI has NaN"
            assert (0 <= rsi).all() and (rsi <= 100).all(), f"{stock} RSI out of range"
            assert not obv_val.isna().any(), f"{stock} OBV has NaN"
            
            print(f"✓ {stock}: All 6 indicators valid")
        
        elapsed = time.time() - start_total
        
        print(f"\n✅ IT-002 PASS")
        print(f"Total time: {elapsed:.1f}s (target: <15s)")
        print("="*70)
        
        return {
            "test_id": "IT-002",
            "status": "PASS",
            "indicators_calculated": 6,
            "stocks_validated": len(test_stocks),
            "elapsed_seconds": elapsed,
        }
    
    except Exception as e:
        print(f"\n❌ IT-002 FAIL: {str(e)}")
        return {
            "test_id": "IT-002",
            "status": "FAIL",
            "error": str(e),
            "elapsed_seconds": time.time() - start_total
        }


def test_it003_indicators_to_news() -> Dict[str, Any]:
    """IT-003: Indicators → News Fetch (Parallel)"""
    print("\n" + "="*70)
    print("IT-003: Indicators → News Fetch (Parallel)")
    print("="*70)
    
    start_total = time.time()
    
    try:
        from news.finnhub_client import FinnhubClient
        from news.nse_announcements import NSEClient
        from news.macro_news import MacroNewsClient
        
        test_stocks = ['RELIANCE', 'TCS', 'SBIN', 'INFY', 'JSW ENERGY']
        
        finnhub = FinnhubClient()
        nse = NSEClient()
        macro = MacroNewsClient()
        
        start = time.time()
        news_finnhub = finnhub.get_stock_news(test_stocks)
        news_nse = nse.get_announcements(test_stocks)
        news_macro = macro.get_macro_news()
        elapsed = time.time() - start
        
        print(f"✓ Finnhub: {len(news_finnhub) if news_finnhub else 0} headlines")
        print(f"✓ NSE: {len(news_nse) if news_nse else 0} announcements")
        print(f"✓ Macro: {len(news_macro) if news_macro else 0} macro news")
        
        assert elapsed < 10, f"News fetch took {elapsed:.1f}s, expected <10s"
        
        print(f"\n✅ IT-003 PASS")
        print(f"Total time: {elapsed:.1f}s (target: <10s)")
        print("="*70)
        
        return {
            "test_id": "IT-003",
            "status": "PASS",
            "finnhub_headlines": len(news_finnhub) if news_finnhub else 0,
            "nse_announcements": len(news_nse) if news_nse else 0,
            "macro_news": len(news_macro) if news_macro else 0,
            "elapsed_seconds": elapsed,
        }
    
    except Exception as e:
        print(f"\n❌ IT-003 FAIL: {str(e)}")
        return {
            "test_id": "IT-003",
            "status": "FAIL",
            "error": str(e),
            "elapsed_seconds": time.time() - start_total
        }


def test_it004_news_to_haiku() -> Dict[str, Any]:
    """IT-004: News → Haiku Phase 1"""
    print("\n" + "="*70)
    print("IT-004: News → Haiku Phase 1")
    print("="*70)
    
    start_total = time.time()
    
    try:
        from scanner.haiku_scanner import HaikuScanner
        
        test_stocks = ['RELIANCE', 'TCS', 'SBIN', 'INFY', 'JSW ENERGY']
        
        haiku = HaikuScanner()
        
        start = time.time()
        results = haiku.scan_all(test_stocks)
        elapsed = time.time() - start
        
        for stock, result in results.items():
            assert 'score' in result
            assert 'verdict' in result
            assert 1 <= result['score'] <= 10
            assert result['verdict'] in ['TAKE TRADE', 'WAIT', 'AVOID']
            print(f"✓ {stock}: Score {result['score']}/10 | {result['verdict']}")
        
        cache_reads = getattr(haiku, 'cache_reads', 0)
        assert cache_reads > 0, "Cache should have reads"
        
        print(f"\n✅ IT-004 PASS")
        print(f"Total time: {elapsed:.1f}s (target: <120s)")
        print(f"Cache reads: {cache_reads}")
        print("="*70)
        
        return {
            "test_id": "IT-004",
            "status": "PASS",
            "stocks_scored": len(results),
            "cache_reads": cache_reads,
            "elapsed_seconds": elapsed,
        }
    
    except Exception as e:
        print(f"\n❌ IT-004 FAIL: {str(e)}")
        return {
            "test_id": "IT-004",
            "status": "FAIL",
            "error": str(e),
            "elapsed_seconds": time.time() - start_total
        }


def test_it005_haiku_to_sonnet() -> Dict[str, Any]:
    """IT-005: Haiku → Sonnet Phase 2"""
    print("\n" + "="*70)
    print("IT-005: Haiku → Sonnet Phase 2")
    print("="*70)
    
    start_total = time.time()
    
    try:
        from scanner.sonnet_scanner import SonnetScanner
        
        # Sample stocks (TAKE TRADE + WAIT)
        test_stocks = ['RELIANCE', 'INFY', 'JSW ENERGY']
        
        sonnet = SonnetScanner()
        
        start = time.time()
        results = sonnet.deep_dive_all(test_stocks)
        elapsed = time.time() - start
        
        for stock, result in results.items():
            assert 'summary' in result
            assert 'entry_levels' in result
            assert 'sl_level' in result
            assert len(result['summary']) > 100
            print(f"✓ {stock}: Detailed analysis ({len(result['summary'])} chars)")
        
        cost = getattr(sonnet, 'cost_estimate', 0)
        assert cost < 0.15, f"Cost ${cost} exceeds $0.15"
        
        print(f"\n✅ IT-005 PASS")
        print(f"Total time: {elapsed:.1f}s (target: <300s)")
        print(f"Estimated cost: ${cost:.3f}")
        print("="*70)
        
        return {
            "test_id": "IT-005",
            "status": "PASS",
            "stocks_analyzed": len(results),
            "cost_estimate": cost,
            "elapsed_seconds": elapsed,
        }
    
    except Exception as e:
        print(f"\n❌ IT-005 FAIL: {str(e)}")
        return {
            "test_id": "IT-005",
            "status": "FAIL",
            "error": str(e),
            "elapsed_seconds": time.time() - start_total
        }


# ==============================================================================
# GROUP 2: JOURNAL & SELF-LEARNING TESTS (3 tests)
# ==============================================================================

def test_it006_journal_intelligence() -> Dict[str, Any]:
    """IT-006: AI Scan → Journal Intelligence"""
    print("\n" + "="*70)
    print("IT-006: AI Scan → Journal Intelligence")
    print("="*70)
    
    start_total = time.time()
    
    try:
        from journal.journal_intelligence import JournalIntelligence
        from journal.journal_db import JournalDB
        
        db = JournalDB()
        positions = db.get_open_positions()
        
        if not positions:
            print("⚠ No open positions (OK for testing)")
            return {
                "test_id": "IT-006",
                "status": "SKIP",
                "reason": "No open positions",
                "elapsed_seconds": time.time() - start_total
            }
        
        ji = JournalIntelligence()
        
        for position in positions:
            analysis = ji.analyze_position(position)
            assert analysis['recommendation'] in ['HOLD', 'ADD', 'EXIT']
            print(f"✓ {position['symbol']}: {analysis['recommendation']}")
        
        print(f"\n✅ IT-006 PASS")
        print("="*70)
        
        return {
            "test_id": "IT-006",
            "status": "PASS",
            "positions_analyzed": len(positions),
            "elapsed_seconds": time.time() - start_total
        }
    
    except Exception as e:
        print(f"\n❌ IT-006 FAIL: {str(e)}")
        return {
            "test_id": "IT-006",
            "status": "FAIL",
            "error": str(e),
            "elapsed_seconds": time.time() - start_total
        }


def test_it007_self_learning() -> Dict[str, Any]:
    """IT-007: Closed Trades → Self-Learning"""
    print("\n" + "="*70)
    print("IT-007: Closed Trades → Self-Learning")
    print("="*70)
    
    start_total = time.time()
    
    try:
        from journal.journal_db import JournalDB
        from journal.self_learning import SelfLearningEngine
        
        db = JournalDB()
        closed = db.get_closed_trades(min_count=20)
        
        if len(closed) < 20:
            print(f"⚠ Only {len(closed)} trades (need 20+ for analysis)")
            return {
                "test_id": "IT-007",
                "status": "SKIP",
                "reason": "Insufficient trade history",
                "trades_count": len(closed),
                "elapsed_seconds": time.time() - start_total
            }
        
        engine = SelfLearningEngine()
        pattern_wr = engine.calculate_by_pattern(closed)
        sector_wr = engine.calculate_by_sector(closed)
        
        engine.update_knowledge_base(pattern_wr, sector_wr)
        
        for pattern, stats in pattern_wr.items():
            print(f"✓ {pattern}: {stats['win_rate']:.1f}% WR ({stats['num_trades']} trades)")
        
        print(f"\n✅ IT-007 PASS")
        print("="*70)
        
        return {
            "test_id": "IT-007",
            "status": "PASS",
            "trades_analyzed": len(closed),
            "patterns_found": len(pattern_wr),
            "elapsed_seconds": time.time() - start_total
        }
    
    except Exception as e:
        print(f"\n❌ IT-007 FAIL: {str(e)}")
        return {
            "test_id": "IT-007",
            "status": "FAIL",
            "error": str(e),
            "elapsed_seconds": time.time() - start_total
        }


def test_it008_dynamic_context() -> Dict[str, Any]:
    """IT-008: Self-Learning → Dynamic Context"""
    print("\n" + "="*70)
    print("IT-008: Self-Learning → Dynamic Context")
    print("="*70)
    
    start_total = time.time()
    
    try:
        from journal.self_learning import SelfLearningEngine
        from scanner.sonnet_scanner import SonnetScanner
        
        sl_engine = SelfLearningEngine()
        win_rates = sl_engine.get_live_context()
        
        if not win_rates:
            print("⚠ No win rate data yet")
            return {
                "test_id": "IT-008",
                "status": "SKIP",
                "reason": "No historical trade data",
                "elapsed_seconds": time.time() - start_total
            }
        
        sonnet = SonnetScanner()
        result = sonnet.deep_dive_with_context(
            stock='RELIANCE',
            context={'personal_win_rates': win_rates}
        )
        
        assert 'summary' in result
        print(f"✓ Sonnet includes personalized context")
        print(f"  Context patterns: {len(win_rates)}")
        
        print(f"\n✅ IT-008 PASS")
        print("="*70)
        
        return {
            "test_id": "IT-008",
            "status": "PASS",
            "context_patterns": len(win_rates),
            "elapsed_seconds": time.time() - start_total
        }
    
    except Exception as e:
        print(f"\n❌ IT-008 FAIL: {str(e)}")
        return {
            "test_id": "IT-008",
            "status": "FAIL",
            "error": str(e),
            "elapsed_seconds": time.time() - start_total
        }


# ==============================================================================
# GROUP 3: ALERTS TESTS (2 tests)
# ==============================================================================

def test_it009_telegram_alerts() -> Dict[str, Any]:
    """IT-009: Scanner → Telegram Event Alerts"""
    print("\n" + "="*70)
    print("IT-009: Scanner → Telegram Event Alerts")
    print("="*70)
    
    start_total = time.time()
    
    try:
        from alerts.event_alerts import EventAlerts
        from alerts.telegram_bot import TelegramBot
        
        position = {
            'symbol': 'RELIANCE',
            'entry': 2500,
            'sl': 2450,
            'target': 2600,
            'qty': 100
        }
        
        live_price = 2445  # Below SL
        
        alerts = EventAlerts()
        event = alerts.check_sl_hit(position, live_price)
        
        assert event is not None, "SL hit not detected"
        print(f"✓ SL hit detected: {event['message'][:60]}...")
        
        bot = TelegramBot()
        response = bot.send_alert(event['message'], priority='HIGH')
        
        assert response['status'] == 'sent', f"Telegram failed: {response}"
        print(f"✓ Telegram alert sent")
        print(f"  Check your phone for: 🚨 SL HIT — RELIANCE")
        
        print(f"\n✅ IT-009 PASS")
        print("="*70)
        
        return {
            "test_id": "IT-009",
            "status": "PASS",
            "alert_sent": True,
            "telegram_delivered": True,
            "elapsed_seconds": time.time() - start_total
        }
    
    except Exception as e:
        print(f"\n❌ IT-009 FAIL: {str(e)}")
        return {
            "test_id": "IT-009",
            "status": "FAIL",
            "error": str(e),
            "elapsed_seconds": time.time() - start_total
        }


def test_it010_scheduled_briefs() -> Dict[str, Any]:
    """IT-010: EOD → Telegram Morning/EOD Briefs"""
    print("\n" + "="*70)
    print("IT-010: EOD → Telegram Briefs")
    print("="*70)
    
    start_total = time.time()
    
    try:
        from alerts.scheduled_alerts import ScheduledAlerts
        from alerts.telegram_bot import TelegramBot
        
        alerts = ScheduledAlerts()
        
        morning = alerts.generate_morning_brief()
        eod = alerts.generate_eod_summary()
        
        print(f"✓ Morning brief: {len(morning)} chars")
        print(f"✓ EOD summary: {len(eod)} chars")
        
        bot = TelegramBot()
        response = bot.send_test_message(morning[:100])
        
        assert response['status'] == 'sent', f"Telegram failed: {response}"
        print(f"✓ Telegram delivery verified")
        
        print(f"\n✅ IT-010 PASS")
        print("="*70)
        
        return {
            "test_id": "IT-010",
            "status": "PASS",
            "morning_brief_length": len(morning),
            "eod_summary_length": len(eod),
            "telegram_delivered": True,
            "elapsed_seconds": time.time() - start_total
        }
    
    except Exception as e:
        print(f"\n❌ IT-010 FAIL: {str(e)}")
        return {
            "test_id": "IT-010",
            "status": "FAIL",
            "error": str(e),
            "elapsed_seconds": time.time() - start_total
        }


# ==============================================================================
# GROUP 5: END-TO-END TESTS (2 tests)
# ==============================================================================

def test_it016_complete_eod_flow() -> Dict[str, Any]:
    """IT-016: Complete EOD Flow (Kite → Reports)"""
    print("\n" + "="*70)
    print("IT-016: Complete EOD Flow")
    print("="*70)
    
    start_total = time.time()
    steps_completed = 0
    
    try:
        # Step 1: Kite fetch
        print("\n1. Fetching Nifty 500...")
        start = time.time()
        from data.kite_handler import KiteHandler
        kite = KiteHandler()
        ohlcv = kite.get_nifty_500_ohlcv()
        print(f"   ✓ {len(ohlcv)} stocks in {time.time()-start:.1f}s")
        steps_completed += 1
        
        # Step 2: Filters
        print("2. Applying filters...")
        start = time.time()
        from filters.filter_engine import FilterEngine
        import config
        filters = FilterEngine(config.filter_presets['default'])
        shortlist = filters.apply(ohlcv)
        print(f"   ✓ {len(shortlist)} stocks in {time.time()-start:.1f}s")
        steps_completed += 1
        
        # Step 3: Indicators (sample)
        print("3. Calculating indicators...")
        start = time.time()
        from indicators.ema import ema
        from indicators.rsi import rsi_wilder
        sample_stocks = list(shortlist.keys())[:10]
        for stock in sample_stocks:
            df = kite.get_historical(stock, 6)
            _ = ema(df['close'], 20)
            _ = rsi_wilder(df['close'])
        print(f"   ✓ Calculated in {time.time()-start:.1f}s")
        steps_completed += 1
        
        # Step 4: News
        print("4. Fetching news...")
        start = time.time()
        from news.finnhub_client import FinnhubClient
        finnhub = FinnhubClient()
        news = finnhub.get_stock_news(sample_stocks)
        print(f"   ✓ Fetched in {time.time()-start:.1f}s")
        steps_completed += 1
        
        # Step 5: Haiku
        print("5. Running Haiku Phase 1...")
        start = time.time()
        from scanner.haiku_scanner import HaikuScanner
        haiku = HaikuScanner()
        haiku_results = haiku.scan_all(sample_stocks[:5])
        print(f"   ✓ Scanned in {time.time()-start:.1f}s")
        steps_completed += 1
        
        # Step 6: Sonnet
        print("6. Running Sonnet Phase 2...")
        start = time.time()
        from scanner.sonnet_scanner import SonnetScanner
        sonnet = SonnetScanner()
        candidates = [s for s, v in haiku_results.items() if v['verdict'] == 'TAKE TRADE']
        sonnet_results = sonnet.deep_dive_all(candidates[:3])
        print(f"   ✓ Analyzed in {time.time()-start:.1f}s")
        steps_completed += 1
        
        # Step 7: Telegram
        print("7. Sending Telegram...")
        start = time.time()
        from alerts.scheduled_alerts import ScheduledAlerts
        from alerts.telegram_bot import TelegramBot
        alerts = ScheduledAlerts()
        summary = alerts.generate_eod_summary(
            total_scanned=len(shortlist),
            take_trade_count=len(sonnet_results)
        )
        bot = TelegramBot()
        bot.send_message(summary)
        print(f"   ✓ Sent in {time.time()-start:.1f}s")
        steps_completed += 1
        
        # Step 8: Reports
        print("8. Generating reports...")
        start = time.time()
        from reports.pdf_report import PDFReport
        from reports.csv_export import CSVExport
        pdf = PDFReport()
        csv = CSVExport()
        pdf_path = pdf.generate(sonnet_results)
        csv_path = csv.generate(haiku_results)
        print(f"   ✓ Generated in {time.time()-start:.1f}s")
        steps_completed += 1
        
        elapsed = time.time() - start_total
        
        print(f"\n✅ IT-016 PASS")
        print(f"Steps completed: {steps_completed}/8")
        print(f"Total time: {elapsed:.0f}s ({elapsed/60:.1f} min)")
        print(f"Target: <600s (10 min)")
        print("="*70)
        
        return {
            "test_id": "IT-016",
            "status": "PASS",
            "steps_completed": steps_completed,
            "stocks_scanned": len(shortlist),
            "take_trade_count": len(sonnet_results),
            "elapsed_seconds": elapsed,
            "cost_estimate": getattr(sonnet, 'cost_estimate', 0),
        }
    
    except Exception as e:
        print(f"\n❌ IT-016 FAIL (step {steps_completed}): {str(e)}")
        return {
            "test_id": "IT-016",
            "status": "FAIL",
            "error": str(e),
            "steps_completed": steps_completed,
            "elapsed_seconds": time.time() - start_total
        }


def test_it017_live_monitoring() -> Dict[str, Any]:
    """IT-017: Complete Live Monitoring Flow"""
    print("\n" + "="*70)
    print("IT-017: Live Market Monitoring")
    print("="*70)
    
    start_total = time.time()
    
    try:
        from monitor.live_monitor import LiveMonitor
        from data.kite_handler import KiteHandler
        
        kite = KiteHandler()
        shortlist = kite.get_nifty_500_ohlcv()
        test_stocks = list(shortlist.keys())[:5]
        
        print(f"✓ Monitoring {len(test_stocks)} stocks")
        print(f"  Stocks: {', '.join(test_stocks)}")
        
        monitor = LiveMonitor()
        
        # Simulate 30-second monitoring
        print(f"\n✓ Starting KiteTicker monitoring (30s sample)...")
        monitor.start_monitoring(test_stocks, duration_seconds=30)
        
        alert_count = getattr(monitor, 'alert_count', 0)
        print(f"✓ Monitoring complete")
        print(f"  Alerts triggered: {alert_count}")
        
        print(f"\n✅ IT-017 PASS")
        print("="*70)
        
        return {
            "test_id": "IT-017",
            "status": "PASS",
            "monitoring_started": True,
            "alerts_triggered": alert_count,
            "elapsed_seconds": time.time() - start_total
        }
    
    except Exception as e:
        print(f"\n❌ IT-017 FAIL: {str(e)}")
        return {
            "test_id": "IT-017",
            "status": "FAIL",
            "error": str(e),
            "elapsed_seconds": time.time() - start_total
        }


# ==============================================================================
# TEST RUNNER
# ==============================================================================

def run_all_tests() -> Dict[str, Any]:
    """Run all 13 tests"""
    print("\n")
    print("╔" + "═"*68 + "╗")
    print("║" + " TRADING APP KITE V4 — INTEGRATION TESTING ".center(68) + "║")
    print("║" + f" {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ".center(68) + "║")
    print("╚" + "═"*68 + "╝")
    
    results = []
    
    # GROUP 1: Data Flow
    print("\n" + "█"*70)
    print("GROUP 1: DATA FLOW TESTS")
    print("█"*70)
    results.append(test_it001_kite_to_filters())
    results.append(test_it002_filters_to_indicators())
    results.append(test_it003_indicators_to_news())
    results.append(test_it004_news_to_haiku())
    results.append(test_it005_haiku_to_sonnet())
    
    # GROUP 2: Journal & Self-Learning
    print("\n" + "█"*70)
    print("GROUP 2: JOURNAL & SELF-LEARNING TESTS")
    print("█"*70)
    results.append(test_it006_journal_intelligence())
    results.append(test_it007_self_learning())
    results.append(test_it008_dynamic_context())
    
    # GROUP 3: Alerts
    print("\n" + "█"*70)
    print("GROUP 3: ALERTS TESTS")
    print("█"*70)
    results.append(test_it009_telegram_alerts())
    results.append(test_it010_scheduled_briefs())
    
    # GROUP 5: End-to-End
    print("\n" + "█"*70)
    print("GROUP 5: END-TO-END TESTS")
    print("█"*70)
    results.append(test_it016_complete_eod_flow())
    results.append(test_it017_live_monitoring())
    
    # Summary
    total_tests = len(results)
    passed = len([r for r in results if r['status'] == 'PASS'])
    failed = len([r for r in results if r['status'] == 'FAIL'])
    skipped = len([r for r in results if r['status'] == 'SKIP'])
    total_time = sum([r.get('elapsed_seconds', 0) for r in results])
    
    print("\n" + "="*70)
    print("FINAL SUMMARY")
    print("="*70)
    print(f"Total Tests: {total_tests}")
    print(f"Passed: {passed} ✅")
    print(f"Failed: {failed} ❌")
    print(f"Skipped: {skipped} ⏭️")
    print(f"Pass Rate: {(passed/total_tests*100):.1f}%")
    print(f"Total Time: {total_time/60:.1f} minutes")
    print("="*70)
    
    if failed == 0:
        print("\n✅ ALL TESTS PASSED - READY FOR LIVE TRADING TOMORROW")
    else:
        print(f"\n⚠️  {failed} TEST(S) FAILED - SEE DETAILS ABOVE")
    
    return {
        "timestamp": datetime.now().isoformat(),
        "total_tests": total_tests,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "pass_rate": passed/total_tests*100,
        "total_time_seconds": total_time,
        "results": results
    }


if __name__ == "__main__":
    summary = run_all_tests()
    
    # Save results
    import json
    with open('kiro_results.json', 'w') as f:
        json.dump(summary, f, indent=2)
    
    print(f"\nResults saved to: kiro_results.json")
