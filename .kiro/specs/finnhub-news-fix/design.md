# Finnhub News Fix — Bugfix Design

## Overview

The Finnhub news integration fails silently when the API key is expired/invalid (HTTP 401/403), the API key loading has a race condition at module import time, RSS feeds display stale content without freshness validation, and the aggregator provides no health status to the UI. This fix targets three files: `finnhub_client.py` (auth error handling + key loading), `macro_news.py` (staleness filtering), and `live_news_aggregator.py` (health status reporting). The approach is minimal and surgical — each change addresses a specific defect without altering the existing happy-path behavior.

## Glossary

- **Bug_Condition (C)**: The set of conditions that trigger the bug — Finnhub returning 401/403, API key loaded at import time before dotenv runs, RSS entries older than staleness threshold
- **Property (P)**: The desired behavior — clear error logging for auth failures, call-time key loading, stale entry filtering, health status in aggregator response
- **Preservation**: Existing behavior that must remain unchanged — successful Finnhub responses, fresh RSS parsing, rate limiting, tier prioritization, graceful exception handling
- **`finnhub_client.get_stock_news()`**: Function in `news/finnhub_client.py` that fetches stock-specific news from Finnhub API
- **`macro_news.get_macro_headlines()`**: Function in `news/macro_news.py` that fetches market-wide headlines from RSS feeds
- **`LiveNewsAggregator.get_prioritized_news()`**: Method in `news/live_news_aggregator.py` that combines all news sources and prioritizes into tiers
- **Staleness threshold**: Maximum age (default 2 hours) for an RSS entry to be considered current

## Bug Details

### Bug Condition

The bug manifests in three related scenarios: (1) Finnhub returns HTTP 401 (actual observed error) or 403 for stocks like HIRECT, MOTHERSON, ELGIEQUIP, IFCI because the API key is expired/invalid, but the code treats all non-200 responses identically with a generic warning; (2) the module-level `FINNHUB_API_KEY` variable is loaded at import time, which can be empty if the module is imported before `config.py` calls `load_dotenv()`; (3) RSS feeds return entries that are hours old but are displayed as current news with no freshness check.

**Formal Specification:**
```
FUNCTION isBugCondition(input)
  INPUT: input of type {request_type: "finnhub" | "rss" | "aggregator", 
                        response_code: int | None,
                        entry_age_seconds: int | None,
                        key_load_time: "import" | "call"}
  OUTPUT: boolean
  
  IF input.request_type == "finnhub" THEN
    RETURN input.response_code IN [401, 403]
           OR input.key_load_time == "import"
  ELSE IF input.request_type == "rss" THEN
    RETURN input.entry_age_seconds > STALENESS_THRESHOLD_SECONDS
  ELSE IF input.request_type == "aggregator" THEN
    RETURN (finnhub_source_failed OR rss_source_stale)
           AND response.status_field IS MISSING
  END IF
END FUNCTION
```

### Examples

- **Finnhub 401**: `get_stock_news("HIRECT")` → Finnhub returns 401 → current code logs generic "Finnhub returned 401 for HIRECT" at WARNING level → returns `[]` with no auth-specific indication
- **Finnhub 403**: `get_stock_news("MOTHERSON")` → Finnhub returns 403 → same generic warning → returns `[]` silently
- **Import-time key**: `finnhub_client` imported before `config.py` runs → `FINNHUB_API_KEY = ""` → all requests skipped with "FINNHUB_API_KEY not set" warning
- **Stale RSS**: Economic Times feed returns entry published 5 hours ago → displayed as current news → misleading trading decisions
- **Aggregator no status**: Both Finnhub failing and RSS stale → aggregator returns `{"tier1_critical": [], ...}` with no indication of degradation

## Expected Behavior

### Preservation Requirements

**Unchanged Behaviors:**
- When Finnhub returns HTTP 200 with valid news data, the system continues to return formatted items with `headline`, `source`, `datetime_str`, and `url` fields
- Rate limiting (1-second sleep between Finnhub calls) continues to be enforced
- RSS feeds with fresh entries continue to be parsed, deduplicated by title, and sorted by published date descending
- News prioritization into 4 tiers (critical, positions, watchlist, general) with per-tier limits remains unchanged
- Any unexpected exception continues to be caught gracefully, returning empty results without crashing
- The `format_for_prompt()` functions in both modules continue to work identically
- NSE symbol conversion (`RELIANCE` → `RELIANCE.NS`) remains unchanged

