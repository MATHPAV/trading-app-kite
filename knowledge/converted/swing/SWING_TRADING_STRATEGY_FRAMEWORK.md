---
heading: Comprehensive Swing Trading Strategy Framework
category: swing
source: Swing Trading Strategy Guide
---

# Comprehensive Swing Trading Strategy Framework

## 1. Fundamentals & Strategy Objectives
- **Holding Period**: 3 to 4 trading days up to 1 month.
- **Core Philosophy**: Capture short-to-medium-term price momentum in trending or range-bound markets without needing full-time intraday screen monitoring.
- **Time Frames**:
  - Primary trend analysis on Daily and Weekly charts.
  - Entry timing refined on Hourly (1H) charts.
  - Avoid sub-15-minute timeframes (market noise).
- **Asset Selection**: Focus exclusively on highly liquid stocks with clear volume confirmation.

## 2. Technical Swing Trading Setups

### Trend Pullback & Fibonacci Retracement
- **Logic**: Enter in the direction of the macro trend during temporary market corrections.
- **Fibonacci Levels**: Monitor 38.2%, 50.0%, and 61.8% retracement levels during a pullback to act as dynamic support (in an uptrend) or resistance (in a downtrend).
- **Confirmation**: Look for volume expansion as the price rebounds off the retracement zone to resume the primary trend.

### Channel & Range Trading
- **Logic**: Exploit range-bound stocks oscillating between well-defined support and resistance boundaries.
- **Long Entry**: Buy at channel support levels with a protective stop placed just outside the channel boundary.
- **Short Entry**: Sell/short at channel resistance levels.
- **Adaptability Rule**: If price breaks through support or resistance with substantial volume (> 2.0x average), immediately discontinue range trading and switch to a directional breakout setup.

### Moving Average Crossover Setups
- **Golden Cross (Bullish)**: Short-term Simple Moving Average (e.g., 20-day SMA) crosses above a longer-term average (e.g., 50-day or 200-day SMA) accompanied by elevated trading volume.
- **Death Cross (Bearish)**: Short-term SMA crosses below the longer-term SMA, signaling downside momentum.

### Indicator-Based Setups

#### RSI (14) & Slow Stochastic (14, 21, 14)
- **Buy Trigger**: Stochastic %K crosses above %D below 30 + RSI crosses above 50.
- **Sell Trigger**: Stochastic %K crosses below %D above 70 + RSI crosses below 50.

#### 2-Period RSI Mean Reversion
- **Conditions**: Price is above the 200-day SMA and RSI (2) drops below 15.
- **Order Execution**: Place a buy limit order 1% below the closing price. Scale in with an additional order if price drops another 1% the next day.
- **Exits**: Set stop loss at 1.5x ATR and profit target at >= 3x ATR.

#### Bollinger Bands & Supertrend Confluence
- **Parameters**: RSI (14), Slow Stochastic (55, 34, 21), Supertrend (10, 2), Bollinger Bands (10, 2), ATR (5).
- **Long Entry (Candle Close)**: RSI > 50, Price > Supertrend, Supertrend < Mid-Bollinger Band, Stochastic %K > %D. Buy in the final two minutes of the session.
- **Risk & Target**: Stop loss at 1.1x ATR, Target at 2.2x ATR.

## 3. Risk Management & Position Sizing Framework

| Parameter | Guideline | Implementation Rule |
| :--- | :--- | :--- |
| **Max Risk Per Trade** | <= 2% of total capital | Calculate position size so that hitting the stop loss loses at most 2% of total trading equity. |
| **Risk-to-Reward Ratio** | Minimum 1:2 to 1:4 | Never take a trade where projected technical upside is less than double the risk distance. |
| **Stop-Loss Execution** | Mandatory on every entry | Pre-defined stop loss order placed immediately to eliminate overnight gap-down risk. |
| **Profit Trailing** | Dynamic capital protection | Lock in gains by trailing stops to breakeven once initial target is hit; scale out partial lots. |

## 4. Execution Checklist & Pitfalls to Avoid
- [ ] **Avoid Over-Concentration**: Never allocate a disproportionate share (>50–75%) of available trading capital or margin to a single position.
- [ ] **Eliminate Tool Clutter**: Stick to a small, backtested combination of non-conflicting technical indicators.
- [ ] **Respect the Time Frame**: Do not manage swing positions using 1-minute to 15-minute charts, which reflect market noise rather than structural swings.
- [ ] **Ignore Unplanned News Events**: Trade the predetermined technical chart setup rather than reacting emotionally to intraday rumors.
- [ ] **Backtest Every Setup**: Validate indicator settings and chart patterns across historical data for each specific stock before deployment.
