"""
NSE Data Fetcher — pulls FII/DII activity, participant OI, and option chain data.

NSE endpoints require browser-like headers and session cookies.
This module handles session management and provides clean data access.

Usage:
    from data.nse_fetcher import NSEFetcher

    nse = NSEFetcher()
    fii_data = nse.get_fii_dii_activity()
    participant_oi = nse.get_participant_oi()
    option_chain = nse.get_option_chain("NIFTY")
"""

import json
import logging
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any, Optional

import requests

logger = logging.getLogger(__name__)

_RAW_DATA_DIR = Path(__file__).parent.parent / "data" / "nse_raw"
_RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)

# NSE endpoints
_BASE_URL = "https://www.nseindia.com"
_FII_DII_URL = f"{_BASE_URL}/api/fiidiiTradeReact"
_PARTICIPANT_OI_URL = f"{_BASE_URL}/api/participant-wise-trading-volumes"
_OPTION_CHAIN_URL = f"{_BASE_URL}/api/option-chain-indices"

# NSE archives — these work without cookies!
_PARTICIPANT_OI_ARCHIVE_URL = "https://archives.nseindia.com/content/nsccl/fao_participant_oi_{date}.csv"

# Browser-like headers (NSE requires proper browser fingerprinting)
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9,hi;q=0.8",
    "Accept-Encoding": "gzip, deflate",
    "Connection": "keep-alive",
    "Sec-Ch-Ua": '"Not/A)Brand";v="8", "Chromium";v="126", "Google Chrome";v="126"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
}

_MAX_RETRIES = 3
_RETRY_DELAY = 2  # seconds


