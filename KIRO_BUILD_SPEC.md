---
# KIRO Build Specification
# Trading App Kite v4 — Phase 4: Filter Builder & Live Market Tracking
# Build with KIRO to automate development

project:
  name: trading-app-kite-phase-4
  version: v4.0
  phase: filter-builder-and-live-tracking
  created: 2026-05-27
  status: requirements-ready

metadata:
  total_modules: 3
  estimated_hours: 12-16
  complexity: medium
  priority: critical

---

# OVERVIEW

The app needs TWO critical features:

1. **Flexible Filter Builder** (POST-market hours)
   - User creates custom filters (no hardcoding)
   - Runs on Nifty 500 data
   - Produces shortlist for AI scanner
   
2. **Live Market Tracking** (DURING market hours)
   - Monitor trades logged in journal
   - Real-time alerts via Telegram
   - SL/Target hit detection
   - Hold/Add/Exit recommendations

---

# MODULE 1: FLEXIBLE FILTER BUILDER

## Purpose
Allow users to create custom stock filters dynamically (like Chartink).
NO hardcoded filters. User defines logic via UI.

## Requirements

### 1.1 Filter Builder UI (ui/filter_builder_tab.py)

**Components:**
- Filter name input
- Add criteria button (+ symbol)
- Criteria rows (removable)
- Save/Delete/Export buttons
- Preview filtered stocks button

**Each Criteria Row Has:**
- Field selector (dropdown):
  * Daily Close
  * Daily Open
  * Daily High
  * Daily Low
  * Daily Volume
  * RSI (14)
  * EMA (9, 20, 50, 200)
  * MACD
  * Bollinger Band Position
  * Market Cap
  * % Change
  * Custom formula
  
- Operator selector (dropdown):
  * Greater than (>)
  * Less than (<)
  * Equal to (=)
  * Greater than or equal to (>=)
  * Less than or equal to (<=)
  * Not equal to (!=)
  * Contains (for text)
  
- Value input (text/number)

- Logic operator (AND / OR) — between criteria

**Functionality:**
- User can add unlimited criteria
- User can set AND/OR logic between criteria
- Preview: Show how many stocks pass
- Save filter as preset (JSON)
- Load saved filters
- Delete filters
- Export filters to JSON (backup)

**UI Flow:**
```
1. Click "Create New Filter"
2. Enter filter name: "Breakout Stocks"
3. Add Criteria 1: Daily Close > Daily SMA(50)
4. + AND
5. Add Criteria 2: Volume > 500000
6. + AND
7. Add Criteria 3: RSI >= 50
8. Click "Preview" → Shows X stocks pass
9. Click "Save Filter"
10. Filter appears in "My Filters" list
```

### 1.2 Filter Engine Enhancement (filters/filter_engine.py)

**Input:** 
- User-defined filter JSON
- Nifty 500 OHLCV data

**Process:**
- Parse filter criteria (field, operator, value, logic)
- Evaluate each stock against criteria
- Support AND/OR logic
- Handle missing data gracefully

**Output:**
- List of stocks passing all criteria
- Count of passed stocks
- Execution time

**Code Location:** `filters/filter_engine.py`

**Function Signature:**
```python
def apply_user_filter(ohlcv_data: dict, filter_spec: dict) -> dict:
    """
    Apply user-defined filter to OHLCV data
    
    Args:
        ohlcv_data: {symbol: DataFrame with OHLCV}
        filter_spec: {
            'name': 'Breakout Stocks',
            'criteria': [
                {'field': 'Close', 'operator': '>', 'value': 100, 'logic': 'AND'},
                {'field': 'Volume', 'operator': '>', 'value': 500000}
            ]
        }
    
    Returns:
        {
            'passed': ['RELIANCE', 'TCS', ...],
            'failed': ['INFY', ...],
            'count': 47,
            'execution_time': 2.3
        }
    """
```

### 1.3 Filter Storage (config/custom_filters.json)

**Format:**
```json
{
  "filters": {
    "Breakout Stocks": {
      "name": "Breakout Stocks",
      "created": "2026-05-27T10:30:00",
      "last_used": "2026-05-27T15:30:00",
      "criteria": [
        {
          "field": "Close",
          "operator": ">",
          "value": 100,
          "logic": "AND"
        },
        {
          "field": "Volume",
          "operator": ">",
          "value": 500000,
          "logic": "AND"
        },
        {
          "field": "RSI",
          "operator": ">=",
          "value": 50
        }
      ]
    }
  }
}
```

---

# MODULE 2: LIVE MARKET TRACKING

## Purpose
Monitor trades logged in journal during market hours (9:15 AM - 3:30 PM).
Alert user when SL/Target/nearby conditions met.

## Requirements

### 2.1 Live Monitor Service (monitor/live_market_monitor.py)

**Input:**
- List of open trades from journal
- Live price data from Kite WebSocket

**Process:**
- Connect to KiteTicker WebSocket
- Stream live prices for logged stocks
- Check each stock:
  * Is price <= SL? (URGENT alert)
  * Is price == T1? (Target hit)
  * Is price == T2? (Target hit)
  * Is price within 1% of SL? (Warning)
  * Volume spike? (>2x average)
  