**Scope:**
All inputs that do NOT involve authentication failures (401/403), stale RSS entries, or health status queries should be completely unaffected by this fix. This includes:
- Successful Finnhub API calls (200 responses)
- Fresh RSS feed entries (within staleness threshold)
- Rate limiting behavior
- Tier prioritization logic
- Exception handling for network errors, timeouts, malformed responses

## Hypothesized Root Cause

Based on the bug description and code analysis, the most likely issues are:

1. **Module-level API key loading**: `FINNHUB_API_KEY: str = os.getenv("FINNHUB_API_KEY", "")` at line 15 of `finnhub_client.py` executes at import time. If this module is imported before `config.py` calls `load_dotenv()`, the key is empty. The fallback `api_key = FINNHUB_API_KEY or os.getenv("FINNHUB_API_KEY", "")` inside `get_stock_news()` partially mitigates this but relies on the module-level variable being falsy.

2. **No auth-specific error handling**: The code at lines 56-60 treats all non-200 responses identically with `logger.warning("Finnhub returned %d for %s", resp.status_code, symbol)`. HTTP 401/403 (authentication failure) is fundamentally different from 429 (rate limit) or 500 (server error) but gets the same generic treatment.

3. **No RSS staleness detection**: `macro_news._fetch_feed()` parses all entries from the feed regardless of age. The `published` field is stored but never compared against a freshness threshold. Old entries are returned as if they were current.

4. **No aggregator health reporting**: `LiveNewsAggregator.get_prioritized_news()` returns only the tier dict. There is no mechanism to communicate source health (which sources succeeded, which failed, which returned stale data) to the caller/UI.

## Correctness Properties

Property 1: Bug Condition - Authentication Error Handling

_For any_ Finnhub API response where the HTTP status code is 401 or 403, the fixed `get_stock_news()` function SHALL log an ERROR-level message containing the status code and an indication that the API key may be expired/invalid, and SHALL return an empty list without retrying.

**Validates: Requirements 2.1, 2.3**

Property 2: Bug Condition - Call-Time Key Loading

_For any_ invocation of `get_stock_news()`, the fixed function SHALL read `FINNHUB_API_KEY` from the environment at call time (via `os.getenv`), ensuring the key reflects the current environment state regardless of when the module was imported.

**Validates: Requirements 2.2**

Property 3: Bug Condition - RSS Staleness Filtering

_For any_ RSS feed entry where the published timestamp is older than the configured staleness threshold (default 7200 seconds / 2 hours), the fixed `get_macro_headlines()` function SHALL exclude that entry from the returned list and SHALL log a warning when all entries from a feed are stale.

**Validates: Requirements 2.4**

Property 4: Bug Condition - Aggregator Health Status

_For any_ call to `get_prioritized_news()`, the fixed function SHALL include a `status` field in the response dict indicating the health of each news source as "healthy", "degraded", or "failed".

**Validates: Requirements 2.5**

Property 5: Preservation - Successful Finnhub Responses

_For any_ Finnhub API response where the HTTP status code is 200 and the response body is a valid JSON list, the fixed `get_stock_news()` function SHALL produce the same result as the original function, preserving the existing parsing, formatting, and rate-limiting behavior.

**Validates: Requirements 3.1, 3.3**

Property 6: Preservation - Fresh RSS Entries and Tier Prioritization

_For any_ RSS feed entry where the published timestamp is within the staleness threshold, and for any aggregator call where sources are healthy, the fixed code SHALL produce the same deduplication, sorting, tier categorization, and per-tier limiting behavior as the original code.

**Validates: Requirements 3.2, 3.4, 3.5**

## Fix Implementation

### Changes Required

Assuming our root cause analysis is correct:

**File**: `news/finnhub_client.py`

**Function**: `get_stock_news()`

**Specific Changes**:
1. **Remove module-level key**: Delete `FINNHUB_API_KEY: str = os.getenv("FINNHUB_API_KEY", "")` at module level. Read the key exclusively inside `get_stock_news()` via `os.getenv("FINNHUB_API_KEY", "")`.

2. **Add auth error detection**: After receiving the response, check for 401/403 specifically:
   ```python
   if resp.status_code in (401, 403):
       logger.error(
           "Finnhub API key authentication failed (%d) for %s — key may be expired or invalid",
           resp.status_code, symbol
       )
       return []
   ```

3. **Preserve generic warning for other errors**: Keep the existing generic warning for non-200 responses that are not 401/403 (e.g., 429, 500).

