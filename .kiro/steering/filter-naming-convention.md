---
inclusion: fileMatch
fileMatchPattern: "filters/*.py"
---

# Filter Naming Convention

When creating a new filter in `filters/`, follow these rules:

## File and class naming

| Module file | Class name |
|---|---|
| `filters/ema_filter.py` | `EMAFilter` |
| `filters/rsi_filter.py` | `RSIFilter` |
| `filters/volume_filter.py` | `VolumeFilter` |
| `filters/macd_filter.py` | `MACDFilter` |
| `filters/bollinger_filter.py` | `BollingerFilter` |
| `filters/obv_filter.py` | `OBVFilter` |

**Rule:** If the class name contains an acronym (EMA, RSI, MACD, OBV, BB, ATR, etc.),
you MUST add an explicit entry to `_CLASS_MAP` in `filters/filter_engine.py`.

If the class name is simple TitleCase with no acronyms (e.g. `BollingerFilter`),
the fallback auto-conversion handles it — no map entry needed.

## Steps to add a new filter

1. Create `filters/<name>_filter.py` — inherit from `BaseFilter`, implement `apply(df) -> bool`
2. If the class name has an acronym, add `"<name>_filter": "<ClassName>"` to `_CLASS_MAP` in `filter_engine.py`
3. Add `"<name>_filter"` to `ACTIVE_FILTERS` in `config.py`
4. Add unit tests in `tests/test_filters.py`

## No other code changes needed

`filter_engine.py` dynamically imports and instantiates filters from `ACTIVE_FILTERS`.
Disabling a filter = remove its name from `config.ACTIVE_FILTERS`.
