"""
Reports Tab — download scan results as PDF or CSV.
"""

import tempfile
from datetime import date

import streamlit as st


def render_reports():
    """Render the reports tab with export options."""
    st.header("📋 Reports")

    if "scan_results" not in st.session_state or not st.session_state.scan_results:
        st.info("Run a scan first to generate reports.")
        return

    results = st.session_state.scan_results
    sonnet_results = st.session_state.get("sonnet_results", {})

    # Summary
    total = len(results)
    take_trade = {s: r for s, r in results.items() if r.get("verdict") == "TAKE TRADE"}
    wait = {s: r for s, r in results.items() if r.get("verdict") == "WAIT"}

    st.markdown(f"**Scan date:** {date.today().isoformat()}")
    st.markdown(f"**Total scanned:** {total} | ✅ Take Trade: {len(take_trade)} | ⏳ Wait: {len(wait)}")

    st.divider()

    # Report type selection
    report_type = st.radio(
        "Report type:",
        ["Take Trade + Wait (PDF)", "Full Results (CSV)", "Haiku Weekly Review"],
        horizontal=True,
    )

    st.divider()

    # ---------------------------------------------------------------------------
    # CSV Export
    # ---------------------------------------------------------------------------

    if "CSV" in report_type:
        st.subheader("📄 CSV Export — All Stocks")

        from reports import export_to_csv

        csv_data = export_to_csv(results, sonnet_results)

        st.download_button(
            label="⬇️ Download CSV",
            data=csv_data,
            file_name=f"scan_results_{date.today().isoformat()}.csv",
            mime="text/csv",
            type="primary",
        )

        # Preview
        st.text_area("Preview (first 2000 chars):", csv_data[:2000], height=300)

    # ---------------------------------------------------------------------------
    # PDF Export
    # ---------------------------------------------------------------------------

    else:
        st.subheader("📄 PDF Export — Take Trade + Wait")

        from reports import generate_pdf

        if st.button("📄 Generate PDF", type="primary"):
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                success = generate_pdf(results, sonnet_results, tmp.name)

                if success:
                    with open(tmp.name, "rb") as f:
                        pdf_data = f.read()

                    st.download_button(
                        label="⬇️ Download PDF",
                        data=pdf_data,
                        file_name=f"scan_report_{date.today().isoformat()}.pdf",
                        mime="application/pdf",
                    )
                    st.success(f"PDF generated — {len(pdf_data):,} bytes")
                else:
                    st.error("PDF generation failed. Check logs for details.")

    # ---------------------------------------------------------------------------
    # Haiku Weekly Review
    # ---------------------------------------------------------------------------

    if "Weekly Review" in report_type:
        st.subheader("🔍 Haiku Weekly Review")
        st.caption("Adjustment audit: demotions, rejections, and boundary crosses from the last 7 days")

        _render_haiku_review()


