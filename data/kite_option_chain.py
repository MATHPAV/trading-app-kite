"""
Kite Option Chain — builds option chain data from Zerodha Kite Connect API.

Uses:
- kite.instruments("NFO") → all F&O instruments (NIFTY/BANKNIFTY options with strikes)
- kite.quote(instrument_tokens) → live OI per strike

Computes: PCR, max pain, max OI support/resistance levels.
No external API needed — uses your existing Kite access token.
"""

import logging
from datetime import date, datetime
from typing import Any, Optional

logger = logging.getLogger(__name__)


def get_option_chain(symbol: str = "NIFTY", handler=None) -> Optional[dict]:
    """
    Build option chain for an index using Kite Connect.

    Args:
        symbol: "NIFTY" or "BANKNIFTY"
        handler: KiteHandler instance (creates one if not provided)

    Returns:
        Dict with: pcr_oi, max_put_oi_strike, max_call_oi_strike,
                   max_pain, total_put_oi, total_call_oi, spot_price
        Returns None on failure.
    """
    try:
        from data.kite_handler import KiteHandler

        if handler is None:
            handler = KiteHandler()

        kite = handler._kite

        # Step 1: Get all NFO instruments
        logger.info(f"Fetching NFO instruments for {symbol} option chain...")
        all_instruments = kite.instruments("NFO")

        # Filter: only options for our symbol, current + next weekly expiry
        today = date.today()
        options = []

        for inst in all_instruments:
            if inst.get("name") != symbol:
                continue
            if inst.get("instrument_type") not in ("CE", "PE"):
                continue
            # Only include non-expired options
            expiry = inst.get("expiry")
            if expiry and expiry >= today:
                options.append(inst)

        if not options:
            logger.warning(f"No option instruments found for {symbol}")
            return None

        # Find the nearest expiry (current weekly)
        expiries = sorted(set(o["expiry"] for o in options))
        nearest_expiry = expiries[0] if expiries else None

        if not nearest_expiry:
            logger.warning(f"No valid expiry found for {symbol}")
            return None

        # If nearest expiry is today or tomorrow, use the next one (expiry distortion)
        days_to_expiry = (nearest_expiry - today).days
        if days_to_expiry <= 1 and len(expiries) > 1:
            nearest_expiry = expiries[1]
            logger.info(f"Skipping near-expiry {expiries[0]}, using {nearest_expiry}")

        # Filter to nearest expiry only
        expiry_options = [o for o in options if o["expiry"] == nearest_expiry]

        logger.info(f"Found {len(expiry_options)} options for {symbol} expiry {nearest_expiry}")

        # Step 2: Get OI via quotes (batch — Kite allows up to 500 instruments per call)
        # Build instrument keys: "NFO:NIFTY2472524000CE" format
        ce_instruments = {}  # strike → instrument_key
        pe_instruments = {}

        for opt in expiry_options:
            strike = opt["strike"]
            inst_token = opt["instrument_token"]
            tradingsymbol = opt["tradingsymbol"]
            inst_key = f"NFO:{tradingsymbol}"

            if opt["instrument_type"] == "CE":
                ce_instruments[strike] = {"key": inst_key, "token": inst_token}
            else:
                pe_instruments[strike] = {"key": inst_key, "token": inst_token}

        # Get all strikes (union of CE and PE)
        all_strikes = sorted(set(list(ce_instruments.keys()) + list(pe_instruments.keys())))

        # Get spot price
        spot = 0
        try:
            spot_quote = handler.get_quote(f"{symbol} 50" if symbol == "NIFTY" else symbol)
            spot = spot_quote.get("ltp", 0)
        except Exception:
            # Try from Kite directly
            try:
                nse_key = f"NSE:{symbol} 50" if symbol == "NIFTY" else f"NSE:{symbol}"
                q = kite.quote([nse_key])
                if nse_key in q:
                    spot = q[nse_key].get("last_price", 0)
            except Exception:
                pass

        # Filter strikes around spot (±20 strikes for efficiency)
        if spot > 0:
            # Find ATM strike
            strike_gap = all_strikes[1] - all_strikes[0] if len(all_strikes) > 1 else 50
            relevant_strikes = [s for s in all_strikes if abs(s - spot) <= strike_gap * 20]
        else:
            relevant_strikes = all_strikes

        # Batch quote all relevant instruments
        all_keys = []
        key_to_info = {}  # key → (strike, type)

        for strike in relevant_strikes:
            if strike in ce_instruments:
                key = ce_instruments[strike]["key"]
                all_keys.append(key)
                key_to_info[key] = (strike, "CE")
            if strike in pe_instruments:
                key = pe_instruments[strike]["key"]
                all_keys.append(key)
                key_to_info[key] = (strike, "PE")

        # Kite allows max ~200-500 instruments per quote call — batch
        oi_data = {}  # strike → {"ce_oi": int, "pe_oi": int}
        BATCH_SIZE = 200

        for i in range(0, len(all_keys), BATCH_SIZE):
            batch = all_keys[i:i + BATCH_SIZE]
            try:
                quotes = kite.quote(batch)
                for key, q_data in quotes.items():
                    if key in key_to_info:
                        strike, opt_type = key_to_info[key]
                        if strike not in oi_data:
                            oi_data[strike] = {"ce_oi": 0, "pe_oi": 0}
                        oi_val = q_data.get("oi", 0)
                        if opt_type == "CE":
                            oi_data[strike]["ce_oi"] = oi_val
                        else:
                            oi_data[strike]["pe_oi"] = oi_val
            except Exception as e:
                logger.warning(f"Quote batch failed: {e}")

        if not oi_data:
            logger.warning("No OI data retrieved from quotes")
            return None

        # Step 3: Compute metrics
        total_put_oi = 0
        total_call_oi = 0
        max_put_oi = 0
        max_put_strike = 0
        max_call_oi = 0
        max_call_strike = 0

        for strike, oi in oi_data.items():
            ce_oi = oi["ce_oi"]
            pe_oi = oi["pe_oi"]
            total_call_oi += ce_oi
            total_put_oi += pe_oi

            if pe_oi > max_put_oi:
                max_put_oi = pe_oi
                max_put_strike = strike
            if ce_oi > max_call_oi:
                max_call_oi = ce_oi
                max_call_strike = strike

        pcr_oi = round(total_put_oi / total_call_oi, 2) if total_call_oi > 0 else 0
        max_pain = _calculate_max_pain(oi_data)

        result = {
            "date": date.today().isoformat(),
            "symbol": symbol,
            "expiry": nearest_expiry.isoformat(),
            "spot_price": spot,
            "pcr_oi": pcr_oi,
            "total_put_oi": total_put_oi,
            "total_call_oi": total_call_oi,
            "max_put_oi_strike": max_put_strike,
            "max_put_oi": max_put_oi,
            "max_call_oi_strike": max_call_strike,
            "max_call_oi": max_call_oi,
            "max_pain": max_pain,
            "strikes_analyzed": len(oi_data),
        }

        logger.info(
            f"Option chain {symbol} (expiry {nearest_expiry}): "
            f"PCR={pcr_oi}, Support={max_put_strike}, Resistance={max_call_strike}, "
            f"MaxPain={max_pain}, Spot={spot}, Strikes={len(oi_data)}"
        )
        return result

    except Exception as e:
        logger.error(f"Kite option chain failed: {e}")
        return None


def _calculate_max_pain(oi_data: dict[int, dict]) -> int:
    """Calculate max pain strike (minimizes total option writer payout)."""
    if not oi_data:
        return 0

    strikes = sorted(oi_data.keys())
    min_payout = float("inf")
    max_pain_strike = strikes[len(strikes) // 2]

    for candidate in strikes:
        total_payout = 0
        for strike, oi in oi_data.items():
            if candidate > strike:
                total_payout += (candidate - strike) * oi["ce_oi"]
            if candidate < strike:
                total_payout += (strike - candidate) * oi["pe_oi"]

        if total_payout < min_payout:
            min_payout = total_payout
            max_pain_strike = candidate

    return max_pain_strike
