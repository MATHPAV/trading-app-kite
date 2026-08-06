# Implementation Plan

Fix the Finnhub news integration by addressing three related defects: (1) silent auth failure handling for 401/403 responses, (2) stale RSS feed entries displayed as current, and (3) missing health status in aggregator response.

## Tasks

- [x] 1. Write bug condition exploration test
  - [x] 1.1 Create test file `tests/test_finnhub_news_bug_condition.py` with tests that encode EXPECTED behavior (these will FAIL on unfixed code to confirm bug exists)
  - [x] 1.2 Test: Mock Finnhub returning 401 for "HIRECT" → assert ERROR log with "authentication failed" message
  - [x] 1.3 Test: Mock Finnhub returning 403 for "MOTHERSON" → assert ERROR log with auth-specific message
  - [x] 1.4 Test: Mock RSS feed with entries published 5 hours ago → assert stale entries are excluded from results
  - [x] 1.5 Test: Mock aggregator with Finnhub failing + RSS stale → assert response contains `status` field
  - [x] 1.6 Run tests on UNFIXED code — document that tests FAIL (confirming bug exists)
- [x] 2. Write preservation property tests
  - [x] 2.1 Create test file `tests/test_finnhub_news_preservation.py` with observation-first tests
  - [x] 2.2 Test: `get_stock_news()` with mocked 200 response returns formatted items with headline, source, datetime_str, url
  - [x] 2.3 Test: `get_macro_headlines()` with fresh RSS entries returns deduplicated, sorted results
  - [x] 2.4 Test: `LiveNewsAggregator.get_prioritized_news()` categorizes items into correct tiers
  - [x] 2.5 Test: Non-200/non-auth responses (500, 429) produce WARNING-level log (not ERROR)
  - [x] 2.6 Run tests on UNFIXED code — verify tests PASS (confirming baseline behavior)
- [x] 3. Implement fix
  - [x] 3.1 Fix `news/finnhub_client.py` — remove module-level FINNHUB_API_KEY, read at call time, add 401/403 ERROR logging
  - [x] 3.2 Fix `news/macro_news.py` — add staleness threshold (default 2h), filter stale entries, log warning
  - [x] 3.3 Fix `news/live_news_aggregator.py` — add status dict with per-source health reporting
  - [x] 3.4 Update `.env` with Finnhub API key placeholder and instructions
  - [x] 3.5 Verify bug condition exploration test now PASSES
  - [x] 3.6 Verify preservation tests still PASS
- [x] 4. Checkpoint — run full test suite and verify no regressions

## Task Dependencies

```json
{"dependencies":{"1":[],"2":[],"3":["1","2"],"4":["3"]}}
```
