"""
Sector Analysis Tab — Rotation quadrant view (RRG-style).

Shows sectors classified into 4 quadrants based on:
- RSR (Relative Strength Ratio): sector vs Nifty 50 performance
- RSM (Relative Momentum): rate of change of RSR

Quadrants:
- LEADING (RSR≥100, RSM≥100): outperforming and accelerating
- IMPROVING (RSR<100, RSM≥100): underperforming but momentum turning up
- WEAKENING (RSR≥100, RSM<100): outperforming but momentum fading
- LAGGING (RSR<100, RSM<100): underperforming and decelerating

Data source: NSE sectoral indices via Kite (weekly resampled from daily).
"""

import streamlit as st
import pandas as pd
import logging
from datetime import date, timedelta

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Sector Rotation Computation
# ---------------------------------------------------------------------------

def _fetch_sector_data() -> dict[str, pd.DataFrame]:
    """Fetch daily OHLCV for all sectoral indices + Nifty 50 from Kite."""
    from sector_map import ALL_SECTOR_INDICES, SECTOR_INDEX_MAP

    try:
        from data.kite_handler import KiteHandler

        if "_sector_kite_handler" not in st.session_state:
            handler = KiteHandler()
            st.session_state["_sector_kite_handler"] = handler
        else:
            handler = st.session_state["_sector_kite_handler"]

        to_date = date.today()
        from_date = to_date - timedelta(days=365)  # 1 year for weekly computation

        data = {}

        # Fetch Nifty 50 (benchmark)
        try:
            df = handler.get_historical("NIFTY 50", from_date, to_date, "day")
            if df is not None and not df.empty:
                data["NIFTY 50"] = df
        except Exception as e:
            logger.warning(f"Failed to fetch NIFTY 50: {e}")

        # Fetch each sector index
        for sector, idx_symbol in SECTOR_INDEX_MAP.items():
            if idx_symbol in data:
                continue  # Already fetched (dedup)
            try:
                df = handler.get_historical(idx_symbol, from_date, to_date, "day")
                if df is not None and not df.empty:
                    data[idx_symbol] = df
            except Exception as e:
                logger.warning(f"Failed to fetch {idx_symbol}: {e}")
                continue

        return data
    except Exception as e:
        logger.error(f"Sector data fetch failed: {e}")
        st.session_state.pop("_sector_kite_handler", None)
        return {}


def _resample_weekly(df: pd.DataFrame) -> pd.Series:
    """Resample daily close to weekly (Friday close)."""
    df = df.copy()
    df = df.set_index("date")
    weekly = df["close"].resample("W-FRI").last().dropna()
    return weekly