class NSEFetcher:
    """Fetches data from NSE India website with session management."""

    def __init__(self):
        self._session = requests.Session()
        self._session.headers.update(_HEADERS)
        self._cookies_set = False

    def _init_session(self) -> bool:
        """Initialize session by visiting NSE pages to get cookies."""
        if self._cookies_set:
            return True

        try:
            # NSE accepts requests from /option-chain page cookies
            # The main page (/) often returns 403 due to Cloudflare
            for init_url in [
                "https://www.nseindia.com/option-chain",
                "https://www.nseindia.com/market-data/live-equity-market",
                "https://www.nseindia.com",
            ]:
                try:
                    resp = self._session.get(init_url, timeout=10, allow_redirects=True)
                    if resp.status_code == 200 and len(self._session.cookies) > 0:
                        self._cookies_set = True
                        self._session.headers["Referer"] = init_url
                        logger.info("NSE session initialized from %s (cookies: %d)", init_url, len(self._session.cookies))
                        return True
                except Exception:
                    continue

            logger.warning("NSE session init failed — all init URLs returned non-200")
            return False
        except Exception as e:
            logger.error(f"NSE session init failed: {e}")
            return False

    def _fetch(self, url: str, params: dict = None) -> Optional[dict]:
        """Fetch JSON from NSE with retries."""
        for attempt in range(1, _MAX_RETRIES + 1):
            if not self._init_session():
                time.sleep(_RETRY_DELAY)
                continue

            try:
                resp = self._session.get(url, params=params, timeout=15)

                if resp.status_code == 200:
                    return resp.json()
                elif resp.status_code == 401 or resp.status_code == 403:
                    # Session expired — reset and retry
                    logger.warning(f"NSE auth error ({resp.status_code}), resetting session (attempt {attempt})")
                    self._cookies_set = False
                    self._session.cookies.clear()
                    time.sleep(_RETRY_DELAY)
                else:
                    logger.warning(f"NSE returned status {resp.status_code} for {url} (attempt {attempt})")
                    time.sleep(_RETRY_DELAY)

            except requests.exceptions.Timeout:
                logger.warning(f"NSE timeout for {url} (attempt {attempt})")
                time.sleep(_RETRY_DELAY)
            except Exception as e:
                logger.error(f"NSE fetch error for {url}: {e} (attempt {attempt})")
                time.sleep(_RETRY_DELAY)

        return None

    def _save_raw(self, data: Any, name: str) -> Path:
        """Save raw response to disk for reprocessing."""
        today_str = date.today().isoformat()
        filepath = _RAW_DATA_DIR / f"{name}_{today_str}.json"
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, default=str)
        return filepath

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_fii_dii_activity(self) -> Optional[dict]:
        """
        Fetch FII/DII trading activity (cash equity segment).

        Returns:
            Dict with keys: fii_buy, fii_sell, fii_net, dii_buy, dii_sell, dii_net
            All values in ₹ Cr. Returns None on failure.
        """
        data = self._fetch(_FII_DII_URL)
        if not data:
            return None

        self._save_raw(data, "fii_dii_activity")

        try:
            # NSE returns list of category-wise data
            result = {"date": date.today().isoformat()}

            for item in data:
                category = item.get("category", "").upper()
                if "FII" in category or "FPI" in category:
                    result["fii_buy"] = float(item.get("buyValue", 0))
                    result["fii_sell"] = float(item.get("sellValue", 0))
                    result["fii_net"] = float(item.get("netValue", 0))
                elif "DII" in category:
                    result["dii_buy"] = float(item.get("buyValue", 0))
                    result["dii_sell"] = float(item.get("sellValue", 0))
                    result["dii_net"] = float(item.get("netValue", 0))

            if "fii_net" in result:
                logger.info(f"FII/DII data fetched: FII net = ₹{result.get('fii_net', 0):,.0f} Cr")
                return result
            else:
                logger.warning("FII data not found in NSE response")
                return None

        except Exception as e:
            logger.error(f"Error parsing FII/DII data: {e}")
            return None

    def get_participant_oi(self) -> Optional[dict]:
        """
        Fetch participant-wise open interest from NSE archive CSV.

        Falls back to: archive CSV (no auth needed) → API (usually blocked).

        Returns:
            Dict with FII index futures and options OI data.
            Returns None on failure.
        """
        # Try archive CSV first (works without session cookies)
        result = self._fetch_participant_oi_from_archive()
        if result:
            return result

        # Fallback: try API (usually returns 404)
        data = self._fetch(_PARTICIPANT_OI_URL)
        if not data:
            return None

        self._save_raw(data, "participant_oi")
        return self._parse_participant_oi_json(data)

    def _fetch_participant_oi_from_archive(self) -> Optional[dict]:
        """Fetch participant OI from NSE archives CSV (no auth needed)."""
        import csv
        from io import StringIO

        today = date.today()

        # Try today and last 2 days (in case today's report isn't posted yet)
        for days_back in range(3):
            try_date = today - __import__("datetime").timedelta(days=days_back)
            # Skip weekends
            if try_date.weekday() >= 5:
                continue

            date_str = try_date.strftime("%d%m%Y")
            url = _PARTICIPANT_OI_ARCHIVE_URL.format(date=date_str)

            try:
                import requests
                resp = requests.get(url, headers={"User-Agent": _HEADERS["User-Agent"]}, timeout=10)

                if resp.status_code != 200:
                    continue

                # Parse CSV
                lines = resp.text.strip().split("\n")
                if len(lines) < 3:
                    continue

                # Find FII row
                result = {"date": try_date.isoformat()}

                for line in lines[2:]:  # Skip header rows
                    if "FII" in line.upper() or "FPI" in line.upper():
                        # Parse comma-separated values
                        parts = [p.strip().strip('"') for p in line.split(",")]
                        if len(parts) >= 12:
                            # Columns: ClientType, FutIdxLong, FutIdxShort, FutStkLong, FutStkShort,
                            #           OptIdxCallLong, OptIdxCallShort, OptIdxPutLong, OptIdxPutShort, ...
                            result["fut_long_oi"] = int(parts[1]) if parts[1].strip() else 0
                            result["fut_short_oi"] = int(parts[2]) if parts[2].strip() else 0
                            result["fut_net_oi"] = result["fut_long_oi"] - result["fut_short_oi"]

                            # Option columns (index 5-8 for index options)
                            result["opt_call_long"] = int(parts[5]) if len(parts) > 5 and parts[5].strip() else 0
                            result["opt_call_short"] = int(parts[6]) if len(parts) > 6 and parts[6].strip() else 0
                            result["opt_put_long"] = int(parts[7]) if len(parts) > 7 and parts[7].strip() else 0
                            result["opt_put_short"] = int(parts[8]) if len(parts) > 8 and parts[8].strip() else 0

                            self._save_raw({"csv_date": date_str, "fii_row": parts}, "participant_oi_archive")
                            logger.info(
                                f"Participant OI from archive ({try_date}): "
                                f"FII fut net={result['fut_net_oi']:,}, "
                                f"call_long={result['opt_call_long']:,}"
                            )
                            return result

            except Exception as e:
                logger.warning(f"Archive CSV fetch failed for {date_str}: {e}")
                continue

        return None

    def _parse_participant_oi_json(self, data) -> Optional[dict]:
        """Parse participant OI from JSON API response (fallback)."""
        try:
            result = {"date": date.today().isoformat()}

            if isinstance(data, list):
                for item in data:
                    client_type = item.get("clientType", "").upper()
                    if "FII" in client_type or "FPI" in client_type:
                        result["fut_long_oi"] = int(item.get("futIdxLong", 0))
                        result["fut_short_oi"] = int(item.get("futIdxShort", 0))
                        result["fut_net_oi"] = result["fut_long_oi"] - result["fut_short_oi"]
                        result["opt_call_long"] = int(item.get("optIdxCallLong", 0))
                        result["opt_call_short"] = int(item.get("optIdxCallShort", 0))
                        result["opt_put_long"] = int(item.get("optIdxPutLong", 0))
                        result["opt_put_short"] = int(item.get("optIdxPutShort", 0))
                        break

            if "fut_net_oi" in result:
                return result
            return None
        except Exception:
            return None

    def get_option_chain(self, symbol: str = "NIFTY") -> Optional[dict]:
        """
        Fetch option chain data for an index.

        Args:
            symbol: "NIFTY" or "BANKNIFTY"

        Returns:
            Dict with: pcr_oi, max_put_oi_strike, max_call_oi_strike,
                       max_pain, total_put_oi, total_call_oi, spot_price
            Returns None on failure.
        """
        data = self._fetch(_OPTION_CHAIN_URL, params={"symbol": symbol})
        if not data:
            return None

        self._save_raw(data, f"option_chain_{symbol.lower()}")

        try:
            records = data.get("records", {})
            chain_data = records.get("data", [])
            spot = records.get("underlyingValue", 0)

            if not chain_data:
                # Try filtered structure
                filtered = data.get("filtered", {})
                chain_data = filtered.get("data", [])
                if not chain_data:
                    logger.warning(f"No option chain data found for {symbol}")
                    return None

            total_put_oi = 0
            total_call_oi = 0
            max_put_oi = 0
            max_put_strike = 0
            max_call_oi = 0
            max_call_strike = 0

            strike_payouts = {}  # For max pain calculation

            for row in chain_data:
                strike = row.get("strikePrice", 0)
                ce = row.get("CE", {})
                pe = row.get("PE", {})

                ce_oi = int(ce.get("openInterest", 0)) if ce else 0
                pe_oi = int(pe.get("openInterest", 0)) if pe else 0

                total_call_oi += ce_oi
                total_put_oi += pe_oi

                if pe_oi > max_put_oi:
                    max_put_oi = pe_oi
                    max_put_strike = strike

                if ce_oi > max_call_oi:
                    max_call_oi = ce_oi
                    max_call_strike = strike

                # Max pain: calculate total payout at each strike
                strike_payouts[strike] = {"ce_oi": ce_oi, "pe_oi": pe_oi}

            # PCR
            pcr_oi = round(total_put_oi / total_call_oi, 2) if total_call_oi > 0 else 0

            # Max Pain calculation
            max_pain = _calculate_max_pain(strike_payouts)

            result = {
                "date": date.today().isoformat(),
                "symbol": symbol,
                "spot_price": spot,
                "pcr_oi": pcr_oi,
                "total_put_oi": total_put_oi,
                "total_call_oi": total_call_oi,
                "max_put_oi_strike": max_put_strike,
                "max_put_oi": max_put_oi,
                "max_call_oi_strike": max_call_strike,
                "max_call_oi": max_call_oi,
                "max_pain": max_pain,
            }

            logger.info(
                f"Option chain {symbol}: PCR={pcr_oi}, Support={max_put_strike}, "
                f"Resistance={max_call_strike}, MaxPain={max_pain}, Spot={spot}"
            )
            return result

        except Exception as e:
            logger.error(f"Error parsing option chain for {symbol}: {e}")
            return None


def _calculate_max_pain(strike_payouts: dict[int, dict]) -> int:
    """
    Calculate max pain strike (strike that minimizes total option writer payout).

    For each candidate strike:
    - Call writers pay: sum of (max(0, candidate - strike) × ce_oi) for all strikes
    - Put writers pay: sum of (max(0, strike - candidate) × pe_oi) for all strikes
    - Total payout = call payout + put payout
    - Max pain = strike with minimum total payout
    """
    if not strike_payouts:
        return 0

    strikes = sorted(strike_payouts.keys())
    min_payout = float("inf")
    max_pain_strike = strikes[len(strikes) // 2]  # Default to middle

    for candidate in strikes:
        total_payout = 0
        for strike, oi in strike_payouts.items():
            # Call writers payout if expiry at candidate
            if candidate > strike:
                total_payout += (candidate - strike) * oi["ce_oi"]
            # Put writers payout if expiry at candidate
            if candidate < strike:
                total_payout += (strike - candidate) * oi["pe_oi"]

        if total_payout < min_payout:
            min_payout = total_payout
            max_pain_strike = candidate

    return max_pain_strike
