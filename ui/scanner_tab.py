"""
Scanner Tab — upload CSV from Chartink and scan stocks with AI.
"""

import streamlit as st
from pathlib import Path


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
            return

    st.divider()

    # -----------------------------------------------------------------
    # Scan Controls
    # -----------------------------------------------------------------

    st.subheader("⚙️ Scan Settings")

    col1, col2, col3 = st.columns(3)

    with col1:
        haiku_threshold = st.slider(
            "Haiku Score Threshold",
            min_value=1,
            max_value=10,
            value=6,
            help="Only stocks with score >= threshold go to Sonnet",
        )

    with col2:
        stock_count = len(st.session_state.get("uploaded_symbols", []))
        st.markdown(f"**Selected:** {stock_count} stocks")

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
        st.caption("Pipeline: Fetch OHLCV → Haiku → Threshold → Sonnet")

    # Stop button (visible during scan via session state)
    if st.session_state.get("_scan_running", False):
        if st.button("⏹️ Stop Scan", type="secondary"):
            st.session_state["_scan_stopped"] = True
            st.warning("Scan stop requested — finishing current stock...")

    # Validate
    if (run_full or run_test) and not st.session_state.get("uploaded_symbols"):
        st.error("Please upload a CSV file first.")
        return

    # -----------------------------------------------------------------
    # Execute Scan
    # -----------------------------------------------------------------

    if run_full or run_test:
        is_test_mode = run_test
        symbols = st.session_state.get("uploaded_symbols", [])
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

            kite = KiteHandler()
            kite.warm_instrument_cache()
            to_date = date.today()
            from_date = to_date - timedelta(days=365)

            def fetch(sym):
                try:
                    return sym, kite.get_historical(sym, from_date, to_date)
                except Exception:
                    return sym, None

            with ThreadPoolExecutor(max_workers=3) as executor:
                results = list(executor.map(lambda s: fetch(s), symbols))

            stock_data_map = {s: df for s, df in results if df is not None and len(df) >= 50}
            valid_count = len(stock_data_map)

            status_text.text(f"Step 1/3: Got data for {valid_count}/{len(symbols)} stocks")
            progress.progress(50)

            st.session_state.shortlist = stock_data_map

            # Step 2: Run Haiku scan (if API key available)
            status_text.text("Step 2/3: Running AI scan...")
            progress.progress(60)

            import os
            anthropic_key = os.getenv("ANTHROPIC_API_KEY", "")

            scan_summary = {}
            sonnet_results = {}

            if anthropic_key:
                try:
                    import anthropic
                    from scanner.haiku_scanner import scan_all
                    from scanner.sonnet_scanner import deep_dive_all
                    from scanner.rag_retriever import RAGRetriever
                    from scanner.scan_history import should_rescan, log_scan_result, get_sonnet_watchlist
                    from news import get_all_news

                    client = anthropic.Anthropic(api_key=anthropic_key)

                    # ─── DEDUP: Check scan history (7-day cache) ───
                    # Skip dedup in test mode — always scan fresh
                    symbols_to_scan = []
                    cached_results = {}

                    if is_test_mode:
                        symbols_to_scan = list(stock_data_map.keys())
                    else:
                        for sym in stock_data_map.keys():
                            needs_scan, cached = should_rescan(sym)
                            if needs_scan:
                                symbols_to_scan.append(sym)
                            else:
                                cached_results[sym] = cached

                        if cached_results:
                            st.info(
                                f"📦 **{len(cached_results)}** stocks from cache "
                                f"(TAKE TRADE/WAIT within 7 days) | "
                                f"🔍 **{len(symbols_to_scan)}** new/SKIP stocks to scan"
                            )

                    # Only build indicators for stocks that need scanning
                    from indicators import ema, rsi, macd, bollinger, obv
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
                            "trend_summary": (
                                f"{'Above' if above_ema200 else 'Below'} 200EMA, "
                                f"EMA20 {'>' if ema20_above_50 else '<'} EMA50, "
                                f"MACD {'bullish' if macd_bullish else 'bearish'}, "
                                f"RSI {latest_rsi:.0f}, "
                                f"Vol {vol_ratio}x avg"
                            ),
                        }

                    # RAG retriever (mock if not available)
                    class SimpleRetriever:
                        def retrieve(self, data, top_k=3):
                            return ["Use volume confirmation for breakouts.",
                                    "RSI 50-70 indicates healthy momentum.",
                                    "EMA20 above EMA50 confirms uptrend."]

                    retriever = SimpleRetriever()

                    # Build live market context
                    market_context = "Nifty — data unavailable"
                    try:
                        nifty_q = kite.get_quote("NIFTY 50")
                        n_change = ((nifty_q["ltp"] - nifty_q["close"]) / nifty_q["close"]) * 100 if nifty_q["close"] else 0
                        n_dir = "BULLISH" if n_change > 0.3 else "BEARISH" if n_change < -0.3 else "FLAT"
                        market_context = f"Nifty {n_dir} {n_change:+.2f}% at {nifty_q['ltp']:,.0f}"
                    except Exception:
                        market_context = "Nifty — market data unavailable"

                    # Haiku Phase 1
                    status_text.text(f"Step 2/3: Haiku scanning {len(indicator_data)} stocks...")
                    haiku_results, haiku_cost = scan_all(
                        stock_data_map=indicator_data,
                        rag_retriever=retriever,
                        client=client,
                        market_context=market_context,
                    )

                    scan_summary = haiku_results

                    # Debug: show Haiku scores
                    st.write("**Haiku Scores:**")
                    for sym, r in haiku_results.items():
                        score = r.get("score", 0)
                        verdict = r.get("verdict", "?")
                        error = r.get("error", "")
                        if error:
                            st.write(f"  ❌ {sym}: score={score}, error={error}")
                            if r.get("raw_response"):
                                st.code(r["raw_response"][:300])
                        else:
                            st.write(f"  • {sym}: score={score}, verdict={verdict}")

                    # Filter by threshold — any stock scoring >= threshold goes to Sonnet
                    passed_threshold = [s for s, r in haiku_results.items()
                                        if r.get("score", 0) >= haiku_threshold]
                    take_trade = [s for s, r in haiku_results.items() if r.get("verdict") == "TAKE TRADE"]
                    wait_stocks = [s for s, r in haiku_results.items() if r.get("verdict") == "WAIT"]

                    st.info(f"🎯 {len(passed_threshold)} stocks scored ≥ {haiku_threshold} → sending to Sonnet")

                    # Sonnet Phase 2 — ALL stocks above threshold go to Sonnet
                    if passed_threshold:
                        status_text.text(f"Step 3/3: Sonnet deep dive on {len(passed_threshold)} stocks...")
                        progress.progress(80)

                        # Send all passed stocks to Sonnet (split doesn't matter — all get analysed)
                        sonnet_results, sonnet_cost = deep_dive_all(
                            take_trade_stocks=passed_threshold[:10],
                            wait_stocks=[],
                            stock_data_map=indicator_data,
                            haiku_results=haiku_results,
                            rag_retriever=retriever,
                            client=client,
                            market_context=market_context,
                        )

                    progress.progress(100)
                    status_text.empty()

                    st.session_state.scan_results = scan_summary
                    st.session_state.sonnet_results = sonnet_results

                    # ─── LOG TO SCAN HISTORY (only full scans, not test/stopped) ───
                    scan_was_stopped = st.session_state.get("_scan_stopped", False)

                    if not is_test_mode and not scan_was_stopped:
                        for sym, result in haiku_results.items():
                            sonnet_r = sonnet_results.get(sym)
                            log_scan_result(sym, result, sonnet_r, market_context)
                        st.caption("✅ Results saved to scan history")
                    elif is_test_mode:
                        st.caption("ℹ️ Test mode — results NOT saved to history")
                    elif scan_was_stopped:
                        st.caption("⚠️ Scan stopped — results NOT saved to history")

                    # ─── MERGE CACHED RESULTS into display ───
                    for sym, cached in cached_results.items():
                        scan_summary[sym] = cached
                        if cached.get("sonnet"):
                            sonnet_results[sym] = cached["sonnet"]

                    st.session_state.scan_results = scan_summary
                    st.session_state.sonnet_results = sonnet_results
                    st.session_state["_scan_running"] = False

                    # Display results
                    st.divider()
                    total_cost = haiku_cost + (sonnet_cost if sonnet_results else 0)
                    st.success(f"✅ AI Scan complete! Cost: ${total_cost:.4f}")

                    col1, col2, col3, col4 = st.columns(4)
                    col1.metric("Scanned", len(haiku_results))
                    col2.metric("✅ Above Threshold", len(passed_threshold))
                    col3.metric("→ Sonnet", len(sonnet_results))
                    col4.metric("💰 Cost", f"${total_cost:.3f}")

                    # Results table
                    rows = []
                    for sym, r in sorted(haiku_results.items(), key=lambda x: x[1].get("score", 0), reverse=True):
                        rows.append({
                            "Symbol": sym,
                            "Score": r.get("score", 0),
                            "Verdict": r.get("verdict", "—"),
                            "Pattern": r.get("pattern", "—"),
                            "Bias": r.get("bias", "—"),
                        })
                    if rows:
                        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

                    # Sonnet details
                    if sonnet_results:
                        st.subheader("📊 Sonnet Deep Dive")
                        for sym, r in sonnet_results.items():
                            with st.expander(f"**{sym}** — Score: {r.get('score', 0)}/10"):
                                if r.get("summary"):
                                    st.markdown(f"**Summary:** {r['summary']}")
                                c1, c2, c3, c4 = st.columns(4)
                                c1.metric("Entry", f"₹{r.get('entry', '—')}")
                                c2.metric("SL", f"₹{r.get('sl', '—')}")
                                c3.metric("T1", f"₹{r.get('t1', '—')}")
                                c4.metric("T2", f"₹{r.get('t2', '—')}")
                                if st.button(f"📝 Log to Journal", key=f"log_{sym}"):
                                    st.session_state.prefill_journal = {
                                        "symbol": sym,
                                        "entry_price": r.get("entry"),
                                        "sl": r.get("sl"),
                                        "t1": r.get("t1"),
                                        "t2": r.get("t2"),
                                        "pattern": r.get("pattern", ""),
                                    }
                                    st.info(f"Switch to Journal tab to log {sym}")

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
        st.subheader("📊 Previous Scan Results")

        import pandas as pd
        results = st.session_state.scan_results
        rows = [
            {
                "Symbol": r.get("symbol", s),
                "Score": r.get("score", 0),
                "Verdict": r.get("verdict", "—"),
                "Pattern": r.get("pattern", "—"),
            }
            for s, r in results.items()
        ]
        if rows:
            df = pd.DataFrame(rows).sort_values("Score", ascending=False)
            st.dataframe(df, use_container_width=True, hide_index=True)
