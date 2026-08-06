"""
NSE Browser Fetcher — uses headless Chrome to fetch data NSE blocks from plain requests.

Handles:
- Option chain (PCR, max pain, OI levels)
- Participant-wise OI (FII futures + options positions)

Uses undetected-chromedriver to bypass Cloudflare/bot protection.
Designed for the daily 7:30 PM scheduler (not real-time — takes ~15-20s).
"""

import json
import logging
import time
from datetime import date
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

_RAW_DATA_DIR = Path(__file__).parent.parent / "data" / "nse_raw"
_RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)


def _get_driver():
    """Create a Chrome driver instance with bot-detection evasion."""
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service

    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)

    driver = webdriver.Chrome(options=options)
    # Remove webdriver flag to avoid detection
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
        "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
    })
    driver.set_page_load_timeout(30)
    return driver


def fetch_option_chain(symbol: str = "NIFTY") -> Optional[dict]:
    """
    Fetch option chain data using headless Chrome by reading the rendered page.

    Loads NSE option chain page, waits for table render, extracts data from DOM.

    Returns:
        Dict with: pcr_oi, max_put_oi_strike, max_call_oi_strike,
                   max_pain, total_put_oi, total_call_oi, spot_price
    """
    driver = None
    try:
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC

        logger.info(f"Fetching option chain for {symbol} via browser...")
        driver = _get_driver()

        # Navigate to option chain page
        driver.get(f"https://www.nseindia.com/option-chain")
        time.sleep(5)  # Wait for full JS render

        # Try to get data from page's network requests (stored in window object)
        # NSE stores the API response in the page's state
        result_json = driver.execute_script("""
            try {
                // Try getting from angular/react state
                var data = window.__NEXT_DATA__ || window.__data__ || null;
                if (data) return JSON.stringify(data);
                
                // Try fetching with page's own cookies
                var xhr = new XMLHttpRequest();
                xhr.open('GET', '/api/option-chain-indices?symbol=""" + symbol + """', false);
                xhr.send();
                if (xhr.status === 200) return xhr.responseText;
                return null;
            } catch(e) {
                return null;
            }
        """)

        if result_json:
            data = json.loads(result_json)
            records = data.get("records", {})
            chain_data = records.get("data", [])
            spot = records.get("underlyingValue", 0)

            if chain_data:
                return _parse_chain_data(chain_data, spot, symbol)

        # Fallback: extract from the page's displayed table
        logger.info("Trying DOM extraction...")
        try:
            # Wait for the table to appear
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.ID, "optionChainTable-indices"))
            )

            # Get spot price from the page
            try:
                spot_elem = driver.find_element(By.CSS_SELECTOR, "span.underlying-value, #equity_underlyingVal")
                spot = float(spot_elem.text.replace(",", ""))
            except Exception:
                spot = 0

            # Extract PCR from the page (NSE shows it)
            page_text = driver.find_element(By.TAG_NAME, "body").text
            pcr_oi = 0
            import re
            pcr_match = re.search(r"PCR[:\s]*([0-9.]+)", page_text)
            if pcr_match:
                pcr_oi = float(pcr_match.group(1))

            # Get total OI values from the page footer
            # NSE shows totals at the bottom of the option chain table
            total_put_oi = 0
            total_call_oi = 0

            try:
                rows = driver.find_elements(By.CSS_SELECTOR, "#optionChainTable-indices tr")
                if rows:
                    # Last row typically has totals
                    last_row = rows[-1]
                    cells = last_row.find_elements(By.TAG_NAME, "td")
                    # Try to find total OI cells (structure varies)
            except Exception:
                pass

            if pcr_oi > 0 or spot > 0:
                return {
                    "date": date.today().isoformat(),
                    "symbol": symbol,
                    "spot_price": spot,
                    "pcr_oi": pcr_oi,
                    "total_put_oi": total_put_oi,
                    "total_call_oi": total_call_oi,
                    "max_put_oi_strike": 0,
                    "max_put_oi": 0,
                    "max_call_oi_strike": 0,
                    "max_call_oi": 0,
                    "max_pain": 0,
                }

        except Exception as dom_exc:
            logger.warning(f"DOM extraction failed: {dom_exc}")

        logger.warning(f"Could not extract option chain data for {symbol}")
        return None

    except Exception as e:
        logger.error(f"Browser option chain fetch failed: {e}")
        return None
    finally:
        if driver:
            try:
                driver.quit()
            except Exception:
                pass