**Output:**
- Real-time alerts (send to Telegram)
- Update journal with live P&L
- Log all price movements

**Code Location:** `monitor/live_market_monitor.py`

**Function Signature:**
```python
class LiveMarketMonitor:
    def __init__(self):
        self.kite = KiteHandler()
        self.journal_db = JournalDB()
        self.telegram_bot = TelegramBot()
    
    def start_monitoring(self):
        """
        Start monitoring all open positions
        Runs during market hours (9:15 AM - 3:30 PM)
        """
    
    def check_sl_hit(self, position, current_price):
        """Check if SL crossed"""
        
    def check_target_hit(self, position, current_price):
        """Check if T1 or T2 hit"""
        
    def check_warning_conditions(self, position, current_price):
        """Check if price approaching SL (1% margin)"""
        
    def send_alert(self, alert_type, position, price):
        """Send Telegram alert"""
```

### 2.2 Alert Manager (alerts/live_alerts.py)

**Alert Types:**

1. **SL HIT (URGENT)**
   ```
   🚨 SL HIT - RELIANCE
   CMP: Rs. 2445
   SL: Rs. 2450
   Entry: Rs. 2500
   Loss: -Rs. 5,500
   
   ACTION REQUIRED IMMEDIATELY
   ```

2. **TARGET HIT**
   ```
   ✅ TARGET 1 HIT - RELIANCE
   CMP: Rs. 2600
   T1: Rs. 2600
   Entry: Rs. 2500
   Profit: +Rs. 10,000
   
   Move SL to entry or take profit
   ```

3. **WARNING (Approaching SL)**
   ```
   ⚠️ WARNING - RELIANCE
   Price: Rs. 2459
   SL: Rs. 2450 (within 1%)
   Entry: Rs. 2500
   P&L: -Rs. 4,100
   
   Monitor closely
   ```

4. **VOLUME SPIKE**
   ```
   📊 VOLUME SPIKE - RELIANCE
   Volume: 5.2M (2.1x average)
   Price: Rs. 2480
   Entry: Rs. 2500
   
   Watch for breakout
   ```

**Code Location:** `alerts/live_alerts.py`

### 2.3 Journal Live Update (journal/journal_db.py enhancement)

**Add Fields to Trade Record:**
```python
{
    'id': 1,
    'symbol': 'RELIANCE',
    'entry_price': 2500,
    'entry_date': '2026-05-28',
    'sl': 2450,
    't1': 2600,
    't2': 2700,
    'quantity': 100,
    'pattern': 'Breakout',
    
    # NEW LIVE TRACKING FIELDS:
    'live_current_price': 2480,        # Updated real-time
    'live_pnl': -2000,                 # P&L based on current price
    'live_pnl_pct': -0.4,              # P&L %
    'last_price_update': '2026-05-28T10:30:45',
    'status': 'OPEN',                  # OPEN / SL_HIT / T1_HIT / T2_HIT
    'closed_price': None,              # When closed
    'closed_at': None,
    'outcome': None                    # SL_HIT / T1 / T2
}
```

**Enhancement Functions:**
```python
def update_live_prices(self, symbol, current_price, timestamp):
    """Update all open trades for symbol with live price"""
    
def get_open_positions_with_live_data(self):
    """Return open positions with real-time P&L"""
    
def close_trade(self, trade_id, closed_price, outcome):
    """Mark trade as closed (SL/T1/T2)"""
```

---

# MODULE 3: STREAMLIT UI INTEGRATION

## New Tabs Needed

### 3.1 Filter Builder Tab (ui/filter_builder_tab.py)

**UI Layout:**
```
Header: "🔧 Custom Filters"

SECTION 1: My Filters (Expandable List)
  Filter 1: Breakout Stocks
    - Active toggle
    - Edit button
    - Delete button
    - Last used: 2026-05-27 15:30

SECTION 2: Create New Filter
  Filter Name: [text input]
  
  Criteria Builder:
  [Field dropdown] [Operator dropdown] [Value input] [+ AND/OR] [Delete]
  [Field dropdown] [Operator dropdown] [Value input] [Delete]
  
  [+ Add Criteria] button
  
  [Preview] button → Shows "47 stocks pass this filter"
  
  [Save Filter] button
  
SECTION 3: Standard Filters
  - EMA Trend
  - Volume Breakout
  - RSI Momentum
  - etc. (pre-built for reference)
```

**Interactions:**
- User clicks "+ Add Criteria"
- New row appears
- User selects field, operator, value
- User can add multiple criteria
- AND/OR logic between criteria
- Click "Preview" → Real-time count
- Click "Save" → Stored in JSON

### 3.2 Live Monitor Tab (ui/live_monitor_tab.py)

