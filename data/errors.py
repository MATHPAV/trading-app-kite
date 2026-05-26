"""
Custom exceptions for the Kite Connect data layer.
"""


class KiteAuthError(Exception):
    """
    Raised when Kite Connect authentication fails or the access token
    is missing, expired, or invalid.
    """

    def __init__(self, message: str = "Kite authentication failed. Please re-login."):
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:
        return self.message


class KiteDataError(Exception):
    """
    Raised when a Kite Connect data fetch fails — e.g. invalid symbol,
    API error, or unexpected response format.
    """

    def __init__(self, message: str = "Kite data fetch failed.", symbol: str = ""):
        self.symbol = symbol
        full_message = f"[{symbol}] {message}" if symbol else message
        super().__init__(full_message)
        self.message = full_message

    def __str__(self) -> str:
        return self.message


class KiteRateLimitError(Exception):
    """
    Raised when the Kite Connect API rate limit is exceeded.

    The scanner layer (Task 5) should catch this and retry with exponential
    backoff. A suggested starting point:

        for attempt in range(1, max_retries + 1):
            try:
                return fetch(...)
            except KiteRateLimitError:
                if attempt == max_retries:
                    raise
                time.sleep(2 ** attempt)   # 2s, 4s, 8s …
    """

    def __init__(self, message: str = "Kite API rate limit exceeded. Please wait before retrying."):
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:
        return self.message