def _compute_rotation(sector_data: dict[str, pd.DataFrame]) -> list[dict]:
    """
    Compute RSR, RSM, and quadrant for each sector.

    RSR = 100 × (sector/nifty ratio) / SMA(ratio, 26 weeks)
    RSM = 100 + ROC(RSR, 13 weeks)
    """
    from sector_map import SECTOR_INDEX_MAP

    if "NIFTY 50" not in sector_data:
        return []

    nifty_weekly = _resample_weekly(sector_data["NIFTY 50"])
    if len(nifty_weekly) < 30:
        return []

    results = []

    for sector, idx_symbol in SECTOR_INDEX_MAP.items():
        if idx_symbol not in sector_data:
            continue

        sector_weekly = _resample_weekly(sector_data[idx_symbol])

        # Align dates
        common = nifty_weekly.index.intersection(sector_weekly.index)
        if len(common) < 30:
            continue

        nifty_aligned = nifty_weekly.loc[common]
        sector_aligned = sector_weekly.loc[common]

        # RSR = 100 × ratio / SMA(ratio, 26)
        ratio = sector_aligned / nifty_aligned
        ratio_sma26 = ratio.rolling(26).mean()
        rsr = 100 * ratio / ratio_sma26

        # RSM = 100 + ROC(RSR, 13)
        rsr_13_ago = rsr.shift(13)
        rsm = 100 + ((rsr - rsr_13_ago) / rsr_13_ago * 100).fillna(0)

        # Get latest values
        latest_rsr = float(rsr.iloc[-1]) if not pd.isna(rsr.iloc[-1]) else 100
        latest_rsm = float(rsm.iloc[-1]) if not pd.isna(rsm.iloc[-1]) else 100

        # Quadrant
        if latest_rsr >= 100 and latest_rsm >= 100:
            quadrant = "LEADING"
        elif latest_rsr < 100 and latest_rsm >= 100:
            quadrant = "IMPROVING"
        elif latest_rsr >= 100 and latest_rsm < 100:
            quadrant = "WEAKENING"
        else:
            quadrant = "LAGGING"

        # Previous week quadrant (for transition detection)
        prev_rsr = float(rsr.iloc[-2]) if len(rsr) >= 2 and not pd.isna(rsr.iloc[-2]) else 100
        prev_rsm = float(rsm.iloc[-2]) if len(rsm) >= 2 and not pd.isna(rsm.iloc[-2]) else 100
        if prev_rsr >= 100 and prev_rsm >= 100:
            prev_quadrant = "LEADING"
        elif prev_rsr < 100 and prev_rsm >= 100:
            prev_quadrant = "IMPROVING"
        elif prev_rsr >= 100 and prev_rsm < 100:
            prev_quadrant = "WEAKENING"
        else:
            prev_quadrant = "LAGGING"

        transition = prev_quadrant != quadrant

        # Today's change from Kite quote
        sector_df = sector_data[idx_symbol]
        today_change = 0
        if len(sector_df) >= 2:
            last_close = float(sector_df["close"].iloc[-1])
            prev_close = float(sector_df["close"].iloc[-2])
            today_change = round((last_close - prev_close) / prev_close * 100, 2) if prev_close else 0

        results.append({
            "sector": sector,
            "index": idx_symbol,
            "rsr": round(latest_rsr, 2),
            "rsm": round(latest_rsm, 2),
            "quadrant": quadrant,
            "prev_quadrant": prev_quadrant,
            "transition": transition,
            "today_change": today_change,
            "ltp": float(sector_df["close"].iloc[-1]) if not sector_df.empty else 0,
        })

    return results


def _get_sector_recommendations(sector: str) -> list[dict]:
    """Get stock recommendations from a sector."""
    from sector_map import get_sector

    scan_results = st.session_state.get("scan_results", {})
    sonnet_results = st.session_state.get("sonnet_results", {})

    recommendations = []
    for sym, r in scan_results.items():
        if get_sector(sym) != sector:
            continue
        verdict = r.get("verdict", "")
        if verdict not in ("TAKE TRADE", "WAIT"):
            continue

        sonnet = sonnet_results.get(sym, {})
        trade_setup = sonnet.get("trade_setup", {})

        recommendations.append({
            "symbol": sym,
            "verdict": verdict,
            "score": sonnet.get("score", r.get("score", 0)),
            "pattern": sonnet.get("pattern_setup", {}).get("pattern", r.get("pattern", "—")),
            "entry": trade_setup.get("entry", ""),
        })

    recommendations.sort(key=lambda x: (0 if x["verdict"] == "TAKE TRADE" else 1, -x["score"]))
    return recommendations


# ---------------------------------------------------------------------------
# UI Rendering
# ---------------------------------------------------------------------------

_QUADRANT_CONFIG = {
    "LEADING": {"icon": "🟢", "color": "#4caf50", "desc": "Outperforming & accelerating"},
    "IMPROVING": {"icon": "🟡", "color": "#ff9800", "desc": "Momentum turning up"},
    "WEAKENING": {"icon": "🟠", "color": "#ff5722", "desc": "Momentum fading"},
    "LAGGING": {"icon": "🔴", "color": "#f44336", "desc": "Underperforming & decelerating"},
}


