---
heading: eLearnmarkets Complete Guide to Technical Indicators & Oscillators
category: technical
source: eLearnmarkets Technical Indicators Guide
---

# eLearnmarkets Technical Indicators & Oscillators Knowledge Base

## Unit 1: Introduction to Indicators & Oscillators
- **Definition**: Technical indicators are mathematical calculations based on historical price, volume, and open interest to forecast the direction of financial securities.
- **Core Purpose**:
  1. Confirming price movements and chart pattern formations.
  2. Generating objective buy and sell signals.
  3. Adding context to price action regarding momentum, trend, volatility, and smart money flow.
- **Crossovers**: Occur when price crosses through a Moving Average, or when a faster moving average crosses over a slower moving average (e.g. 13/30 EMA crossover).
- **Divergences**: Occur when the direction of price trend and the direction of indicator trend move in opposite directions, signaling momentum deceleration and impending trend reversal.
- **Oscillators**: Range-bound indicators that fluctuate within a specific band (e.g., 0 to 100 or around a zero centerline). They identify overbought conditions (near top boundary / 100) and oversold conditions (near bottom boundary / 0). Examples: MACD, RSI, CCI, Stochastic, ROC.

## Unit 2: Leading vs. Lagging Indicators
- **Leading Indicators**:
  - Precede price movements, providing predictive qualities to anticipate market direction before price turns.
  - Most effective during sideways, ranging, or non-trending market consolidation.
  - Examples: Relative Strength Index (RSI), Stochastic Oscillator, Commodity Channel Index (CCI).
- **Lagging Indicators**:
  - Follow price action as confirmation tools after a move or trend reversal has begun.
  - Most effective during strong, sustained trending periods to keep traders aligned with the trend.
  - Examples: Simple Moving Average (SMA), Exponential Moving Average (EMA), MACD.

## Unit 3: Four Categories of Technical Indicators
1. **Trend Following Indicators**: Indicate trend direction and smooth out day-to-day market noise (Moving Averages, MACD, ADX, Parabolic SAR).
2. **Momentum Indicators**: Measure the velocity and strength of price movement to spot trend acceleration or exhaustion (RSI, Stochastic, ROC, Williams %R, CCI).
3. **Volatility Indicators**: Gauge the rate and magnitude of price fluctuations over time (Average True Range - ATR, Bollinger Bands).
4. **Volume Indicators**: Measure total trading volume to assess buying/selling pressure and smart money accumulation/distribution (On-Balance Volume - OBV, Chaikin Oscillator, Money Flow Index - MFI).

## Unit 4 & 5: Moving Averages (SMA & EMA) Rules
- **Simple Moving Average (SMA)**: Arithmetic mean of prices over a specified period. Places equal weight on every historical price.
- **Exponential Moving Average (EMA)**: Applies higher weight to recent prices to reduce lag.
  - Formula: `EMA = (Closing Price * Multiplier) + (Previous Day EMA * (1 - Multiplier))`
  - A 10-period EMA weighs the most recent price by 18.18%, whereas a 20-period EMA weighs the most recent price by 9.52%.
- **Timeframe Classification**:
  - **Long-Term Trend**: 200-period, 100-period, 144-period, or 89-period moving averages.
  - **Medium-Term Trend**: 50-period or 55-period moving averages.
  - **Short-Term Trend**: 13-period, 20-period, 30-period, 21-period, or 34-period moving averages.
- **Primary Uses**:
  1. Identifying dynamic support and resistance levels.
  2. Confirming trend direction: Upward sloping MA with price above = Uptrend; Downward sloping MA with price below = Downtrend.
  3. Signal Generation: Buy when price crosses above MA or fast MA crosses above slow MA; Sell when price drops below MA or fast MA crosses below slow MA.

## Unit 6: Regular vs. Hidden Divergence Principles
- **Regular Divergence (Trend Reversal Signal)**:
  - **Regular Bearish Divergence**: Price makes Higher Highs, but Oscillator makes Lower Highs. Indicates weakening buyers and impending bearish reversal.
  - **Regular Bullish Divergence**: Price makes Lower Lows, but Oscillator makes Higher Lows. Indicates exhausting sellers and impending bullish reversal.
- **Hidden Divergence (Trend Continuation Signal)**:
  - **Hidden Bullish Divergence**: During an uptrend, Price makes a Higher Low, but Oscillator makes a Lower Low. Signals that the primary uptrend is resuming and offers a buy-on-dip opportunity.
  - **Hidden Bearish Divergence**: During a downtrend, Price makes a Lower High, but Oscillator makes a Higher High. Signals that the primary downtrend is resuming and offers a sell-on-rally opportunity.

## Unit 7 & 8: MACD & MACD Histogram Strategy
- **MACD Calculation**:
  - **Fast Line**: 12-period EMA minus 26-period EMA.
  - **Slow / Signal Line**: 9-period EMA of the MACD Fast Line.
  - **MACD Histogram**: `MACD Line - Signal Line`. Height represents the distance between MACD line and Signal Line.
- **MACD Trading Signals**:
  1. **Moving Average Crossover**: Go Long when Fast Line crosses above Signal Line; Go Short when Fast Line crosses below Signal Line.
  2. **Centerline Crossover**: Bullish centerline crossover occurs when MACD crosses above 0 into positive territory. Bearish centerline crossover occurs when MACD drops below 0 into negative territory.
  3. **MACD Histogram Momentum**: Expanding positive histogram bars indicate accelerating bullish momentum; shrinking bars warn of momentum slowdown before price turns.

