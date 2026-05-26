# Code Standards Steering — Trading Analysis App v4

These rules apply to every file Kiro generates. Never violate these.

---

## Python Standards

- Python 3.12+
- Never use bare `except:` — always catch specific exceptions and log them
- Always print errors with stock symbol and error type:
  ```python
  except Exception as e:
      print(f"[ERROR] {symbol} — {type(e).__name__}: {str(e)}")
  ```
- Never swallow exceptions silently
- Always use f-strings for string formatting
- Always add type hints to function signatures

---

## AI API Rules

- temperature=0 on every AI call — no exceptions
- Always normalise AI JSON at parse time:
  ```python
  result["score"] = float(result.get("score", 0))
  result["verdict"] = str(result.get("verdict", "SKIP")).strip().upper()
  ```
- Always strip markdown fences from AI responses:
  ```python
  if raw.startswith("```"):
      lines = raw.split("\n")
      inner = lines[1:-1] if lines[-1].strip() == "```" else lines[1:]
      raw = "\n".join(inner).strip()
  ```
- Always set max_tokens to at least 2x expected response size
- Always use content blocks format for system prompts (enables caching)
- Always track cache_read_input_tokens and cache_creation_input_tokens

---

## Prompt Caching (mandatory for all AI calls)

```python
system=[
    {
        "type": "text",
        "text": static_system_prompt,
        "cache_control": {"type": "ephemeral"}
    },
    {
        "type": "text",
        "text": dynamic_context
    }
]
```

Never pass system as a plain string — always use content blocks.

---

## Verdict Normalisation (always use this map)

```python
verdict_map = {
    "TAKE TRADE": "TAKE TRADE", "BUY": "TAKE TRADE", "STRONG BUY": "TAKE TRADE",
    "TAKE": "TAKE TRADE", "YES": "TAKE TRADE", "ENTRY": "TAKE TRADE",
    "WAIT": "WAIT", "WATCH": "WAIT", "HOLD": "WAIT",
    "MONITOR": "WAIT", "WATCHLIST": "WAIT", "CONDITIONAL": "WAIT",
    "SKIP": "SKIP", "SELL": "SKIP", "NO": "SKIP",
    "AVOID": "SKIP", "PASS": "SKIP", "REJECT": "SKIP",
}
verdict = verdict_map.get(raw_verdict.strip().upper(), "SKIP")
```

---

## Data Validation (always before AI calls)

```python
# Always sanitise NaN/inf before building prompts
import numpy as np
def sanitise(val, fallback=0):
    if val is None: return fallback
    try:
        f = float(val)
        return fallback if (np.isnan(f) or np.isinf(f)) else f
    except: return fallback
```

Always check CMP > 0, RSI > 0 and < 100, vol_ratio > 0 before analysis.

---

## Configuration

- All constants in config.py — never hardcode in functions
- All secrets in .env — never hardcode API keys
- Always load with:
  ```python
  from dotenv import load_dotenv
  load_dotenv()
  ```

---

## Parallelism

- PARALLEL_WORKERS = 3 — never increase without rate limit testing
- Always use ThreadPoolExecutor for parallel calls
- Always handle timeouts gracefully — return error dict, not raise

---

## Kite Connect

- Always check is_authenticated() at startup before any data fetch
- Always handle KiteAuthError by prompting re-login, not crashing
- Always use .strip().upper() on all symbol keys before dict lookups

---

## Indicators

- RSI: always use Wilder smoothing — ewm(alpha=1/14, min_periods=14, adjust=False)
- Bollinger Bands: always use ddof=1 (sample std, not population)
- OBV: always use numpy vectorised — never Python loop over rows
- Always match TradingView within 0.5% — verify before using in production

---

## Testing

- Run test_pipeline.py (2 stocks, ~$0.05) before any browser run
- Always syntax check generated Python before saving:
  ```python
  import ast; ast.parse(open('file.py').read())
  ```
- Build one module → test it → then build the next
- Never stack multiple unverified changes