def _render_weekly_heatmap(sector_data: dict[str, pd.DataFrame], rotation: list[dict]):
    """Render a sector performance heatmap with Daily/Weekly/Monthly toggle."""
    from sector_map import SECTOR_INDEX_MAP

    # Timeframe selector
    heatmap_tf = st.selectbox(
        "Timeframe",
        ["Daily (last 10 days)", "Weekly (last 8 weeks)", "Monthly (last 6 months)"],
        index=1,
        key="heatmap_timeframe",
    )

    if "Daily" in heatmap_tf:
        freq = "D"
        periods = 10
    elif "Monthly" in heatmap_tf:
        freq = "ME"
        periods = 6
    else:
        freq = "W-FRI"
        periods = 8

    # Build returns for each sector
    heatmap_data = []

    for sector, idx_symbol in SECTOR_INDEX_MAP.items():
        if idx_symbol not in sector_data:
            continue

        df = sector_data[idx_symbol]
        if df.empty:
            continue

        df_indexed = df.copy().set_index("date")

        if freq == "D":
            # Daily: use last N trading days directly
            close_series = df_indexed["close"].dropna().tail(periods + 1)
            if len(close_series) < periods + 1:
                continue
            returns = close_series.pct_change().dropna().tail(periods) * 100
            date_labels = [d.strftime("%d %b") for d in returns.index]
        elif freq == "ME":
            # Monthly: resample
            monthly_close = df_indexed["close"].resample("ME").last().dropna()
            if len(monthly_close) < periods + 1:
                continue
            returns = monthly_close.pct_change().dropna().tail(periods) * 100
            date_labels = [d.strftime("%b %y") for d in returns.index]
        else:
            # Weekly
            weekly_close = df_indexed["close"].resample("W-FRI").last().dropna()
            if len(weekly_close) < periods + 1:
                continue
            returns = weekly_close.pct_change().dropna().tail(periods) * 100
            date_labels = [d.strftime("%d %b") for d in returns.index]

        heatmap_data.append({
            "sector": sector,
            "returns": returns.tolist(),
            "dates": date_labels,
        })

    if not heatmap_data:
        st.caption("_Insufficient data for heatmap_")
        return

    # Get common date headers from the first sector
    date_headers = heatmap_data[0]["dates"]

    # Build HTML heatmap table
    header_cells = "".join(
        f"<th style='padding:4px 8px;color:#aaa;font-size:0.7rem;font-weight:normal;'>{d}</th>"
        for d in date_headers
    )

    rows_html = ""
    for row in sorted(heatmap_data, key=lambda x: sum(x["returns"]), reverse=True):
        cells = ""
        for ret in row["returns"]:
            if ret >= 3:
                bg = "#1b5e20"
                color = "#4caf50"
            elif ret >= 1.5:
                bg = "#2e7d32"
                color = "#66bb6a"
            elif ret >= 0.5:
                bg = "#1a3a1a"
                color = "#81c784"
            elif ret > -0.5:
                bg = "#2a2a2a"
                color = "#bbb"
            elif ret > -1.5:
                bg = "#3e1a1a"
                color = "#ef9a9a"
            elif ret > -3:
                bg = "#b71c1c"
                color = "#ef5350"
            else:
                bg = "#4a0000"
                color = "#f44336"

            cells += f"<td style='padding:4px 8px;background:{bg};color:{color};text-align:center;font-size:0.8rem;font-weight:bold;'>{ret:+.1f}%</td>"

        rows_html += (
            f"<tr>"
            f"<td style='padding:4px 8px;font-weight:bold;color:#fff;white-space:nowrap;'>{row['sector']}</td>"
            f"{cells}"
            f"</tr>"
        )

    st.markdown(
        f"<div style='overflow-x:auto;'>"
        f"<table style='border-collapse:collapse;width:100%;'>"
        f"<thead><tr><th style='padding:4px 8px;'></th>{header_cells}</tr></thead>"
        f"<tbody>{rows_html}</tbody>"
        f"</table></div>",
        unsafe_allow_html=True,
    )


