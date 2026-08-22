"""
Charts Tab — TradingView-style charts for Take Trade stocks.

Uses streamlit-lightweight-charts for interactive charting.
Shows Monthly, Weekly, and Daily timeframes.

Chart layout (single view):
- Price pane: Candlestick + MA 21 (bold dotted) + MA 50 (bold dotted) + Volume
- RSI pane: RSI 14 + Fast MA (EMA of RSI, period 2.618)
"""

import streamlit as st
import pandas as pd
import logging
from datetime import date, timedelta

logger = logging.getLogger(__name__)


def _fetch_ohlcv(symbol: str, interval: str = "day", days: int = 365) -> pd.DataFrame | None:
    """Fetch OHLCV data from Kite for a given symbol and interval.
    
    Kite API only supports up to 'day' interval. Weekly and monthly candles
    are computed by resampling daily data.
    """
    try:
        from data.kite_handler import KiteHandler

        # Cache handler in session state to avoid re-auth on every selection
        if "_chart_kite_handler" not in st.session_state:
            handler = KiteHandler()
            st.session_state["_chart_kite_handler"] = handler
        else:
            handler = st.session_state["_chart_kite_handler"]

        to_date = date.today()

        # Always fetch daily data — resample for weekly/monthly
        if interval == "month":
            from_date = to_date - timedelta(days=365 * 4)  # 4 years for monthly
        elif interval == "week":
            from_date = to_date - timedelta(days=365 * 2)  # 2 years for weekly
        else:
            from_date = to_date - timedelta(days=days)

        df = handler.get_historical(symbol, from_date, to_date, "day")

        if df is None or df.empty:
            return None

        # Resample if needed
        if interval == "week":
            df = _resample_ohlcv(df, "W")
        elif interval == "month":
            df = _resample_ohlcv(df, "ME")

        return df
    except Exception as e:
        # Clear cached handler on auth failure so next attempt re-creates
        st.session_state.pop("_chart_kite_handler", None)
        logger.error(f"Failed to fetch OHLCV for {symbol} ({interval}): {e}")
        return None


def _resample_ohlcv(df: pd.DataFrame, freq: str) -> pd.DataFrame:
    """Resample daily OHLCV into weekly ('W') or monthly ('ME') candles."""
    df = df.copy()
    df = df.set_index("date")

    resampled = df.resample(freq).agg({
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "volume": "sum",
    }).dropna(subset=["open"])

    resampled = resampled.reset_index()
    resampled = resampled.rename(columns={"date": "date"})
    return resampled


def _compute_indicators(df: pd.DataFrame) -> dict[str, pd.Series]:
    """Compute chart indicators: MA 21, MA 50, RSI, Fast MA of RSI, RSI MAs."""
    from indicators import ema, rsi
    from indicators.rsi_fast_ma import calculate as calc_fast_ma

    close = df["close"]

    indicators = {}

    # Moving Averages on price
    indicators["ma_21"] = ema.calculate(close, 21)
    indicators["ma_50"] = ema.calculate(close, 50)

    # RSI 14
    rsi_series = rsi.calculate(close)
    indicators["rsi"] = rsi_series

    # Fast MA (EMA of RSI with fractional period 2.618)
    indicators["rsi_fast_ma"] = calc_fast_ma(rsi_series)

    # RSI moving averages (SMA 21 and SMA 50 of the RSI series)
    indicators["rsi_ma_20"] = rsi_series.rolling(window=21).mean()
    indicators["rsi_ma_50"] = rsi_series.rolling(window=50).mean()

    return indicators


def _to_time_str(ts) -> str:
    """Convert timestamp to YYYY-MM-DD string."""
    if hasattr(ts, "strftime"):
        return ts.strftime("%Y-%m-%d")
    return str(ts)[:10]