def _render_haiku_review():
    """Render the Haiku adjustment review report."""
    import json
    import sqlite3
    from datetime import date, timedelta
    from pathlib import Path

    db_path = Path(__file__).parent.parent / "journal" / "trading_journal.db"

    try:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row

        cutoff = (date.today() - timedelta(days=7)).isoformat()
        rows = conn.execute(
            """SELECT symbol, scan_date, haiku_score, haiku_verdict, haiku_result
               FROM scan_history
               WHERE scan_date >= ? AND haiku_result IS NOT NULL
               ORDER BY scan_date DESC""",
            (cutoff,),
        ).fetchall()
        conn.close()
    except Exception as e:
        st.error(f"Could not load scan history: {e}")
        return

    if not rows:
        st.info("No scan data from the last 7 days.")
        return

    # Parse haiku_result JSON for each row
    adjustments = []
    rejections = []
    boundary_crosses = []
    demotions = []

    for row in rows:
        try:
            haiku = json.loads(row["haiku_result"]) if row["haiku_result"] else {}
        except (json.JSONDecodeError, TypeError):
            continue

        sym = row["symbol"]
        scan_date = row["scan_date"]
        adjustment = haiku.get("adjustment", 0)
        reason_category = haiku.get("reason_category", "")
        adjustment_reason = haiku.get("adjustment_reason", "")
        rejected = haiku.get("adjustment_rejected", False)
        boundary = haiku.get("boundary_cross", False)
        promotion_blocked = haiku.get("boundary_promotion_blocked", False)
        reject_reason = haiku.get("adjustment_reject_reason", "")

        if adjustment != 0:
            adjustments.append({
                "symbol": sym,
                "date": scan_date,
                "adjustment": adjustment,
                "category": reason_category,
                "reason": adjustment_reason,
                "rejected": rejected,
                "reject_reason": reject_reason,
            })

        if rejected:
            rejections.append({
                "symbol": sym,
                "date": scan_date,
                "category": reason_category,
                "reason": adjustment_reason,
                "reject_reason": reject_reason,
            })

        if boundary:
            boundary_crosses.append({
                "symbol": sym,
                "date": scan_date,
                "adjustment": adjustment,
                "category": reason_category,
                "reason": adjustment_reason,
                "verdict": haiku.get("verdict", "?"),
            })

        if adjustment < 0 and not rejected and boundary:
            demotions.append({
                "symbol": sym,
                "date": scan_date,
                "adjustment": adjustment,
                "category": reason_category,
                "reason": adjustment_reason,
            })

    # ─── SUMMARY STATS ───
    total_scanned = len(rows)
    total_adjustments = len(adjustments)
    total_rejections = len(rejections)
    total_boundary = len(boundary_crosses)
    total_demotions = len(demotions)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Scanned (7d)", total_scanned)
    c2.metric("Adjustments", total_adjustments)
    c3.metric("Rejected", total_rejections, help="Invalid category or indicator vocab")
    c4.metric("Boundary crosses", total_boundary)

    st.markdown("")

    # ─── DEMOTIONS (most actionable) ───
    if demotions:
        st.markdown("### ⚠️ Haiku Demotions")
        st.caption("Stocks demoted from SONNET_REVIEW → WATCH by Haiku's negative adjustment")

        for d in demotions:
            st.markdown(
                f"**{d['symbol']}** ({d['date']}) — adjustment {d['adjustment']:+d} "
                f"[{d['category']}]: _{d['reason']}_"
            )
        st.markdown("")
    else:
        st.caption("✅ No demotions this week")

    # ─── REJECTIONS (enforcement working) ───
    if rejections:
        st.markdown("### 🚫 Rejected Adjustments")
        st.caption("Haiku tried to adjust but enforcement blocked it")

        for r in rejections:
            st.markdown(
                f"**{r['symbol']}** ({r['date']}) — "
                f"tried [{r['category'] or 'MISSING'}]: _{r['reason'][:80]}_"
            )
            st.caption(f"  → Blocked: {r['reject_reason']}")
        st.markdown("")

        # Category breakdown
        from collections import Counter
        cat_counts = Counter(r.get("category", "MISSING") for r in rejections)
        st.markdown("**Rejection by category:**")
        for cat, count in cat_counts.most_common():
            st.markdown(f"- {cat or 'MISSING'}: {count}")
    else:
        st.caption("✅ No rejections this week (Haiku staying within bounds)")

    # ─── ALL ADJUSTMENTS LOG ───
    if adjustments:
        with st.expander(f"📋 All adjustments this week ({total_adjustments})", expanded=False):
            for a in adjustments:
                status = "🚫 REJECTED" if a["rejected"] else "✅ APPLIED"
                st.markdown(
                    f"{status} **{a['symbol']}** ({a['date']}) — "
                    f"{a['adjustment']:+d} [{a['category'] or '?'}]: {a['reason'][:60]}"
                )

    # ─── HEALTH INDICATORS ───
    st.markdown("---")
    st.markdown("### 📊 Enforcement Health")

    if total_adjustments > 0:
        rejection_rate = total_rejections / total_adjustments * 100
        st.markdown(f"- **Rejection rate:** {rejection_rate:.0f}% ({total_rejections}/{total_adjustments})")
        if rejection_rate > 50:
            st.warning("⚠️ High rejection rate — Haiku frequently attempts invalid adjustments. Prompt may need tightening.")
        elif rejection_rate == 0 and total_adjustments > 5:
            st.info("ℹ️ Zero rejections with active adjustments — enforcement regex may be too loose.")
        else:
            st.success("✅ Enforcement operating normally.")
    else:
        st.caption("No adjustments attempted — Haiku is structurally muted (all categories dormant) or no stocks reached Haiku this week.")