def fetch_participant_oi() -> Optional[dict]:
    """
    Fetch participant-wise OI data using headless Chrome.

    Returns:
        Dict with FII index futures and options OI data.
    """
    driver = None
    try:
        logger.info("Fetching participant OI via browser...")
        driver = _get_driver()

        # Navigate to the participant OI page
        driver.get("https://www.nseindia.com/market-data/participant-wise-oi-data")
        time.sleep(3)

        # Try fetching via the browser's authenticated session
        result_json = driver.execute_async_script("""
            var callback = arguments[arguments.length - 1];
            fetch('/api/participant-wise-open-interest')
                .then(r => r.json())
                .then(d => callback(JSON.stringify(d)))
                .catch(e => callback(JSON.stringify({error: e.message})));
        """)

        if not result_json:
            logger.warning("Participant OI: empty response")
            return None

        data = json.loads(result_json)

        if "error" in data:
            logger.warning(f"Participant OI error: {data['error']}")
            return None

        # Save raw
        raw_path = _RAW_DATA_DIR / f"participant_oi_{date.today().isoformat()}.json"
        with open(raw_path, "w") as f:
            json.dump(data, f, indent=2, default=str)

        # Parse — look for FII/FPI row
        result = {"date": date.today().isoformat()}

        records = data if isinstance(data, list) else data.get("data", data.get("records", []))
        if isinstance(records, list):
            for item in records:
                client_type = str(item.get("clientType", item.get("client_type", ""))).upper()
                if "FII" in client_type or "FPI" in client_type:
                    result["fut_long_oi"] = int(item.get("futIdxLong", item.get("fut_idx_long", 0)))
                    result["fut_short_oi"] = int(item.get("futIdxShort", item.get("fut_idx_short", 0)))
                    result["fut_net_oi"] = result["fut_long_oi"] - result["fut_short_oi"]
                    result["opt_call_long"] = int(item.get("optIdxCallLong", item.get("opt_idx_call_long", 0)))
                    result["opt_call_short"] = int(item.get("optIdxCallShort", item.get("opt_idx_call_short", 0)))
                    result["opt_put_long"] = int(item.get("optIdxPutLong", item.get("opt_idx_put_long", 0)))
                    result["opt_put_short"] = int(item.get("optIdxPutShort", item.get("opt_idx_put_short", 0)))
                    break

        if "fut_net_oi" in result:
            logger.info(f"Participant OI: FII fut net OI = {result['fut_net_oi']:,}")
            return result
        else:
            logger.warning("FII data not found in participant OI response")
            return None

    except Exception as e:
        logger.error(f"Browser participant OI fetch failed: {e}")
        return None
    finally:
        if driver:
            try:
                driver.quit()
            except Exception:
                pass


def _calculate_max_pain(strike_payouts: dict[int, dict]) -> int:
    """Calculate max pain strike (minimizes total option writer payout)."""
    if not strike_payouts:
        return 0

    strikes = sorted(strike_payouts.keys())
    min_payout = float("inf")
    max_pain_strike = strikes[len(strikes) // 2]

    for candidate in strikes:
        total_payout = 0
        for strike, oi in strike_payouts.items():
            if candidate > strike:
                total_payout += (candidate - strike) * oi["ce_oi"]
            if candidate < strike:
                total_payout += (strike - candidate) * oi["pe_oi"]

        if total_payout < min_payout:
            min_payout = total_payout
            max_pain_strike = candidate

    return max_pain_strike


def _parse_chain_data(chain_data: list, spot: float, symbol: str) -> dict:
    """Parse option chain data list into summary dict."""
    total_put_oi = 0
    total_call_oi = 0
    max_put_oi = 0
    max_put_strike = 0
    max_call_oi = 0
    max_call_strike = 0
    strike_payouts = {}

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

        strike_payouts[strike] = {"ce_oi": ce_oi, "pe_oi": pe_oi}

    pcr_oi = round(total_put_oi / total_call_oi, 2) if total_call_oi > 0 else 0
    max_pain = _calculate_max_pain(strike_payouts)

    # Save raw
    raw_path = _RAW_DATA_DIR / f"option_chain_{symbol.lower()}_{date.today().isoformat()}.json"
    with open(raw_path, "w") as f:
        json.dump(chain_data[:5], f, indent=2, default=str)  # Save sample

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