def render_sector_analysis():
    """Render the Sector Analysis tab with rotation quadrant view."""
    st.markdown("## 📊 Sector Rotation")
    st.caption("RRG-style quadrant analysis — which sectors are leading, improving, weakening, or lagging vs Nifty 50")

    # Fetch and compute (lazy — only when user clicks)
    if "_sector_data_cached" not in st.session_state:
        st.session_state["_sector_data_cached"] = None

    if st.button("🔄 Load Sector Data", key="load_sector_data") or st.session_state["_sector_data_cached"]:
        if not st.session_state["_sector_data_cached"]:
            with st.spinner("Computing sector rotation from Kite data..."):
                sector_data = _fetch_sector_data()
                st.session_state["_sector_data_cached"] = sector_data
        else:
            sector_data = st.session_state["_sector_data_cached"]
    else:
        st.info("Click 'Load Sector Data' to fetch live sector rotation analysis from Kite.")
        return

    if not sector_data:
        st.warning("Could not fetch sector data. Ensure Kite is connected.")
        return

    rotation = _compute_rotation(sector_data)

    if not rotation:
        st.warning("Insufficient data to compute rotation (need 30+ weeks of history).")
        return

    # ═══════════════════════════════════════════════════════
    # QUADRANT SUMMARY (top section)
    # ═══════════════════════════════════════════════════════
    leading = [r for r in rotation if r["quadrant"] == "LEADING"]
    improving = [r for r in rotation if r["quadrant"] == "IMPROVING"]
    weakening = [r for r in rotation if r["quadrant"] == "WEAKENING"]
    lagging = [r for r in rotation if r["quadrant"] == "LAGGING"]

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(
            f"<div style='background:#1b5e20;border-radius:8px;padding:0.8rem;text-align:center;'>"
            f"<div style='font-size:1.5rem;'>🟢</div>"
            f"<div style='font-weight:bold;color:#4caf50;'>LEADING</div>"
            f"<div style='color:#bbb;font-size:0.75rem;'>Outperforming ↑</div>"
            f"<div style='font-size:1.2rem;color:#fff;'>{len(leading)}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            f"<div style='background:#4a3800;border-radius:8px;padding:0.8rem;text-align:center;'>"
            f"<div style='font-size:1.5rem;'>🟡</div>"
            f"<div style='font-weight:bold;color:#ff9800;'>IMPROVING</div>"
            f"<div style='color:#bbb;font-size:0.75rem;'>Momentum turning ↑</div>"
            f"<div style='font-size:1.2rem;color:#fff;'>{len(improving)}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            f"<div style='background:#3e2000;border-radius:8px;padding:0.8rem;text-align:center;'>"
            f"<div style='font-size:1.5rem;'>🟠</div>"
            f"<div style='font-weight:bold;color:#ff5722;'>WEAKENING</div>"
            f"<div style='color:#bbb;font-size:0.75rem;'>Momentum fading ↓</div>"
            f"<div style='font-size:1.2rem;color:#fff;'>{len(weakening)}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )
    with c4:
        st.markdown(
            f"<div style='background:#4a0000;border-radius:8px;padding:0.8rem;text-align:center;'>"
            f"<div style='font-size:1.5rem;'>🔴</div>"
            f"<div style='font-weight:bold;color:#f44336;'>LAGGING</div>"
            f"<div style='color:#bbb;font-size:0.75rem;'>Underperforming ↓</div>"
            f"<div style='font-size:1.2rem;color:#fff;'>{len(lagging)}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )

    st.markdown("")

    # ═══════════════════════════════════════════════════════
    # QUADRANT SCATTER (2×2 grid layout)
    # ═══════════════════════════════════════════════════════
    st.markdown("### Rotation Quadrant")
    st.caption("RSR (→ stronger) vs RSM (↑ accelerating) | Clockwise rotation: Improving → Leading → Weakening → Lagging")

    # Top row: IMPROVING (top-left) | LEADING (top-right)
    st.markdown(
        "<div style='display:grid;grid-template-columns:1fr 1fr;gap:0;border:1px solid #333;border-radius:8px;overflow:hidden;'>",
        unsafe_allow_html=True,
    )

    # Top-left: IMPROVING
    improving_html = "".join(
        f"<div style='padding:2px 0;'><span style='color:#ff9800;font-weight:bold;'>{s['sector']}</span> "
        f"<span style='color:#888;font-size:0.75rem;'>{s['rsr']:.0f}/{s['rsm']:.0f}</span> "
        f"<span style='color:{'#4caf50' if s['today_change']>=0 else '#f44336'};font-size:0.8rem;'>{s['today_change']:+.1f}%</span></div>"
        for s in improving
    ) or "<div style='color:#555;'>—</div>"

    # Top-right: LEADING
    leading_html = "".join(
        f"<div style='padding:2px 0;'><span style='color:#4caf50;font-weight:bold;'>{s['sector']}</span> "
        f"<span style='color:#888;font-size:0.75rem;'>{s['rsr']:.0f}/{s['rsm']:.0f}</span> "
        f"<span style='color:{'#4caf50' if s['today_change']>=0 else '#f44336'};font-size:0.8rem;'>{s['today_change']:+.1f}%</span></div>"
        for s in leading
    ) or "<div style='color:#555;'>—</div>"

    # Bottom-left: LAGGING
    lagging_html = "".join(
        f"<div style='padding:2px 0;'><span style='color:#f44336;font-weight:bold;'>{s['sector']}</span> "
        f"<span style='color:#888;font-size:0.75rem;'>{s['rsr']:.0f}/{s['rsm']:.0f}</span> "
        f"<span style='color:{'#4caf50' if s['today_change']>=0 else '#f44336'};font-size:0.8rem;'>{s['today_change']:+.1f}%</span></div>"
        for s in lagging
    ) or "<div style='color:#555;'>—</div>"

    # Bottom-right: WEAKENING
    weakening_html = "".join(
        f"<div style='padding:2px 0;'><span style='color:#ff5722;font-weight:bold;'>{s['sector']}</span> "
        f"<span style='color:#888;font-size:0.75rem;'>{s['rsr']:.0f}/{s['rsm']:.0f}</span> "
        f"<span style='color:{'#4caf50' if s['today_change']>=0 else '#f44336'};font-size:0.8rem;'>{s['today_change']:+.1f}%</span></div>"
        for s in weakening
    ) or "<div style='color:#555;'>—</div>"

    st.markdown(
        f"<div style='display:grid;grid-template-columns:1fr 1fr;gap:0;border:1px solid #444;border-radius:8px;overflow:hidden;'>"
        # Top row
        f"<div style='background:#2a2200;padding:1rem;border-right:1px solid #444;border-bottom:1px solid #444;'>"
        f"<div style='font-weight:bold;color:#ff9800;margin-bottom:0.5rem;font-size:0.9rem;'>🟡 IMPROVING</div>"
        f"<div style='font-size:0.8rem;color:#bbb;margin-bottom:0.4rem;'>RSR&lt;100 RSM≥100</div>"
        f"{improving_html}</div>"
        f"<div style='background:#0a2e0a;padding:1rem;border-bottom:1px solid #444;'>"
        f"<div style='font-weight:bold;color:#4caf50;margin-bottom:0.5rem;font-size:0.9rem;'>🟢 LEADING</div>"
        f"<div style='font-size:0.8rem;color:#bbb;margin-bottom:0.4rem;'>RSR≥100 RSM≥100</div>"
        f"{leading_html}</div>"
        # Bottom row
        f"<div style='background:#2a0000;padding:1rem;border-right:1px solid #444;'>"
        f"<div style='font-weight:bold;color:#f44336;margin-bottom:0.5rem;font-size:0.9rem;'>🔴 LAGGING</div>"
        f"<div style='font-size:0.8rem;color:#bbb;margin-bottom:0.4rem;'>RSR&lt;100 RSM&lt;100</div>"
        f"{lagging_html}</div>"
        f"<div style='background:#2a1500;padding:1rem;'>"
        f"<div style='font-weight:bold;color:#ff5722;margin-bottom:0.5rem;font-size:0.9rem;'>🟠 WEAKENING</div>"
        f"<div style='font-size:0.8rem;color:#bbb;margin-bottom:0.4rem;'>RSR≥100 RSM&lt;100</div>"
        f"{weakening_html}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    # ═══════════════════════════════════════════════════════
    # CLICKABLE QUADRANT DRILLDOWNS (inside the 2x2 grid)
    # ═══════════════════════════════════════════════════════
    st.markdown("---")
    st.markdown("### Sector Quadrants")
    st.caption("Click any sector within the quadrant for details")

    # Top row: IMPROVING (left) | LEADING (right)
    top_left, top_right = st.columns(2)

    with top_left:
        st.markdown(
            f"<div style='background:#2a2200;border-radius:8px 0 0 0;padding:0.6rem;border:1px solid #444;min-height:60px;'>"
            f"<span style='font-weight:bold;color:#ff9800;'>🟡 IMPROVING</span>"
            f"<span style='color:#888;font-size:0.75rem;'> (RSR&lt;100, RSM≥100)</span>"
            f"</div>",
            unsafe_allow_html=True,
        )
        if improving:
            for s in improving:
                chg_color = "#4caf50" if s["today_change"] >= 0 else "#f44336"
                with st.expander(f"{s['sector']} — {s['today_change']:+.1f}%"):
                    st.markdown(f"**RSR:** {s['rsr']:.1f} | **RSM:** {s['rsm']:.1f}")
                    if s["transition"]:
                        st.markdown(f"↗ Just moved from **{s['prev_quadrant']}**")
                    st.caption("*Momentum turning up — early rotation entry*")
                    recs = _get_sector_recommendations(s["sector"])
                    if recs:
                        st.markdown("**Picks:**")
                        for r in recs:
                            v_icon = "✅" if r["verdict"] == "TAKE TRADE" else "⏳"
                            entry_str = f" | Entry ₹{r['entry']}" if r["entry"] else ""
                            st.markdown(f"{v_icon} **{r['symbol']}** — {r['score']}/10 | {r['pattern']}{entry_str}")
                    else:
                        st.caption("_No recommendations_")
        else:
            st.caption("_No sectors_")

    with top_right:
        st.markdown(
            f"<div style='background:#0a2e0a;border-radius:0 8px 0 0;padding:0.6rem;border:1px solid #444;min-height:60px;'>"
            f"<span style='font-weight:bold;color:#4caf50;'>🟢 LEADING</span>"
            f"<span style='color:#888;font-size:0.75rem;'> (RSR≥100, RSM≥100)</span>"
            f"</div>",
            unsafe_allow_html=True,
        )
        if leading:
            for s in leading:
                chg_color = "#4caf50" if s["today_change"] >= 0 else "#f44336"
                with st.expander(f"{s['sector']} — {s['today_change']:+.1f}%"):
                    st.markdown(f"**RSR:** {s['rsr']:.1f} | **RSM:** {s['rsm']:.1f}")
                    st.caption("*Outperforming & accelerating — momentum trades*")
                    recs = _get_sector_recommendations(s["sector"])
                    if recs:
                        st.markdown("**Picks:**")
                        for r in recs:
                            v_icon = "✅" if r["verdict"] == "TAKE TRADE" else "⏳"
                            entry_str = f" | Entry ₹{r['entry']}" if r["entry"] else ""
                            st.markdown(f"{v_icon} **{r['symbol']}** — {r['score']}/10 | {r['pattern']}{entry_str}")
                    else:
                        st.caption("_No recommendations_")
        else:
            st.caption("_No sectors_")

    # Bottom row: LAGGING (left) | WEAKENING (right)
    bot_left, bot_right = st.columns(2)

    with bot_left:
        st.markdown(
            f"<div style='background:#2a0000;border-radius:0 0 0 8px;padding:0.6rem;border:1px solid #444;min-height:60px;'>"
            f"<span style='font-weight:bold;color:#f44336;'>🔴 LAGGING</span>"
            f"<span style='color:#888;font-size:0.75rem;'> (RSR&lt;100, RSM&lt;100)</span>"
            f"</div>",
            unsafe_allow_html=True,
        )
        if lagging:
            for s in lagging:
                chg_color = "#4caf50" if s["today_change"] >= 0 else "#f44336"
                with st.expander(f"{s['sector']} — {s['today_change']:+.1f}%"):
                    st.markdown(f"**RSR:** {s['rsr']:.1f} | **RSM:** {s['rsm']:.1f}")
                    st.caption("*Underperforming — avoid new longs*")
                    recs = _get_sector_recommendations(s["sector"])
                    if recs:
                        st.markdown("**Picks:** ⚠️ counter-rotation risk")
                        for r in recs:
                            v_icon = "✅" if r["verdict"] == "TAKE TRADE" else "⏳"
                            st.markdown(f"{v_icon} **{r['symbol']}** — {r['score']}/10 | {r['pattern']}")
                    else:
                        st.caption("_No recommendations_")
        else:
            st.caption("_No sectors_")

    with bot_right:
        st.markdown(
            f"<div style='background:#2a1500;border-radius:0 0 8px 0;padding:0.6rem;border:1px solid #444;min-height:60px;'>"
            f"<span style='font-weight:bold;color:#ff5722;'>🟠 WEAKENING</span>"
            f"<span style='color:#888;font-size:0.75rem;'> (RSR≥100, RSM&lt;100)</span>"
            f"</div>",
            unsafe_allow_html=True,
        )
        if weakening:
            for s in weakening:
                chg_color = "#4caf50" if s["today_change"] >= 0 else "#f44336"
                with st.expander(f"{s['sector']} — {s['today_change']:+.1f}%"):
                    st.markdown(f"**RSR:** {s['rsr']:.1f} | **RSM:** {s['rsm']:.1f}")
                    if s["transition"]:
                        st.markdown(f"↘ Just moved from **{s['prev_quadrant']}**")
                    st.caption("*Momentum fading — tighten stops, book profits*")
                    recs = _get_sector_recommendations(s["sector"])
                    if recs:
                        st.markdown("**Picks:** ⚠️ sector fading")
                        for r in recs:
                            v_icon = "✅" if r["verdict"] == "TAKE TRADE" else "⏳"
                            st.markdown(f"{v_icon} **{r['symbol']}** — {r['score']}/10 | {r['pattern']}")
                    else:
                        st.caption("_No recommendations_")
        else:
            st.caption("_No sectors_")

    # ═══════════════════════════════════════════════════════
    # WEEKLY SECTOR HEATMAP
    # ═══════════════════════════════════════════════════════
    st.markdown("---")
    st.markdown("### 🗺️ Weekly Heatmap")
    st.caption("Sector performance over last 8 weeks — green = positive, red = negative")

    _render_weekly_heatmap(sector_data, rotation)

    # ═══════════════════════════════════════════════════════
    # ACTIONABLE INSIGHT
    # ═══════════════════════════════════════════════════════
    st.markdown("---")
    st.markdown("### 💡 Trading Insight")

    # Highlight: IMPROVING sectors with TAKE TRADE picks = sweet spot
    improving_with_picks = [
        s for s in rotation
        if s["quadrant"] == "IMPROVING" and any(
            r["verdict"] == "TAKE TRADE" for r in _get_sector_recommendations(s["sector"])
        )
    ]
    leading_with_picks = [
        s for s in rotation
        if s["quadrant"] == "LEADING" and any(
            r["verdict"] == "TAKE TRADE" for r in _get_sector_recommendations(s["sector"])
        )
    ]

    if improving_with_picks:
        st.success("**IMPROVING sectors with TAKE TRADE picks** (early rotation entry):")
        for s in improving_with_picks:
            recs = [r for r in _get_sector_recommendations(s["sector"]) if r["verdict"] == "TAKE TRADE"]
            stocks = ", ".join(f"{r['symbol']} ({r['score']}/10)" for r in recs[:5])
            st.markdown(f"• **{s['sector']}** (RSR {s['rsr']:.0f}, RSM {s['rsm']:.0f}) → {stocks}")
        st.caption("Improving sectors may outperform in coming weeks — early rotation opportunity.")

    if leading_with_picks:
        st.info("**LEADING sectors with TAKE TRADE picks** (momentum trades):")
        for s in leading_with_picks:
            recs = [r for r in _get_sector_recommendations(s["sector"]) if r["verdict"] == "TAKE TRADE"]
            stocks = ", ".join(f"{r['symbol']} ({r['score']}/10)" for r in recs[:5])
            st.markdown(f"• **{s['sector']}** (RSR {s['rsr']:.0f}, RSM {s['rsm']:.0f}) → {stocks}")

    # Warn about lagging sector picks
    lagging_with_picks = [
        s for s in rotation
        if s["quadrant"] == "LAGGING" and any(
            r["verdict"] == "TAKE TRADE" for r in _get_sector_recommendations(s["sector"])
        )
    ]
    if lagging_with_picks:
        st.warning("**⚠️ LAGGING sectors with TAKE TRADE picks** (counter-rotation — higher risk):")
        for s in lagging_with_picks:
            recs = [r for r in _get_sector_recommendations(s["sector"]) if r["verdict"] == "TAKE TRADE"]
            stocks = ", ".join(r["symbol"] for r in recs[:5])
            st.markdown(f"• **{s['sector']}** ({s['today_change']:+.1f}% today) → {stocks}")
        st.caption("These stocks are fighting their sector trend. Consider reduced position size or waiting.")

    if not improving_with_picks and not leading_with_picks:
        st.info("No TAKE TRADE picks in LEADING or IMPROVING sectors currently. Sector alignment is weak — consider waiting for rotation setup.")