def _build_candlestick_data(df: pd.DataFrame) -> list[dict]:
    """Convert OHLCV dataframe to lightweight-charts candlestick format."""
    data = []
    for _, row in df.iterrows():
        data.append({
            "time": _to_time_str(row["date"]),
            "open": float(row["open"]),
            "high": float(row["high"]),
            "low": float(row["low"]),
            "close": float(row["close"]),
        })
    return data


def _build_volume_data(df: pd.DataFrame) -> list[dict]:
    """Convert volume to histogram format with color based on candle direction."""
    data = []
    for _, row in df.iterrows():
        color = "rgba(76, 175, 80, 0.4)" if row["close"] >= row["open"] else "rgba(244, 67, 54, 0.4)"
        data.append({
            "time": _to_time_str(row["date"]),
            "value": float(row["volume"]),
            "color": color,
        })
    return data


def _build_line_data(df: pd.DataFrame, series: pd.Series) -> list[dict]:
    """Convert a pandas Series to lightweight-charts line format."""
    data = []
    for i, (_, row) in enumerate(df.iterrows()):
        if i < len(series):
            val = series.iloc[i]
            if val is not None and not pd.isna(val):
                data.append({"time": _to_time_str(row["date"]), "value": float(val)})
    return data


def _render_chart(symbol: str, df: pd.DataFrame, indicators: dict, timeframe: str):
    """Render price + RSI chart using streamlit-lightweight-charts with fallback to Plotly/Streamlit."""
    try:
        from streamlit_lightweight_charts import renderLightweightCharts
    except ImportError:
        st.warning("⚠️ `streamlit-lightweight-charts` package is loading. Displaying native price chart...")
        if "close" in df.columns and "date" in df.columns:
            st.line_chart(df.set_index("date")[["close"]], use_container_width=True)
        return

    candle_data = _build_candlestick_data(df)
    volume_data = _build_volume_data(df)

    # ═══════════════════════════════════════════════════════════════════
    # PRICE PANE: Candlestick only (clean price action)
    # ═══════════════════════════════════════════════════════════════════
    price_series = []

    # Candlestick
    price_series.append({
        "type": "Candlestick",
        "data": candle_data,
        "options": {
            "upColor": "#4caf50",
            "downColor": "#f44336",
            "borderUpColor": "#4caf50",
            "borderDownColor": "#f44336",
            "wickUpColor": "#4caf50",
            "wickDownColor": "#f44336",
        },
    })

    # ═══════════════════════════════════════════════════════════════════
    # RSI PANE: RSI 14 + Fast MA (2.618) + RSI MA 21 + RSI MA 50 + 50 level
    # ═══════════════════════════════════════════════════════════════════
    rsi_data = _build_line_data(df, indicators["rsi"])
    fast_ma_data = _build_line_data(df, indicators["rsi_fast_ma"])
    rsi_ma20_data = _build_line_data(df, indicators["rsi_ma_20"])
    rsi_ma50_data = _build_line_data(df, indicators["rsi_ma_50"])

    rsi_series = []

    # RSI 50 level (prominent — white dashed, clearly visible)
    rsi_50_data = [{"time": _to_time_str(row["date"]), "value": 50.0} for _, row in df.iterrows()]
    rsi_series.append({
        "type": "Line",
        "data": rsi_50_data,
        "options": {
            "color": "#ffffff",
            "lineWidth": 2,
            "lineStyle": 2,  # dashed
            "title": "50",
            "crosshairMarkerVisible": False,
            "lastValueVisible": False,
            "priceLineVisible": False,
        },
    })

    # RSI 14 (white — main RSI)
    if rsi_data:
        rsi_series.append({
            "type": "Line",
            "data": rsi_data,
            "options": {
                "color": "#ffffff",
                "lineWidth": 1,
                "title": "",
                "lastValueVisible": False,
                "priceLineVisible": False,
            },
        })

    # Fast MA / RSI-MA1 (red — the 2.61/3 fast EMA of RSI)
    if fast_ma_data:
        rsi_series.append({
            "type": "Line",
            "data": fast_ma_data,
            "options": {
                "color": "#f44336",
                "lineWidth": 1,
                "title": "",
                "lastValueVisible": False,
                "priceLineVisible": False,
            },
        })

    # RSI MA 21 (pink/magenta)
    if rsi_ma20_data:
        rsi_series.append({
            "type": "Line",
            "data": rsi_ma20_data,
            "options": {
                "color": "#e91e63",
                "lineWidth": 1,
                "lineStyle": 2,  # dashed
                "title": "",
                "lastValueVisible": False,
                "priceLineVisible": False,
            },
        })

    # RSI MA 50 (blue, dashed)
    if rsi_ma50_data:
        rsi_series.append({
            "type": "Line",
            "data": rsi_ma50_data,
            "options": {
                "color": "#2196f3",
                "lineWidth": 1,
                "lineStyle": 2,  # dashed
                "title": "",
                "lastValueVisible": False,
                "priceLineVisible": False,
            },
        })

    # ═══════════════════════════════════════════════════════════════════
    # Chart styling (dark theme)
    # ═══════════════════════════════════════════════════════════════════
    price_chart_options = {
        "height": 450,
        "layout": {
            "background": {"color": "#1b1b1b"},
            "textColor": "#d1d4dc",
        },
        "grid": {
            "vertLines": {"color": "#2B2B43"},
            "horzLines": {"color": "#2B2B43"},
        },
        "crosshair": {"mode": 0},
        "timeScale": {
            "borderColor": "#485c7b",
            "timeVisible": False,
        },
        "rightPriceScale": {
            "borderColor": "#485c7b",
        },
    }

    rsi_chart_options = {
        "height": 200,
        "layout": {
            "background": {"color": "#1b1b1b"},
            "textColor": "#d1d4dc",
        },
        "grid": {
            "vertLines": {"color": "#2B2B43"},
            "horzLines": {"color": "#2B2B43"},
        },
        "timeScale": {
            "borderColor": "#485c7b",
            "timeVisible": False,
        },
        "rightPriceScale": {
            "borderColor": "#485c7b",
        },
    }

    # Render both panes
    charts = [
        {
            "chart": price_chart_options,
            "series": price_series,
        },
        {
            "chart": rsi_chart_options,
            "series": rsi_series,
        },
    ]

    renderLightweightCharts(charts, key=f"chart_{symbol}_{timeframe}")