4. **Return auth failure indicator**: Add a module-level flag or return metadata that the aggregator can query to determine Finnhub health status.

---

**File**: `news/macro_news.py`

**Function**: `_fetch_feed()` and `get_macro_headlines()`

**Specific Changes**:
1. **Add staleness threshold constant**: `_STALENESS_THRESHOLD_SECONDS = int(os.getenv("NEWS_STALENESS_THRESHOLD", "7200"))` (default 2 hours).

2. **Parse published dates**: Use `email.utils.parsedate_to_datetime()` or `dateutil.parser.parse()` to convert RSS `published` strings to datetime objects.

3. **Filter stale entries**: In `_fetch_feed()`, compare each entry's published time against `datetime.now() - timedelta(seconds=_STALENESS_THRESHOLD_SECONDS)`. Exclude entries older than the threshold.

4. **Log staleness warning**: When all entries from a feed are filtered out as stale, log a WARNING: `"RSS feed %s returned only stale entries (oldest: %s)"`.

5. **Return staleness metadata**: Track whether feeds returned fresh content for the aggregator's health reporting.

---

**File**: `news/live_news_aggregator.py`

**Function**: `get_prioritized_news()`

**Specific Changes**:
1. **Add status tracking**: Initialize a `source_status` dict tracking health of each source (`finnhub`, `macro_rss`).

2. **Detect Finnhub failures**: If all Finnhub calls return empty (and the module reports auth failure), mark `finnhub` as `"failed"`. If some succeed, mark as `"degraded"`.

3. **Detect RSS staleness**: If `get_macro_headlines()` returns empty due to staleness, mark `macro_rss` as `"degraded"` or `"failed"`.

4. **Include status in response**: Add a `"status"` key to the returned dict:
   ```python
   {
       "tier1_critical": [...],
       "tier2_positions": [...],
       "tier3_watchlist": [...],
       "tier4_general": [...],
       "status": {
           "finnhub": "failed",      # or "healthy" or "degraded"
           "macro_rss": "healthy",   # or "degraded" or "failed"
           "overall": "degraded"     # worst of individual statuses
       }
   }
   ```

5. **Determine overall status**: `"failed"` if all sources failed, `"degraded"` if any source is not healthy, `"healthy"` if all sources returned fresh data.

---

**File**: `.env`

**Specific Changes**:
1. **Add placeholder with instructions**: Ensure `.env` contains:
   ```
   # Finnhub API key — get a free key at https://finnhub.io/register
   # Current key may be expired. Generate a new one from your Finnhub dashboard.
   FINNHUB_API_KEY=your_finnhub_api_key_here
   ```

## Testing Strategy

### Validation Approach

The testing strategy follows a two-phase approach: first, surface counterexamples that demonstrate the bug on unfixed code, then verify the fix works correctly and preserves existing behavior.

### Exploratory Bug Condition Checking

**Goal**: Surface counterexamples that demonstrate the bug BEFORE implementing the fix. Confirm or refute the root cause analysis. If we refute, we will need to re-hypothesize.

**Test Plan**: Write tests that mock Finnhub API responses with 401/403 status codes and verify the current code's logging behavior. Test RSS parsing with old entries. Run these tests on the UNFIXED code to observe the deficient behavior.

**Test Cases**:
1. **Auth 401 Test**: Mock Finnhub returning 401 for "HIRECT" → observe that current code logs WARNING (not ERROR) with no auth-specific message (will demonstrate bug on unfixed code)
2. **Auth 403 Test**: Mock Finnhub returning 403 for "MOTHERSON" → observe same generic warning behavior (will demonstrate bug on unfixed code)
3. **Module Import Order Test**: Import `finnhub_client` before `load_dotenv()` runs → observe that `FINNHUB_API_KEY` module variable is empty (will demonstrate bug on unfixed code)
4. **Stale RSS Test**: Mock RSS feed with entries from 5 hours ago → observe that all entries are returned without filtering (will demonstrate bug on unfixed code)
5. **Aggregator Status Test**: Call `get_prioritized_news()` with all sources failing → observe no `status` field in response (will demonstrate bug on unfixed code)

**Expected Counterexamples**:
- 401/403 responses produce only WARNING-level logs with generic message, no auth-specific indication
- Module-level key is empty string when imported before dotenv
- Stale RSS entries pass through unfiltered
- Aggregator response has no health/status metadata

### Fix Checking

**Goal**: Verify that for all inputs where the bug condition holds, the fixed function produces the expected behavior.

