# Bugfix Requirements Document

## Introduction

The Finnhub news integration in the trading app is broken. The Finnhub API returns HTTP 403 (Forbidden) errors, causing stock-specific news to be unavailable. Additionally, RSS feeds (Economic Times, Google News) return stale content that is hours old with no freshness validation. The root causes are: (1) the `FINNHUB_API_KEY` may be expired/invalid and the client has no specific handling for authentication failures, (2) the API key is loaded at module import time before `dotenv` runs in some execution paths, and (3) RSS feeds have no staleness detection or fallback mechanism. The result is that the News tab shows no stock news and outdated macro headlines, degrading the trading decision workflow.

## Bug Analysis

### Current Behavior (Defect)

1.1 WHEN the Finnhub API key is expired or invalid THEN the system silently returns empty news lists with no indication of authentication failure to the user or logs

1.2 WHEN `finnhub_client.py` is imported before `config.py` loads the `.env` file THEN the module-level `FINNHUB_API_KEY` variable is empty string, causing all Finnhub requests to be skipped silently

1.3 WHEN Finnhub returns HTTP 403 (Forbidden) THEN the system treats it the same as any non-200 response, logging a generic warning without distinguishing auth failure from transient errors

1.4 WHEN RSS feeds return entries that are more than 2 hours old THEN the system displays them as current news without any staleness indicator or warning

1.5 WHEN both Finnhub and RSS feeds fail or return stale data THEN the aggregator returns empty/stale results with no health status or degradation signal to the UI layer

### Expected Behavior (Correct)

2.1 WHEN the Finnhub API key is expired or invalid (403 response) THEN the system SHALL log a clear ERROR-level message indicating "Finnhub API key authentication failed (403) — key may be expired" and return an empty list

2.2 WHEN `finnhub_client.py` needs the API key THEN the system SHALL read `FINNHUB_API_KEY` from the environment at call time (not module import time) to ensure `dotenv` has loaded the `.env` file

2.3 WHEN Finnhub returns HTTP 403 THEN the system SHALL distinguish this from transient errors by logging a specific authentication failure message and SHALL NOT retry the request (unlike 5xx errors which could be retried)

2.4 WHEN RSS feed entries are older than a configurable staleness threshold (default 2 hours) THEN the system SHALL filter out stale entries and log a warning indicating the feed is returning outdated content

2.5 WHEN news sources are degraded (Finnhub auth failing, RSS stale) THEN the aggregator SHALL include a `status` field in its response indicating which sources are healthy, degraded, or failed

### Unchanged Behavior (Regression Prevention)

3.1 WHEN the Finnhub API key is valid and the API returns 200 THEN the system SHALL CONTINUE TO return formatted stock news items with headline, source, datetime_str, and url fields

3.2 WHEN RSS feeds return fresh entries (within staleness threshold) THEN the system SHALL CONTINUE TO parse, deduplicate, and sort headlines by published date descending

3.3 WHEN Finnhub rate limiting is needed (60 calls/min) THEN the system SHALL CONTINUE TO enforce the 1-second sleep between consecutive API calls

3.4 WHEN the aggregator prioritizes news into tiers (critical, positions, watchlist, general) THEN the system SHALL CONTINUE TO categorize and limit items per tier as before

3.5 WHEN any news source raises an unexpected exception THEN the system SHALL CONTINUE TO catch it gracefully and return empty results without crashing the application