def render_charts_tab():
    """Render the Charts tab for Take Trade stocks."""
    st.markdown("## 📈 Charts")
    st.caption("Price + RSI with Fast MA | MA 21 & MA 50 on price (dotted)")

    # Get Take Trade stocks from session/DB
    sonnet_results = st.session_state.get("sonnet_results", {})

    # Reload from DB if empty
    if not sonnet_results:
        try:
            from scanner.scan_history import _get_conn
            from datetime import date as dt_date, timedelta as td
            import json
            conn = _get_conn()
            cutoff = (dt_date.today() - td(days=7)).isoformat()
            rows = conn.execute("""
                SELECT symbol, haiku_score, haiku_verdict, haiku_pattern, sonnet_result, scan_date
                FROM scan_history
                WHERE scan_date >= ? AND sonnet_result IS NOT NULL AND haiku_verdict = 'TAKE TRADE'
                ORDER BY scan_date DESC, haiku_score DESC
            """, (cutoff,)).fetchall()
            conn.close()

            if rows:
                loaded = {}
                seen = set()
                for r in rows:
                    sym = r["symbol"]
                    if sym in seen:
                        continue
                    seen.add(sym)
                    try:
                        sonnet_data = json.loads(r["sonnet_result"])
                        sonnet_data["score"] = r["haiku_score"]
                        sonnet_data["verdict"] = r["haiku_verdict"]
                        sonnet_data["scan_date"] = r["scan_date"]
                        loaded[sym] = sonnet_data
                    except (json.JSONDecodeError, TypeError):
                        pass
                sonnet_results = loaded
        except Exception as e:
            logger.error(f"Failed to load Take Trade stocks: {e}")

    # Filter only TAKE TRADE
    take_trade_stocks = {
        s: r for s, r in sonnet_results.items()
        if r.get("verdict", "") == "TAKE TRADE"
    }

    # Also add open positions from journal
    open_positions = {}
    try:
        from journal.journal_db import get_open_trades
        for trade in get_open_trades():
            sym = trade.get("symbol", "")
            if sym and sym not in take_trade_stocks:
                open_positions[sym] = {
                    "score": "—",
                    "verdict": "OPEN POSITION",
                    "pattern_setup": {"pattern": trade.get("pattern", "")},
                    "trade_setup": {
                        "entry": trade.get("entry_price"),
                        "sl": trade.get("sl"),
                        "t1": trade.get("t1"),
                        "t2": trade.get("t2"),
                    },
                }
    except Exception:
        pass

    all_chart_stocks = {**take_trade_stocks, **open_positions}

    if not all_chart_stocks:
        st.info("No Take Trade stocks or open positions available. Run a scan or log a trade.")
        return

    # Stock selector
    symbols = list(all_chart_stocks.keys())
    selected_symbol = st.selectbox(
        "Select stock",
        symbols,
        format_func=lambda s: f"{s} — {all_chart_stocks[s].get('score', '—')}/10 | {all_chart_stocks[s].get('pattern_setup', {}).get('pattern', all_chart_stocks[s].get('pattern', ''))}" if all_chart_stocks[s].get("verdict") != "OPEN POSITION" else f"{s} — Open Position | {all_chart_stocks[s].get('pattern_setup', {}).get('pattern', '')}",
    )

    if not selected_symbol:
        return

    # Timeframe selector
    timeframe = st.radio(
        "Timeframe",
        ["Daily", "Weekly", "Monthly"],
        horizontal=True,
        index=0,
    )

    interval_map = {"Daily": "day", "Weekly": "week", "Monthly": "month"}
    interval = interval_map[timeframe]

    # Fetch data
    with st.spinner(f"Loading {timeframe} chart for {selected_symbol}..."):
        df = _fetch_ohlcv(selected_symbol, interval=interval)

    if df is None or df.empty:
        st.error(f"Could not fetch data for {selected_symbol}. Check Kite connection.")
        return

    if len(df) < 30:
        st.warning(f"Only {len(df)} candles available for {selected_symbol} ({timeframe}). Chart may look sparse.")

    # Compute indicators
    indicators = _compute_indicators(df)

    # Render chart
    _render_chart(selected_symbol, df, indicators, timeframe)

    # Legend
    st.markdown(
        "<div style='display:flex;gap:1.5rem;padding:0.5rem;font-size:0.8rem;'>"
        "<span style='color:#ffffff;'>━ RSI</span>"
        "<span style='color:#f44336;'>━ Fast MA (2.61)</span>"
        "<span style='color:#e91e63;'>-- RSI MA 21</span>"
        "<span style='color:#2196f3;'>-- RSI MA 50</span>"
        "</div>",
        unsafe_allow_html=True,
    )

    # Quick stats from Sonnet
    sonnet = all_chart_stocks[selected_symbol]
    trade_setup = sonnet.get("trade_setup", {})
    if trade_setup:
        st.markdown("---")
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Score", f"{sonnet.get('score', '—')}/10" if sonnet.get('score') != '—' else "—")
        c2.metric("Entry", f"₹{trade_setup.get('entry', '—')}")
        c3.metric("SL", f"₹{trade_setup.get('sl', '—')}")
        c4.metric("T1", f"₹{trade_setup.get('t1', '—')}")
        c5.metric("T2", f"₹{trade_setup.get('t2', '—')}")
