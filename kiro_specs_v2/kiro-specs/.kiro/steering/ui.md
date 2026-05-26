# UI Steering — Trading Analysis App v4

These rules apply to every UI file Kiro generates. Never violate these.

---

## Theme

- Background: #0e1117 (near black) — never use white or light backgrounds
- Surface/cards: #161b27 (dark grey)
- Border: #2a2d35
- Positive numbers (price up, profit): #22c55e (green)
- Negative numbers (price down, loss): #ef4444 (red)
- Neutral/amber: #f59e0b
- Accent/blue: #3b82f6
- Text primary: #e2e8f0
- Text secondary: #64748b
- Font for prices and indicators: monospace
- Never use Streamlit default theme

## Streamlit Config

Always set at the top of app.py:
```python
st.set_page_config(
    page_title="TradeAI v4",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)
```

Always apply dark theme via st.markdown custom CSS.

---

## Tab Order (never change this)

1. Watchlist (always default — shown first)
2. Scanner
3. Take Trade
4. Wait
5. Journal
6. Position Sizing
7. Reports

---

## Top Bar (always present)

Must always show:
- App name: TradeAI v4
- Nifty 50 direction chip: BULLISH (green) / BEARISH (red) / FLAT (grey)
- BankNifty direction chip
- VIX value
- Kite connection status dot (green = connected, red = disconnected)
- Refresh button
- Alerts button

---

## Market Context Banner (always present below tabs)

- Show BULLISH / BEARISH / FLAT with Nifty level
- Show FII/DII flows when available
- Green background for BULLISH, red for BEARISH, grey for FLAT

---

## Verdict Pills (always use these exact styles)

```python
# TAKE TRADE — green
'<span style="background:#052e16;color:#22c55e;padding:2px 8px;border-radius:4px;font-weight:bold;border:1px solid #166534">✅ TAKE TRADE</span>'

# WAIT — amber
'<span style="background:#451a03;color:#f59e0b;padding:2px 8px;border-radius:4px;font-weight:bold;border:1px solid #92400e">⏳ WAIT</span>'

# SKIP — grey
'<span style="background:#1a1f2e;color:#475569;padding:2px 8px;border-radius:4px;font-weight:bold;border:1px solid #2a2d35">❌ SKIP</span>'
```

---

## Score Display

```python
# Score >= 7: green
# Score 5-6: amber
# Score < 5: red
score_color = "#22c55e" if score >= 7 else "#f59e0b" if score >= 5 else "#ef4444"
```

---

## Watchlist Row Format

Each row must show in this order:
1. Symbol (bold) + sector name (small, muted)
2. Sparkline (7 bars showing last 7 closes) + volume bar (% of avg)
3. LTP (₹price)
4. % change (green if positive, red if negative)
5. RSI value (colour-coded: green 50-70, amber 70-80, red >80 or <40)
6. Verdict pill

---

## Sonnet Card Format

Always in this exact order — never reorder:
1. Header row: symbol, CMP, bias, score, verdict, phase badge
2. Summary banner (st.info) — trader reads this first
3. Three columns: Pattern/Indicators | Volume/Levels | Trade Setup
4. Warning (st.warning) if caution field is not empty

The summary banner must always appear before any indicator data.

---

## Sidebar (always present)

Two sections:
1. Open positions — each with symbol, avg price, CMP, P&L%, coloured progress bar
2. Live news feed — each item with colour-coded tag (stock-specific green, macro blue, alert amber)

---

## Prices

- Always show Indian rupee symbol: ₹
- Never show $ for Indian stock prices
- Format: ₹2,847.50 (comma-separated, 2 decimal places)

---

## Error Handling in UI

- Never show raw Python tracebacks to user
- Show user-friendly error messages in st.error()
- Always include the stock symbol in error messages
- Log full error to terminal with print()

---

## General Rules

- Never use st.experimental_rerun() — use st.rerun()
- Never hardcode API keys in UI files — always read from environment or session state
- Always use st.session_state for storing scan results between interactions
- Test mode checkbox must always be visible before running scan
- Cost estimate must always show before running scan
- Run Analysis button disabled until CSV is uploaded and API key is set
