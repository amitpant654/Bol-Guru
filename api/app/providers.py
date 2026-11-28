"""REL-05: one retry policy for provider HTTP calls (docs/research/openai-realtime.md §G, §K).

- Retried: 429 rate limits (e.g. `slow_down`), 500/502/503/504, timeouts and network errors.
- `Retry-After` is a minimum: wait at least that long plus a little jitter; otherwise
  exponential backoff with jitter. Bounded attempts.
- Never retried: quota, billing and spend errors, which need a person to act.
"""

import asyncio
import random
from collections.abc import Awaitable, Callable

import httpx

RETRYABLE_STATUS = {429, 500, 502, 503, 504}
NO_RETRY_CODES = {
    "credit_balance_exhausted",
    "organization_spend_limit_exceeded",
    "project_spend_limit_exceeded",
    "organization_usage_limit_exceeded",
    "insufficient_quota",
}
RETRIES = 3
BASE_S = 0.5
CAP_S = 8.0
sleep = asyncio.sleep  # module attribute so tests can run without waiting


def needs_action(r: httpx.Response) -> bool:
    """A quota/billing/spend error: retrying cannot help."""
    try:
        err = (r.json() or {}).get("error") or {}
    except ValueError:
        return False
    return bool({str(err.get("code")), str(err.get("type"))} & NO_RETRY_CODES)


def retry_after(r: httpx.Response) -> float:
    try:
        return max(0.0, float(r.headers.get("retry-after", "0")))
    except ValueError:
        return 0.0  # an HTTP-date: fall back to backoff


def backoff(attempt: int) -> float:
    return float(min(CAP_S, BASE_S * 2**attempt))


async def with_retries(send: Callable[[], Awaitable[httpx.Response]]) -> httpx.Response:
    """Run `send` until it succeeds, fails for good, or the retry budget is spent."""
    for attempt in range(RETRIES + 1):
        last = attempt == RETRIES
        try:
            r = await send()
        except httpx.TimeoutException, httpx.TransportError:
            if last:
                raise
            wait = backoff(attempt)
        else:
            if r.status_code not in RETRYABLE_STATUS or needs_action(r) or last:
                return r
            wait = max(retry_after(r), backoff(attempt))
        await sleep(wait + random.uniform(0, 0.25))  # noqa: S311  # jitter, not crypto
    raise AssertionError("unreachable")