**UI Layout:**
```
Header: "📊 Live Market Monitor"

Status: MARKET HOURS (9:15 AM - 3:30 PM)
Last update: 2 seconds ago

OPEN POSITIONS:
Position 1: RELIANCE
  Entry: Rs. 2500 | SL: Rs. 2450 | T1: Rs. 2600 | T2: Rs. 2700
  Current: Rs. 2480 | P&L: -Rs. 2,000 (-0.4%)
  
  Status: ⚠️ Approaching SL (within 1%)
  
  [Close Trade] button

Position 2: TCS
  Entry: Rs. 3500 | SL: Rs. 3400 | T1: Rs. 3700 | T2: Rs. 3800
  Current: Rs. 3650 | P&L: +Rs. 15,000 (+4.3%)
  
  Status: ✅ In profit
  
  [Close Trade] button

RECENT ALERTS:
  ⚠️ WARNING - RELIANCE at 2459 (approaching SL)
  📊 VOLUME SPIKE - TCS (2.3x average)
  ✅ TARGET 1 HIT - INFY at 2650
```

**Features:**
- Real-time price updates
- P&L calculation
- SL/Target proximity warnings
- Volume spike detection
- Close trade button (mark as SL/T1/T2)
- Alert history log

---

# SCANNER INTEGRATION

## Module 4: Scanner with Threshold (scanner/scanner_with_threshold.py)

**Flow:**
```
1. User selects filter preset
2. System fetches Nifty 500 data
3. Apply user filter → Shortlist (e.g., 47 stocks)
4. Haiku scan all 47 stocks
5. User sets threshold (e.g., >= 7/10)
6. Filter results: Only stocks with score >= 7
7. Sonnet deep dive on passing stocks
8. Display results
```

**Code Location:** `scanner/scanner_with_threshold.py`

**Function Signature:**
```python
def scan_with_filter_and_threshold(
    filter_spec: dict,
    haiku_threshold: int = 7,
    sonnet_on_top_n: int = 10
) -> dict:
    """
    1. Apply filter to Nifty 500
    2. Haiku scan filtered stocks
    3. Filter results by threshold
    4. Sonnet deep dive on top N
    
    Returns:
        {
            'filter_name': 'Breakout Stocks',
            'total_scanned': 500,
            'filtered': 47,
            'haiku_scored': 47,
            'passed_threshold': 12,
            'sonnet_analyzed': 10,
            'results': [...]
        }
    """
```

---

# IMPLEMENTATION PRIORITY

## Phase 4A: Filter Builder (Days 1-2)
- [ ] Filter Builder UI (Streamlit)
- [ ] Filter Engine (Python)
- [ ] Filter Storage (JSON)
- [ ] Tests (unit + integration)

## Phase 4B: Live Market Tracking (Days 3-4)
- [ ] Live Monitor Service
- [ ] Alert Manager
- [ ] Journal Enhancement
- [ ] Telegram Integration
- [ ] Tests (unit + integration)

## Phase 4C: UI Integration (Day 5)
- [ ] Filter Builder Tab
- [ ] Live Monitor Tab
- [ ] Scanner with Threshold
- [ ] Full system test

## Phase 4D: Testing & Polish (Day 6)
- [ ] Integration testing
- [ ] Paper trading validation
- [ ] Bug fixes
- [ ] Performance optimization

---

# SUCCESS CRITERIA

- [ ] User can create custom filter (any criteria, AND/OR logic)
- [ ] Filter runs on Nifty 500 → Produces shortlist
- [ ] Shortlist feeds into Haiku scanner
- [ ] User can set Haiku threshold (e.g., >= 7)
- [ ] Only passing stocks go to Sonnet
- [ ] Live monitor tracks logged trades
- [ ] Alerts sent to Telegram for SL/Target/Warning
- [ ] Journal updated in real-time with live P&L
- [ ] All 267 unit tests still passing
- [ ] No performance degradation
- [ ] Ready for paper trading

---

# TECHNICAL NOTES

## Data Sources
- Nifty 500 data: Kite Connect API
- Live prices: KiteTicker WebSocket
- Filter definitions: JSON (local storage)
- Trade data: SQLite journal

## Libraries
- Streamlit (UI)
- Pandas (data processing)
- Kiteconnect (market data)
- python-telegram-bot (alerts)
- SQLite (storage)

## Error Handling
- Graceful fallback if WebSocket disconnects
- Retry logic for API calls
- Alert if monitor stops
- Log all errors

---

# DELIVERABLES

At end of Phase 4:

1. **Code**
   - filters/filter_engine.py (enhanced)
   - monitor/live_market_monitor.py (new)
   - alerts/live_alerts.py (new)
   - scanner/scanner_with_threshold.py (new)
   - journal/journal_db.py (enhanced)
   - ui/filter_builder_tab.py (new)
   - ui/live_monitor_tab.py (new)

2. **Configuration**
   - config/custom_filters.json (template)

3. **Documentation**
   - User guide for filter builder
   - Alert documentation
   - Integration guide

4. **Tests**
   - tests/test_filter_builder.py (new)
   - tests/test_live_monitor.py (new)
   - tests/test_scanner_threshold.py (new)
   - All 267 existing tests still passing

---

# NEXT STEPS

1. Vivek confirms these requirements
2. KIRO starts building
3. Daily builds + testing
4. Integration within 5-6 days
5. Ready for paper trading on June 2nd

---

## Document Version: 1.0
## Created: May 27, 2026
## Status: ✅ READY FOR KIRO BUILD