**Pseudocode:**
```
FOR ALL input WHERE isBugCondition(input) DO
  IF input.request_type == "finnhub" AND input.response_code IN [401, 403] THEN
    result := get_stock_news_fixed(input.symbol)
    ASSERT result == []
    ASSERT log_contains(ERROR, "authentication failed")
    ASSERT log_contains(str(input.response_code))
  ELSE IF input.request_type == "finnhub" AND input.key_load_time == "call" THEN
    result := get_stock_news_fixed(input.symbol)
    ASSERT api_key_read_from_env_at_call_time()
  ELSE IF input.request_type == "rss" AND input.entry_age > threshold THEN
    result := get_macro_headlines_fixed()
    ASSERT stale_entries_excluded(result, threshold)
  ELSE IF input.request_type == "aggregator" THEN
    result := get_prioritized_news_fixed(...)
    ASSERT "status" IN result
    ASSERT result["status"]["overall"] IN ["healthy", "degraded", "failed"]
  END IF
END FOR
```

### Preservation Checking

**Goal**: Verify that for all inputs where the bug condition does NOT hold, the fixed function produces the same result as the original function.

**Pseudocode:**
```
FOR ALL input WHERE NOT isBugCondition(input) DO
  ASSERT get_stock_news_original(input) == get_stock_news_fixed(input)  # for 200 responses
  ASSERT get_macro_headlines_original(input) == get_macro_headlines_fixed(input)  # for fresh entries
  ASSERT prioritize_original(input) == prioritize_fixed(input)  # tier logic unchanged
END FOR
```

**Testing Approach**: Property-based testing is recommended for preservation checking because:
- It generates many random valid Finnhub responses and verifies parsing is unchanged
- It generates RSS entries with various ages near the threshold boundary
- It catches edge cases in date parsing and tier categorization that manual tests might miss
- It provides strong guarantees that the happy path is completely unaffected

**Test Plan**: Observe behavior on UNFIXED code first for successful API calls and fresh RSS entries, then write property-based tests capturing that behavior.

**Test Cases**:
1. **Finnhub 200 Preservation**: Mock Finnhub returning 200 with various valid JSON payloads → verify fixed code returns identical results to original
2. **Fresh RSS Preservation**: Mock RSS feeds with entries published within last hour → verify fixed code returns identical results to original
3. **Rate Limiting Preservation**: Verify 1-second sleep between calls is maintained in fixed code
4. **Tier Prioritization Preservation**: Feed various news items through aggregator → verify tier assignment and limits are identical
5. **Exception Handling Preservation**: Simulate network timeouts, malformed JSON → verify fixed code handles gracefully like original

### Unit Tests

- Test `get_stock_news()` with mocked 401 response → assert ERROR log and empty return
- Test `get_stock_news()` with mocked 403 response → assert ERROR log and empty return
- Test `get_stock_news()` with mocked 200 response → assert correct parsing (preservation)
- Test `get_stock_news()` with mocked 500 response → assert WARNING log (not ERROR)
- Test `get_stock_news()` reads key from env at call time, not import time
- Test `get_macro_headlines()` filters entries older than 2 hours
- Test `get_macro_headlines()` keeps entries younger than 2 hours
- Test `get_macro_headlines()` logs warning when feed is entirely stale
- Test `get_prioritized_news()` includes `status` field with correct health values
- Test `get_prioritized_news()` status is "healthy" when all sources succeed
- Test `get_prioritized_news()` status is "failed" when Finnhub auth fails

### Property-Based Tests

- Generate random valid Finnhub JSON responses (lists of news items with various fields) → verify fixed `get_stock_news()` produces identical output to original for 200 responses
- Generate random RSS entry ages (0 to 86400 seconds) → verify entries within threshold are kept and entries beyond threshold are filtered
- Generate random combinations of source health states → verify aggregator `status` field correctly reflects overall health
- Generate random news items with various keywords → verify tier prioritization is unchanged

### Integration Tests

- Test full flow: mock Finnhub 401 + fresh RSS → verify aggregator returns macro news with `status.finnhub = "failed"` and `status.macro_rss = "healthy"`
- Test full flow: mock Finnhub 200 + stale RSS → verify aggregator returns stock news with `status.finnhub = "healthy"` and `status.macro_rss = "degraded"`
- Test full flow: both sources healthy → verify `status.overall = "healthy"` and all tiers populated correctly
- Test full flow: both sources failed → verify `status.overall = "failed"` and empty tiers with appropriate logging
