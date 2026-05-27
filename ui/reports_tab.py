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
        ["Take Trade + Wait (PDF)", "Full Results (CSV)"],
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
