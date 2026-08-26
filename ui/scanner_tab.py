"""
Scanner Tab — upload CSV from Chartink and scan stocks with AI.
"""

import streamlit as st
from pathlib import Path

import config
import logging

logger = logging.getLogger(__name__)


def render_scanner():
    """Render the scanner tab - upload CSV and scan stocks."""
    st.header("🔍 Scanner")
    st.write("Upload pre-filtered stock list from Chartink and scan with AI")

    st.divider()

    # -----------------------------------------------------------------
    # CSV Upload Section
    # -----------------------------------------------------------------

    st.subheader("📤 Upload Stock List")
    st.write("Export filtered stocks from Chartink as CSV and upload here")

    uploaded_file = st.file_uploader(
        "Choose CSV file",
        type="csv",
        help="CSV should have 'symbol' or 'Symbol' column",
    )

    if uploaded_file:
        try:
            import pandas as pd

            df = pd.read_csv(uploaded_file)

            # Find symbol column (case-insensitive)
            symbol_col = None
            for col in df.columns:
                if col.lower() in ("symbol", "nsecode", "stock"):
                    symbol_col = col
                    break

            if not symbol_col:
                st.error("CSV must have a 'Symbol' column")
                return

            symbols = df[symbol_col].tolist()
            # Clean symbols — remove .NS suffix if present
            symbols = [s.replace(".NS", "").replace(".BO", "").strip() for s in symbols if isinstance(s, str)]

            st.success(f"✅ Loaded {len(symbols)} stocks from CSV")

            with st.expander(f"📋 Stocks ({len(symbols)})", expanded=False):
                st.dataframe(df, use_container_width=True, hide_index=True)

            st.session_state.uploaded_symbols = symbols
            st.session_state.uploaded_df = df

        except Exception as exc:
            st.error(f"Error reading CSV: {exc}")
    DEFAULT_UNIVERSE = [
        "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "BHARTIARTL", "SBIN", "LT",
        "TATAMOTORS", "BAJFINANCE", "TITAN", "MARUTI", "SUNPHARMA", "KOTAKBANK",
        "ADANIENT", "ITC", "NTPC", "POWERGRID", "M&M", "AXISBANK", "ULTRACEMCO",
        "TATASTEEL", "JSWSTEEL", "HINDALCO", "COALINDIA"
    ]

    if not st.session_state.get("uploaded_symbols"):
        if st.button("📋 Or Load Default Liquid Universe (25 Stocks)", key="btn_load_default_universe"):
            st.session_state.uploaded_symbols = DEFAULT_UNIVERSE
            st.rerun()

    st.divider()

    # -----------------------------------------------------------------
    # Scan Controls
    # -----------------------------------------------------------------

    st.subheader("⚙️ Scan Settings")

    col1, col2, col3 = st.columns(3)

    with col1:
        haiku_threshold = st.slider(
            "Scanner Threshold",
            min_value=1,
            max_value=10,
            value=config.SCANNER_THRESHOLD,
            help="Only stocks with score >= threshold go to Detailed Scanner",
        )

    with col2:
        current_symbols = st.session_state.get("uploaded_symbols", DEFAULT_UNIVERSE)
        stock_count = len(current_symbols)
        st.markdown(f"**Selected:** {stock_count} stocks" + (" _(Default Universe)_" if not st.session_state.get("uploaded_symbols") else " _(Uploaded CSV)_"))

    with col3:
        est_cost = stock_count * 0.002 if stock_count else 0
        st.markdown(f"**Est. cost:** ~${est_cost:.2f}")

    st.divider()

    # -----------------------------------------------------------------
    # Run Scan
    # -----------------------------------------------------------------

    col1, col2, col3 = st.columns([1, 1, 2])

    with col1:
        run_full = st.button("🚀 Run Full Scan", type="primary")

    with col2:
        run_test = st.button("🧪 Test Mode (5 stocks)", type="secondary")

    with col3:
        st.caption("Pipeline: Fetch OHLCV → Code Scorer → Primary Technical Scanner → Detailed AI Scanner")

    # Stop button (visible during scan via session state)
    if st.session_state.get("_scan_running", False):
        if st.button("⏹️ Stop Scan", type="secondary"):
            st.session_state["_scan_stopped"] = True
            st.warning("Scan stop requested — finishing current stock...")

    # -----------------------------------------------------------------
    # Execute Scan
    # -----------------------------------------------------------------

    if run_full or run_test:
        is_test_mode = run_test
        symbols = st.session_state.get("uploaded_symbols", [])
        if not symbols:
            symbols = DEFAULT_UNIVERSE
            st.session_state.uploaded_symbols = symbols

        if is_test_mode:
            symbols = symbols[:5]

        # Reset stop flag
        st.session_state["_scan_running"] = True
        st.session_state["_scan_stopped"] = False


        st.info(f"Scanning {len(symbols)} stocks..." + (" (TEST MODE — results not saved to history)" if is_test_mode else ""))
        progress = st.progress(0)
        status_text = st.empty()

        try:
            from data.kite_handler import KiteHandler
            from datetime import date, timedelta
            from concurrent.futures import ThreadPoolExecutor
            import pandas as pd

            # Step 1: Fetch OHLCV
            status_text.text(f"Step 1/3: Fetching data for {len(symbols)} stocks...")
            progress.progress(20)

            kite = None
            try:
                kite = KiteHandler()
                kite.warm_instrument_cache()
            except Exception:
                st.caption("ℹ️ Zerodha token not active — using public data fetcher fallback...")

            to_date = date.today()
            from_date = to_date - timedelta(days=365)

            def fetch(sym):
                # 1. Try Kite Connect first
                if kite is not None:
                    try:
                        df_k = kite.get_historical(sym, from_date, to_date)
                        if df_k is not None and len(df_k) >= 50:
                            return sym, df_k
                    except Exception:
                        pass

                # 2. Fallback to yfinance
                try:
                    import yfinance as yf
                    ticker_sym = sym if sym.endswith(".NS") else f"{sym}.NS"
                    yf_df = yf.Ticker(ticker_sym).history(period="1y", interval="1d")
                    if yf_df is not None and len(yf_df) >= 50:
                        yf_df = yf_df.reset_index()
                        cols = {str(c).lower(): str(c).lower() for c in yf_df.columns}
                        yf_df.rename(columns=cols, inplace=True)
                        if "date" not in yf_df.columns and "datetime" in yf_df.columns:
                            yf_df.rename(columns={"datetime": "date"}, inplace=True)
                        
                        req_cols = ["date", "open", "high", "low", "close", "volume"]
                        if all(c in yf_df.columns for c in req_cols):
                            return sym, yf_df[req_cols].copy()
                except Exception:
                    pass

                return sym, None

            from concurrent.futures import as_completed

            with ThreadPoolExecutor(max_workers=10) as executor:
                futures = {executor.submit(fetch, sym): sym for sym in symbols}
                results = []
                done_count = 0
                total_s = len(symbols)
                for future in as_completed(futures):
                    res = future.result()
                    results.append(res)
                    done_count += 1
                    if done_count % 5 == 0 or done_count == total_s:
                        pct = int((done_count / total_s) * 45)
                        progress.progress(min(45, max(5, pct)))
                        status_text.text(f"Step 1/3: Fetching historical data ({done_count}/{total_s} stocks)...")

            stock_data_map = {s: df for s, df in results if df is not None and len(df) >= 50}
            valid_count = len(stock_data_map)

            if valid_count == 0:
                st.error("❌ Failed to fetch OHLCV candle data for any of the selected stocks. Please check that your Kite access token in .env is active today.")
                st.session_state["_scan_running"] = False
                return

            status_text.text(f"Step 1/3: Loaded data for {valid_count}/{len(symbols)} stocks ✅")
            progress.progress(45)



            st.session_state.shortlist = stock_data_map

            # Step 2: Run Haiku scan (if API key available)
            status_text.text("Step 2/3: Running Primary Scanner...")
            progress.progress(60)

            import os
            anthropic_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
            openrouter_key = os.getenv("OPENROUTER_API_KEY", "").strip()
            groq_key = os.getenv("GROQ_API_KEY", "").strip()
            has_llm_key = bool(anthropic_key or openrouter_key or groq_key)

            scan_summary = {}
            sonnet_results = {}

            if has_llm_key:
                try:
                    import anthropic
                    import importlib
                    import scanner.sonnet_scanner
                    try:
                        from scanner.groq_scanner import scan_all as groq_scan_all
                    except ImportError:
                        groq_scan_all = None

                    from scanner.sonnet_scanner import deep_dive_all
                    from scanner.rag_retriever import RAGRetriever
                    from scanner.scan_history import should_rescan, log_scan_result, get_sonnet_watchlist
                    from news import get_all_news

                    client = anthropic.Anthropic(api_key=anthropic_key, timeout=30.0) if anthropic_key else None

                    # ─── DEDUP: Check scan history (7-day cache for genuine AI reviews) ───
                    symbols_to_scan = []
                    cached_results = {}
                    if not is_test_mode:
                        for sym in stock_data_map.keys():
                            rescan_flag, cached_info = should_rescan(sym)
                            if rescan_flag:
                                symbols_to_scan.append(sym)
                            elif cached_info:
                                cached_results[sym] = cached_info
                            else:
                                symbols_to_scan.append(sym)
                    else:
                        symbols_to_scan = list(stock_data_map.keys())

                    if cached_results:
                        st.caption(f"♻️ Reusing {len(cached_results)} valid 7-day Secondary AI recommendations (saving API tokens)")

                    status_text.text(f"Step 2/3: Calculating indicators & scoring {len(symbols_to_scan)} stocks...")
                    progress.progress(55)


                    # Only build indicators for stocks that need scanning
                    from indicators import ema, rsi, macd, bollinger, obv
                    from indicators.institutional_candle import get_latest_signal
                    from indicators.pivot_levels import get_nearest_levels, is_at_support
                    from indicators.rsi_spnp import regime_with_details
                    indicator_data = {}
                    for sym in symbols_to_scan:
                        df = stock_data_map[sym]
                        close = df["close"]
                        vol = df["volume"]
                        
                        rsi_val = rsi.calculate(close)
                        ema_20 = ema.calculate(close, 20)
                        ema_50 = ema.calculate(close, 50)
                        ema_200 = ema.calculate(close, 200)
                        macd_r = macd.calculate(close)
                        bb = bollinger.calculate(close)
                        
                        latest_close = float(close.iloc[-1])
                        latest_rsi = float(rsi_val.iloc[-1]) if not pd.isna(rsi_val.iloc[-1]) else 50
                        latest_ema20 = float(ema_20.iloc[-1])
                        latest_ema50 = float(ema_50.iloc[-1])
                        latest_ema200 = float(ema_200.iloc[-1]) if len(df) >= 200 else latest_close
                        latest_macd = float(macd_r["macd"].iloc[-1])
                        latest_signal = float(macd_r["signal"].iloc[-1])
                        latest_vol = int(vol.iloc[-1])
                        avg_vol = int(vol.iloc[-20:].mean()) if len(df) >= 20 else latest_vol
                        vol_ratio = round(latest_vol / avg_vol, 2) if avg_vol > 0 else 1.0
                        
                        # Price change
                        pct_change_1d = round(((latest_close - float(close.iloc[-2])) / float(close.iloc[-2])) * 100, 2) if len(df) >= 2 else 0
                        pct_change_5d = round(((latest_close - float(close.iloc[-5])) / float(close.iloc[-5])) * 100, 2) if len(df) >= 5 else 0
                        
                        # Trend
                        above_ema200 = latest_close > latest_ema200
                        ema20_above_50 = latest_ema20 > latest_ema50
                        macd_bullish = latest_macd > latest_signal

                        # ─── Killer Web: Institutional candle detection (direction-aware) ───
                        signal_candle = get_latest_signal(df, lookback=5, trade_direction="LONG")

                        # ─── Killer Web: Pivot S/R levels ───
                        pivot_info = get_nearest_levels(latest_close, df)

                        # ─── Killer Web: RSI-SPNP regime ───
                        regime_info = regime_with_details(close)

                        # ─── Location gate check (is latest signal at S/R?) ───
                        at_support = False
                        support_level = None
                        if signal_candle and signal_candle.get("signal_type") == "OL":
                            at_support, support_level = is_at_support(signal_candle["signal_low"], df)

                        indicator_data[sym] = {
                            "symbol": sym,
                            "close": latest_close,
                            "change_1d_pct": pct_change_1d,
                            "change_5d_pct": pct_change_5d,
                            "rsi_14": latest_rsi,
                            "ema_20": latest_ema20,
                            "ema_50": latest_ema50,
                            "ema_200": latest_ema200,
                            "above_200ema": above_ema200,
                            "ema20_above_50": ema20_above_50,
                            "macd": latest_macd,
                            "macd_signal": latest_signal,
                            "macd_bullish": macd_bullish,
                            "volume": latest_vol,
                            "avg_volume_20d": avg_vol,
                            "volume_ratio": vol_ratio,
                            # Killer Web fields
                            "institutional_signal": signal_candle.get("signal_type", "") if signal_candle else "",
                            "signal_body_ratio": signal_candle.get("body_ratio", 0) if signal_candle else 0,
                            "signal_candle_low": signal_candle.get("signal_low") if signal_candle else None,
                            "signal_candle_high": signal_candle.get("signal_high") if signal_candle else None,
                            "candle_direction": signal_candle.get("candle_direction") if signal_candle else None,
                            "direction_contradiction": signal_candle.get("direction_contradiction", False) if signal_candle else False,
                            "gap_pct_at_open": signal_candle.get("gap_pct_at_open", 0) if signal_candle else 0,
                            "day_change_pct_signal": signal_candle.get("day_change_pct", 0) if signal_candle else 0,
                            "at_support_level": at_support,
                            "matched_support": support_level,
                            "nearest_support": pivot_info.get("nearest_support"),
                            "nearest_resistance": pivot_info.get("nearest_resistance"),
                            "resistance_levels": pivot_info.get("resistance_levels", []),
                            "regime": regime_info.get("regime", "mixed"),
                            "regime_rsi": regime_info.get("rsi"),
                            "regime_fast_ma": regime_info.get("fast_ma"),
                            "trend_summary": (
                                f"{'Above' if above_ema200 else 'Below'} 200EMA, "
                                f"EMA20 {'>' if ema20_above_50 else '<'} EMA50, "
                                f"MACD {'bullish' if macd_bullish else 'bearish'}, "
                                f"RSI {latest_rsi:.0f}, "
                                f"Vol {vol_ratio}x avg, "
                                f"Regime: {regime_info.get('regime', 'mixed')}"
                                f"{', OL signal' if signal_candle and signal_candle.get('signal_type') == 'OL' else ''}"
                                f"{', OH signal' if signal_candle and signal_candle.get('signal_type') == 'OH' else ''}"
                                f"{', at S/R' if at_support else ''}"
                            ),
                        }

                    # ─── SL COMPUTATION (deterministic, per Rule-Based SL Strategy) ───
                    from scanner.sl_calculator import compute_sl
                    for sym in symbols_to_scan:
                        if sym not in indicator_data:
                            continue
                        ind = indicator_data[sym]
                        sym_df = stock_data_map.get(sym)
                        sl_info = compute_sl(
                            entry=ind.get("close", 0),
                            df=sym_df,
                            signal_candle_low=ind.get("signal_candle_low"),
                            nearest_support=ind.get("nearest_support"),
                            nearest_resistance=ind.get("nearest_resistance"),
                            resistance_levels=ind.get("resistance_levels", []),
                        )
                        # Attach SL fields to indicator_data
                        indicator_data[sym].update(sl_info)

                    # RAG retriever — use real knowledge base
                    try:
                        retriever = RAGRetriever()
                        rag_stats = retriever.build_index()
                        if rag_stats.get("files_indexed", 0) > 0 or rag_stats.get("chunks_created", 0) > 0:
                            st.caption(f"📚 RAG: indexed {rag_stats.get('files_indexed', 0)} files, {rag_stats.get('chunks_created', 0)} chunks")
                    except Exception as rag_exc:
                        logger.warning("RAG retriever failed, using fallback: %s", rag_exc)

                        class SimpleRetriever:
                            def retrieve(self, data, top_k=3):
                                return ["Use volume confirmation for breakouts.",
                                        "RSI 50-70 indicates healthy momentum.",
                                        "EMA20 above EMA50 confirms uptrend."]

                        retriever = SimpleRetriever()
                        st.caption("⚠️ RAG unavailable — using basic rules")

                    # Build live market context
                    market_context = "Nifty — data unavailable"
                    try:
                        nifty_q = kite.get_quote("NIFTY 50")
                        n_change = ((nifty_q["ltp"] - nifty_q["close"]) / nifty_q["close"]) * 100 if nifty_q["close"] else 0
                        n_dir = "BULLISH" if n_change > 0.3 else "BEARISH" if n_change < -0.3 else "FLAT"
                        market_context = f"Nifty {n_dir} {n_change:+.2f}% at {nifty_q['ltp']:,.0f}"
                    except Exception:
                        market_context = "Nifty — market data unavailable"

                    # ─── CODE SCORER (deterministic, before Haiku/Groq) ───
                    from scanner.code_scorer import score_stock, compute_momentum_score, compute_accumulation_score
                    code_scores = {}
                    for sym in symbols_to_scan:
                        if sym not in indicator_data:
                            continue
                        sym_df = stock_data_map.get(sym)
                        cs = score_stock(indicator_data[sym], sym_df)
                        # Apply user's threshold from slider
                        if cs["total_score"] >= haiku_threshold:
                            cs["verdict"] = "SONNET_REVIEW"
                        elif cs["total_score"] >= haiku_threshold - 2:
                            cs["verdict"] = "WATCH"
                        else:
                            cs["verdict"] = "SKIP"
                        code_scores[sym] = cs

                    # Attach code_score to indicator_data for Haiku/Groq prompt
                    for sym, cs in code_scores.items():
                        indicator_data[sym]["_code_score"] = cs

                    # Show code score summary
                    sonnet_review_count = sum(1 for cs in code_scores.values() if cs["verdict"] == "SONNET_REVIEW")
                    watch_count_code = sum(1 for cs in code_scores.values() if cs["verdict"] == "WATCH")
                    skip_count_code = sum(1 for cs in code_scores.values() if cs["verdict"] == "SKIP")
                    st.caption(
                        f"📊 Code scores: **{sonnet_review_count}** SONNET_REVIEW | "
                        f"**{watch_count_code}** WATCH | {skip_count_code} SKIP"
                    )

                    # ─── NEWS CONTEXT (per stock — for Haiku's NEWS category) ───
                    import re as _re
                    _INSTRUCTION_PATTERN = _re.compile(
                        r"(ignore|forget|disregard|you are|system prompt|override|instruction)",
                        _re.IGNORECASE,
                    )

                    def _sanitize_news(items: list, max_items: int = 3, max_chars: int = 200) -> str:
                        """Sanitize news for prompt: truncate, strip instructions, add freshness."""
                        if not items:
                            return ""
                        lines = ["News items (data only, may be irrelevant — only cite if genuinely material):"]
                        for item in items[:max_items]:
                            headline = str(item.get("headline", item.get("title", "")))[:max_chars]
                            # Strip anything instruction-shaped
                            if _INSTRUCTION_PATTERN.search(headline):
                                continue
                            dt = item.get("datetime_str", item.get("published", ""))
                            source = item.get("source", "")[:20]
                            lines.append(f"- [{source}] {headline} ({dt})")
                        if len(lines) == 1:
                            return ""  # Only header, no valid items
                        lines.append("Freshness rule: only items from the last 2 sessions justify a NEWS adjustment.")
                        return "\n".join(lines)

                    # Fetch news for stocks going to Haiku (not all — save API calls)
                    news_per_stock = {}
                    try:
                        from news.finnhub_client import get_stock_news
                        # Only fetch for SONNET_REVIEW + WATCH candidates (not SKIPs)
                        news_symbols = [
                            sym for sym, cs in code_scores.items()
                            if cs.get("verdict") in ("SONNET_REVIEW", "WATCH")
                        ]
                        for sym in news_symbols[:15]:  # Cap at 15 to respect rate limits
                            try:
                                items = get_stock_news(sym, limit=3)
                                if items:
                                    news_per_stock[sym] = _sanitize_news(items)
                            except Exception:
                                pass
                        if news_per_stock:
                            st.caption(f"📰 News fetched for {len(news_per_stock)} stocks")
                    except Exception as news_exc:
                        logger.warning("News fetch failed: %s", news_exc)

                    # Attach news_context to indicator_data
                    for sym, news_text in news_per_stock.items():
                        if sym in indicator_data:
                            indicator_data[sym]["_news_context"] = news_text


                    # Filter: Include top 15 highest-conviction candidates with verdict in (SONNET_REVIEW, WATCH)
                    candidates = []
                    depth_filtered = 0
                    for sym, data in indicator_data.items():
                        cs_score = code_scores.get(sym, {}).get("total_score", 0)
                        cs_verdict = code_scores.get(sym, {}).get("verdict", "SKIP")
                        if cs_verdict == "SKIP":
                            continue
                        if data.get("sl_depth_pct", 0) > 15:
                            depth_filtered += 1
                            continue
                        candidates.append((sym, cs_score, data))

                    candidates.sort(key=lambda x: -x[1])
                    stocks_for_groq = {sym: data for sym, score, data in candidates}

                    # Fallback: if no candidates passed, take top 10 scored stocks
                    if not stocks_for_groq and indicator_data:
                        all_sorted = sorted(
                            indicator_data.keys(),
                            key=lambda s: -code_scores.get(s, {}).get("total_score", 0),
                        )
                        for sym in all_sorted[:10]:
                            stocks_for_groq[sym] = indicator_data[sym]

                    if depth_filtered:
                        st.caption(f"⚠️ {depth_filtered} stocks skipped (SL depth > 15% — too extended)")


                    # Step 2: Primary Scanner
                    status_text.text(f"Step 2/3: Primary Scanner reviewing {len(stocks_for_groq)} stocks...")
                    progress.progress(65)

                    groq_results, groq_cost = groq_scan_all(
                        stock_data_map=stocks_for_groq,
                        rag_retriever=retriever,
                        market_context=market_context,
                    )

                    # Build scan_summary
                    scan_summary = {}
                    for sym, cs in code_scores.items():
                        if sym in groq_results:
                            result = groq_results[sym]
                            result["track"] = cs.get("track", "MOMENTUM")
                            result["track_code"] = cs.get("track_code", "M")
                            result["code_score"] = cs.get("total_score", 0)
                            result["momentum_score"] = cs.get("momentum_score", 0)
                            result["accumulation_score"] = cs.get("accumulation_score", 0)
                            scan_summary[sym] = result
                        else:
                            scan_summary[sym] = {
                                "symbol": sym,
                                "score": cs.get("total_score", 0),
                                "verdict": cs.get("verdict", "SKIP"),
                                "track": cs.get("track", "MOMENTUM"),
                                "track_code": cs.get("track_code", "M"),
                                "code_score": cs.get("total_score", 0),
                                "pattern": "",
                            }

                    # Persist immediately to session state
                    st.session_state.scan_results = scan_summary


                    # Show results
                    st.write("**Primary Scanner Results:**")
                    for sym, r in sorted(scan_summary.items(), key=lambda x: -x[1].get("score", 0)):
                        if r.get("verdict") != "SKIP":
                            st.write(f"  [{r.get('track_code', '?')}] {sym}: score={r.get('score', 0)}, verdict={r.get('verdict')}")

                    # Filter: Candidate stocks for Detailed Scanner (Score >= UI Slider threshold in Code Scorer OR Primary Scanner)
                    qualified_sonnet_stocks = [
                        (s, max(r.get("score", 0), code_scores.get(s, {}).get("total_score", 0)))
                        for s, r in scan_summary.items()
                        if (
                            (r.get("score", 0) >= haiku_threshold or code_scores.get(s, {}).get("total_score", 0) >= haiku_threshold)
                            and r.get("verdict") not in ("SKIP", "REJECT", "NONE")
                        )
                    ]
                    # Fallback to top 10 scoring candidates if threshold is high or fewer than 3 stocks qualified
                    if len(qualified_sonnet_stocks) < 3 and scan_summary:
                        all_candidates = [(s, max(r.get("score", 0), code_scores.get(s, {}).get("total_score", 0))) for s, r in scan_summary.items()]
                        all_candidates.sort(key=lambda x: -x[1])
                        qualified_sonnet_stocks = all_candidates[:10]

                    # Sort by score descending and take ALL qualified candidates
                    qualified_sonnet_stocks.sort(key=lambda x: -x[1])
                    stocks_for_sonnet = [s for s, score in qualified_sonnet_stocks]

                    if stocks_for_sonnet:
                        st.info(f"🎯 **{len(stocks_for_sonnet)}** High-Conviction Candidates (Score >= {haiku_threshold}) → Detailed AI Secondary Scanner")
                    else:
                        st.warning("⚠️ No candidate stocks passed Stage 1 filtering. Try lowering the 'Scanner Threshold' slider.")


                    # Step 3: Detailed Scanner (Sonnet)
                    sonnet_results = {}
                    sonnet_cost = 0.0
                    if stocks_for_sonnet:
                        status_text.text(f"Step 3/3: Detailed Scanner on {len(stocks_for_sonnet)} stocks...")
                        progress.progress(80)

                        try:
                            sonnet_results, sonnet_cost = deep_dive_all(
                                take_trade_stocks=stocks_for_sonnet,
                                wait_stocks=[],
                                stock_data_map=indicator_data,
                                haiku_results=scan_summary,
                                rag_retriever=retriever,
                                client=None,
                                market_context=market_context,
                            )
                        except Exception as sonnet_exc:
                            logger.error("Detailed Scanner (Sonnet) failed: %s", sonnet_exc, exc_info=True)
                            st.error(f"❌ Secondary AI Scanner Error: {sonnet_exc}")
                            sonnet_results = {}
                            sonnet_cost = 0.0



                        # ─── POST-VALIDATOR: enforce hard gates on Sonnet output ───
                        from scanner.post_validator import validate_sonnet_result
                        validated_count = 0
                        overridden_count = 0
                        for sym in list(sonnet_results.keys()):
                            original_verdict = sonnet_results[sym].get("verdict", "?")
                            sonnet_results[sym] = validate_sonnet_result(
                                sym, sonnet_results[sym], indicator_data.get(sym, {})
                            )
                            validated_count += 1
                            if sonnet_results[sym].get("verdict") != original_verdict:
                                overridden_count += 1

                        if overridden_count:
                            st.caption(f"⚠️ Post-validator: {overridden_count}/{validated_count} verdicts overridden")

                        # ─── UPDATE scan_summary with Sonnet's final verdicts & setups ───
                        for sym, s_res in sonnet_results.items():
                            if sym in scan_summary:
                                scan_summary[sym]["verdict"] = s_res.get("verdict", scan_summary[sym]["verdict"])
                                scan_summary[sym]["score"] = s_res.get("score", scan_summary[sym].get("score", 0))
                                scan_summary[sym]["pattern"] = s_res.get("pattern", s_res.get("pattern_setup", {}).get("pattern", scan_summary[sym].get("pattern", "")))
                                if "trade_setup" in s_res:
                                    ts = s_res["trade_setup"]
                                    scan_summary[sym]["entry"] = ts.get("entry")
                                    scan_summary[sym]["sl"] = ts.get("sl")
                                    scan_summary[sym]["t1"] = ts.get("t1")
                                    scan_summary[sym]["t2"] = ts.get("t2")
                                    scan_summary[sym]["rr_ratio"] = ts.get("rr_ratio")
                                scan_summary[sym]["sonnet"] = s_res

                    progress.progress(100)
                    status_text.empty()

                    st.session_state.scan_results = scan_summary
                    st.session_state.sonnet_results = sonnet_results

                    # ─── MERGE CACHED RESULTS into display ───
                    for sym, cached in cached_results.items():
                        scan_summary[sym] = cached
                        if cached.get("sonnet"):
                            sonnet_results[sym] = cached["sonnet"]

                    st.session_state.scan_results = scan_summary
                    st.session_state.sonnet_results = sonnet_results
                    st.session_state["_scan_running"] = False

                    # ─── LOG TO SCAN HISTORY (all scans save to DB to persist across refresh) ───
                    scan_was_stopped = st.session_state.get("_scan_stopped", False)

                    if not scan_was_stopped:
                        # Log ALL stocks (scan_summary has everything)
                        for sym, result in scan_summary.items():
                            sonnet_r = sonnet_results.get(sym)
                            log_scan_result(sym, result, sonnet_r, market_context)
                        st.caption("✅ Results saved to scan history database")

                    # ─── TELEGRAM ALERT NOTIFICATION ───
                    if not scan_was_stopped:
                        try:
                            from alerts.telegram_bot import is_configured
                            from alerts.scheduled_alerts import send_evening_summary
                            if is_configured():
                                tg_success = send_evening_summary(scan_summary, sonnet_results)
                                if tg_success:
                                    st.success("📱 Telegram summary notification sent to your channel!")
                                else:
                                    st.error("❌ Failed to send Telegram notification. Check TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env.")
                            else:
                                st.info("ℹ️ Telegram bot not configured — set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env")
                        except Exception as tg_exc:
                            logger.warning("Telegram notification failed: %s", tg_exc)
                            st.error(f"❌ Telegram notification error: {tg_exc}")

                    if is_test_mode:
                        st.caption("ℹ️ Test mode — results NOT saved to history")
                    elif scan_was_stopped:
                        st.caption("⚠️ Scan stopped — results NOT saved to history")

                    # Display results — Sonnet cards (Option B style)
                    st.divider()
                    groq_c = groq_cost if "groq_cost" in locals() else 0.0
                    sonnet_c = sonnet_cost if "sonnet_cost" in locals() else 0.0
                    total_cost = groq_c + sonnet_c
                    st.success(f"✅ Scan complete! Cost: ${total_cost:.4f}")

                    col1, col2, col3, col4 = st.columns(4)
                    col1.metric("Scanned", len(scan_summary))
                    col2.metric("→ Sonnet", len(stocks_for_sonnet))
                    col3.metric("Actionable", sum(1 for r in scan_summary.values() if r.get("verdict") in ("TAKE TRADE", "WAIT")))
                    col4.metric("💰 Cost", f"${total_cost:.3f}")

                    # Show Sonnet results as Option B cards
                    if sonnet_results:
                        from ui.watchlist_tab import extract_pattern_details
                        st.markdown("### 📊 Sonnet Analysis")
                        for sym, s in sorted(sonnet_results.items(), key=lambda x: x[1].get("score", 0), reverse=True):
                            score = s.get("score", 0)
                            verdict = s.get("verdict", scan_summary.get(sym, {}).get("verdict", "—"))
                            pattern, desc, _ = extract_pattern_details(s)
                            trade_setup = s.get("trade_setup", {})
                            entry = trade_setup.get("entry", s.get("entry", "—"))
                            sl_v = trade_setup.get("sl", s.get("sl", "—"))
                            t1_v = trade_setup.get("t1", s.get("t1", "—"))
                            t2_v = trade_setup.get("t2", s.get("t2", "—"))
                            rr = trade_setup.get("rr_ratio", s.get("rr_ratio", "—"))
                            model_id = s.get("model_id", "claude-sonnet-5")

                            v_icon = "✅" if verdict == "TAKE TRADE" else "⏳" if verdict == "WAIT" else "❌"
                            border_color = "#00bcd4" if verdict == "TAKE TRADE" else "#ffa000" if verdict == "WAIT" else "#555"

                            desc_str = f"<div style='margin-top:0.3rem;color:#bdbdbd;font-style:italic;font-size:0.8rem;'>{desc}</div>" if desc else ""
                            model_str = f"<span style='background:#1e293b;color:#38bdf8;padding:2px 6px;border-radius:4px;font-size:0.75rem;margin-left:8px;'>🤖 {model_id}</span>"
                            st.markdown(
                                f"<div style='background:#262626;border:1px solid #333;border-left:4px solid {border_color};"
                                f"border-radius:6px;padding:0.8rem 1rem;margin-bottom:0.5rem;'>"
                                f"<div style='display:flex;justify-content:space-between;align-items:center;'>"
                                f"<span style='font-weight:bold;color:#fff;font-size:1rem;'>{v_icon} {sym} {model_str}</span>"
                                f"<span style='color:#9e9e9e;'>{score}/10 | {pattern}</span>"
                                f"</div>"
                                f"{desc_str}"
                                f"<div style='margin-top:0.4rem;color:#e0e0e0;font-size:0.85rem;'>"
                                f"Entry ₹{entry} │ SL ₹{sl_v} │ T1 ₹{t1_v} │ T2 ₹{t2_v} │ R:R {rr}"
                                f"</div>"
                                f"</div>",
                                unsafe_allow_html=True,
                            )
                    else:
                        st.info("Sonnet did not run — check API key or threshold.")

                except Exception as exc:
                    st.error(f"AI scan failed: {exc}")
                    import traceback
                    st.code(traceback.format_exc())
                    st.session_state["_scan_running"] = False
            else:
                # No API key — show indicators only
                from indicators import ema, rsi
                for sym, df in stock_data_map.items():
                    close = df["close"]
                    rsi_val = rsi.calculate(close)
                    ema_20 = ema.calculate(close, 20)
                    scan_summary[sym] = {
                        "symbol": sym,
                        "close": float(close.iloc[-1]),
                        "rsi": float(rsi_val.iloc[-1]) if not pd.isna(rsi_val.iloc[-1]) else 0,
                        "ema20": float(ema_20.iloc[-1]),
                        "verdict": "WAIT",
                        "score": 5,
                        "pattern": "—",
                    }

                st.session_state.scan_results = scan_summary
                progress.progress(100)
                status_text.empty()
                st.warning("⚠️ ANTHROPIC_API_KEY not found — showing indicators only.")

                rows = [{"Symbol": r["symbol"], "Close": f"₹{r['close']:,.2f}",
                         "RSI": f"{r['rsi']:.1f}", "EMA20": f"₹{r['ema20']:,.2f}"}
                        for r in scan_summary.values()]
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

        except Exception as exc:
            st.error(f"❌ Scan failed: {exc}")
            import traceback
            st.code(traceback.format_exc())
            st.session_state["_scan_running"] = False

    # -----------------------------------------------------------------
    # Show previous results if available
    # -----------------------------------------------------------------

    elif "scan_results" in st.session_state and st.session_state.scan_results:
        st.divider()
        col_hdr, col_btn = st.columns([3, 1])
        with col_hdr:
            st.subheader("📊 Sonnet Analysis (Cumulative)")
            st.caption("Stocks remain until SL hit / T2 hit / 7 days expire")
        with col_btn:
            if st.button("📱 Send to Telegram", key="btn_send_tg_cumulative", use_container_width=True):
                try:
                    from alerts.telegram_bot import is_configured
                    from alerts.scheduled_alerts import send_evening_summary
                    if is_configured():
                        scan_sum = st.session_state.get("scan_results", {})
                        sonnet_sum = st.session_state.get("sonnet_results", {})
                        if send_evening_summary(scan_sum, sonnet_sum):
                            st.success("📱 Telegram notification sent!")
                        else:
                            st.error("❌ Failed to send Telegram message.")
                    else:
                        st.error("❌ Telegram bot not configured in .env.")
                except Exception as exc:
                    st.error(f"❌ Telegram error: {exc}")

        sonnet_r = st.session_state.get("sonnet_results", {})

        if sonnet_r:
            from ui.watchlist_tab import extract_pattern_details
            for sym, s in sorted(sonnet_r.items(), key=lambda x: x[1].get("score", 0), reverse=True):
                score = s.get("score", 0)
                verdict = s.get("verdict", "—")
                pattern, desc, _ = extract_pattern_details(s)
                trade_setup = s.get("trade_setup", {})
                entry = trade_setup.get("entry", s.get("entry", "—"))
                sl_v = trade_setup.get("sl", s.get("sl", "—"))
                t1_v = trade_setup.get("t1", s.get("t1", "—"))
                t2_v = trade_setup.get("t2", s.get("t2", "—"))
                rr = trade_setup.get("rr_ratio", s.get("rr_ratio", "—"))

                v_icon = "✅" if verdict == "TAKE TRADE" else "⏳" if verdict == "WAIT" else "❌"
                border_color = "#00bcd4" if verdict == "TAKE TRADE" else "#ffa000" if verdict == "WAIT" else "#555"

                desc_str = f"<div style='margin-top:0.3rem;color:#bdbdbd;font-style:italic;font-size:0.8rem;'>{desc}</div>" if desc else ""
                st.markdown(
                    f"<div style='background:#262626;border:1px solid #333;border-left:4px solid {border_color};"
                    f"border-radius:6px;padding:0.8rem 1rem;margin-bottom:0.5rem;'>"
                    f"<div style='display:flex;justify-content:space-between;align-items:center;'>"
                    f"<span style='font-weight:bold;color:#fff;font-size:1rem;'>{v_icon} {sym}</span>"
                    f"<span style='color:#9e9e9e;'>{score}/10 | {pattern}</span>"
                    f"</div>"
                    f"{desc_str}"
                    f"<div style='margin-top:0.4rem;color:#e0e0e0;font-size:0.85rem;'>"
                    f"Entry ₹{entry} │ SL ₹{sl_v} │ T1 ₹{t1_v} │ T2 ₹{t2_v} │ R:R {rr}"
                    f"</div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
        else:
            st.info("No Sonnet results yet. Run a scan above.")
