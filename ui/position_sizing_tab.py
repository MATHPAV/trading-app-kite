"""
Position Sizing Tab — calculate optimal position size based on risk parameters.
"""

import streamlit as st
import config


def render_position_sizing():
    """Render the position sizing calculator."""
    st.header("📐 Position Sizing")

    # ---------------------------------------------------------------------------
    # Capital parameters (read-only)
    # ---------------------------------------------------------------------------

    st.markdown("#### Capital Parameters")
    col1, col2, col3 = st.columns(3)
    col1.metric("Total Capital", f"₹{config.CAPITAL:,.0f}")
    col2.metric("Max Per Position (15%)", f"₹{config.MAX_POSITION_VALUE:,.0f}")
    col3.metric("Max Risk Per Trade (1%)", f"₹{config.MAX_RISK_PER_TRADE:,.0f}")

    st.divider()

    # ---------------------------------------------------------------------------
    # User inputs
    # ---------------------------------------------------------------------------

    st.markdown("#### Trade Parameters")

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        entry_price = st.number_input(
            "Entry Price (₹)", min_value=0.0, value=0.0, step=0.5, format="%.2f"
        )
    with col2:
        stop_loss = st.number_input(
            "Stop Loss (₹)", min_value=0.0, value=0.0, step=0.5, format="%.2f"
        )
    with col3:
        target_1 = st.number_input(
            "Target 1 (₹)", min_value=0.0, value=0.0, step=0.5, format="%.2f"
        )
    with col4:
        target_2 = st.number_input(
            "Target 2 (₹, optional)", min_value=0.0, value=0.0, step=0.5, format="%.2f"
        )

    # ---------------------------------------------------------------------------
    # Auto-calculated outputs
    # ---------------------------------------------------------------------------

    if entry_price > 0 and stop_loss > 0 and entry_price > stop_loss:
        st.divider()
        st.markdown("#### 📊 Calculated Position")

        risk_per_share = entry_price - stop_loss

        # Quantity = min(max_position / entry, max_risk / risk_per_share)
        qty_by_position = int(config.MAX_POSITION_VALUE / entry_price)
        qty_by_risk = int(config.MAX_RISK_PER_TRADE / risk_per_share)
        quantity = min(qty_by_position, qty_by_risk)

        trade_value = quantity * entry_price
        max_loss = quantity * risk_per_share
        risk_to_capital_pct = (max_loss / config.CAPITAL) * 100

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Quantity", f"{quantity:,}")
        col2.metric("Trade Value", f"₹{trade_value:,.0f}")
        col3.metric("Max Loss", f"₹{max_loss:,.0f}")
        col4.metric("Risk to Capital", f"{risk_to_capital_pct:.2f}%")

        # R:R ratio
        if target_1 > entry_price:
            rr_t1 = (target_1 - entry_price) / risk_per_share
            potential_profit_t1 = quantity * (target_1 - entry_price)

            col1, col2, col3 = st.columns(3)
            col1.metric("R:R (T1)", f"1:{rr_t1:.1f}")
            col2.metric("Potential Profit (T1)", f"₹{potential_profit_t1:,.0f}")

            if target_2 > 0 and target_2 > entry_price:
                rr_t2 = (target_2 - entry_price) / risk_per_share
                potential_profit_t2 = quantity * (target_2 - entry_price)
                col3.metric("R:R (T2)", f"1:{rr_t2:.1f}")

        # Warning if risk > 1%
        if risk_to_capital_pct > 1.0:
            st.warning(f"⚠️ Risk ({risk_to_capital_pct:.2f}%) exceeds 1% of capital!")

        # Summary
        st.divider()
        st.markdown("#### 📋 Trade Summary")
        st.code(
            f"Symbol: [Enter symbol]\n"
            f"Entry: ₹{entry_price:.2f}\n"
            f"SL: ₹{stop_loss:.2f} (risk: ₹{risk_per_share:.2f}/share)\n"
            f"T1: ₹{target_1:.2f}\n"
            f"T2: ₹{target_2:.2f}\n"
            f"Quantity: {quantity}\n"
            f"Trade Value: ₹{trade_value:,.0f}\n"
            f"Max Loss: ₹{max_loss:,.0f}\n"
            f"R:R: 1:{rr_t1:.1f}" if target_1 > entry_price else "",
            language=None,
        )

        # Copy to journal button
        if st.button("📝 Copy to Journal", type="secondary"):
            st.session_state.prefill_journal = {
                "entry_price": entry_price,
                "sl": stop_loss,
                "t1": target_1,
                "t2": target_2,
                "quantity": quantity,
            }
            st.info("Values copied! Switch to Journal tab to log the trade.")

    elif entry_price > 0 and stop_loss > 0 and entry_price <= stop_loss:
        st.error("❌ Entry price must be above Stop Loss for a long trade.")
    else:
        st.info("Enter Entry Price and Stop Loss to calculate position size.")