## Unit 9: Relative Strength Index (RSI) Framework
- **Formula**: `RSI = 100 - [100 / (1 + RS)]`, where `RS = Average Gain / Average Loss` over N periods.
- **Default Parameters**: 14 periods for daily charts; 5 periods recommended for weekly charts.
- **Overbought / Oversold Levels**:
  - **Overbought**: RSI > 70 (buying momentum slowing down).
  - **Oversold**: RSI < 30 (selling pressure exhausted).
- **Execution Rules**:
  - **Buy Signal**: RSI crosses from below 30 to above 30.
  - **Sell Signal**: RSI crosses from above 70 to below 70.
  - **Divergence**: Price making higher peak while RSI makes lower peak signals strong bearish divergence.

## Unit 10 & 11: Commodity Channel Index (CCI) vs. RSI
- **CCI Calculation**: `CCI = (Typical Price - 20-period SMA of Typical Price) / (0.015 * Mean Deviation)`, where `Typical Price = (High + Low + Close) / 3`.
- **Trading Levels**:
  - Crossing above +100 indicates strong bullish momentum and beginning of uptrend (Buy signal).
  - Crossing below -100 indicates strong bearish weakness and beginning of downtrend (Sell signal).
- **RSI vs CCI Comparison**:
  - RSI (0-100 bounded) is a price-following oscillator ideal for detecting oversold/overbought extremes in range-bound markets.
  - CCI (unbounded) reaches overbought (+100) and oversold (-100) regions more frequently, making it faster at identifying momentum shifts and trend line breakouts.

## Unit 12: Stochastic Oscillator (%K & %D)
- **Formula**: `%K = 100 * [(Closing Price - Lowest Low 14) / (Highest High 14 - Lowest Low 14)]`.
- **Signal Line (%D)**: 3-period simple moving average of %K line.
- **Interpretation**:
  - `%K > 80`: Security is trading in the top 20% of its 14-day price range (Overbought).
  - `%K < 20`: Security is trading in the bottom 20% of its 14-day price range (Oversold).
- **Fast vs. Slow Stochastic**: Fast Stochastic uses raw %K; Slow Stochastic smooths %K with a 3-period MA to filter out market noise and false crossovers.
- **Bullish Reversal Confirmation**: A bullish divergence (%K makes higher low while price makes lower low) is confirmed when %K crosses above %D while price turns upward.

## Unit 13: Bollinger Bands (BB Squeeze, W-Bottom & M-Top)
- **Structure**:
  - **Middle Band**: 20-day Simple Moving Average (SMA).
  - **Upper Band**: 20-day SMA + (2 * Standard Deviations).
  - **Lower Band**: 20-day SMA - (2 * Standard Deviations).
- **W-Bottom Reversal Pattern**:
  - First reaction low pierces or touches the lower band.
  - Price bounces toward middle band, then pulls back to form a second reaction low that **holds ABOVE the lower band**.
  - Breakout above the middle band confirms a high-probability bullish trend reversal.
- **M-Top Reversal Pattern**:
  - First reaction high pierces or pushes above the upper band.
  - Price pulls back, then rallies again to form a second reaction high that **fails to reach the upper band**.
  - Breakdown below the middle band confirms a bearish trend reversal.
- **Bollinger Band Squeeze Strategy**:
  - Bands contract tightly together during low volatility consolidation.
  - An expansion of the bands accompanied by a **volume surge** triggers a powerful breakout (if price breaks upper band) or breakdown (if price breaks lower band).

## Unit 14: On-Balance Volume (OBV) & Advanced Breakouts
- **Concept**: Developed by Joe Granville. Measures cumulative buying and selling volume pressure.
  - If Today Close > Yesterday Close: `Current OBV = Previous OBV + Today Volume`.
  - If Today Close < Yesterday Close: `Current OBV = Previous OBV - Today Volume`.
  - If Today Close == Yesterday Close: `Current OBV = Previous OBV`.
- **Advanced Breakout Signal**:
  - When the OBV line breaches its previous resistance peak **before** price breaks out, it indicates massive institutional accumulation and confirms an imminent price breakout.
- **Advanced Breakdown Signal**:
  - When the OBV line breaches its previous support trough **before** price breaks down, it indicates institutional distribution and confirms an imminent price breakdown.

## Unit 15: Money Flow Index (MFI) & Strategy Rules
- **Concept**: Volume-weighted version of RSI that incorporates price and volume to measure money flow velocity into and out of a stock.
- **Calculation Steps**:
  1. `Typical Price = (High + Low + Close) / 3`
  2. `Raw Money Flow = Typical Price * Volume`
  3. `Money Flow Ratio = (14-period Positive Money Flow) / (14-period Negative Money Flow)`
  4. `MFI = 100 - [100 / (1 + Money Flow Ratio)]`
- **MFI Quantitative Buy/Sell Strategies**:
  - **Buy Signal (Case 1)**: Triggered when Price cuts ABOVE 20-day SMA from below AND MFI simultaneously cuts ABOVE the 40 line.
  - **Sell Signal (Case 2)**: Triggered when Price cuts BELOW 20-day SMA from above AND MFI simultaneously cuts BELOW the 60 line.
