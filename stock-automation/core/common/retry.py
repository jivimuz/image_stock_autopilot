"""Retry logic for transient failures (network calls, provider APIs).

Does not retry on errors that are clearly permanent (bad credentials,
4xx client errors other than 429) - retrying those just wastes quota and
hides the real problem from the user.
"""
from __future__ import annotations

import time
from functools import wraps
from typing import Callable, TypeVar

T = TypeVar("T")

TRANSIENT_HTTP_STATUSES = {408, 429, 500, 502, 503, 504}


class PermanentError(Exception):
    """Raised by callables to signal retrying would not help."""


def is_transient_http_error(exc: BaseException) -> bool:
    status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
    if status is None:
        response = getattr(exc, "response", None)
        status = getattr(response, "status_code", None)
    return status in TRANSIENT_HTTP_STATUSES


def with_retry(
    max_attempts: int = 4,
    base_delay: float = 1.5,
    max_delay: float = 30.0,
    retry_on: Callable[[BaseException], bool] | None = None,
):
    """Decorator: exponential backoff with jitter-free deterministic delay.

    `retry_on` decides whether a given exception is worth retrying; default
    retries anything that isn't a PermanentError.
    """

    def _default_retry_on(exc: BaseException) -> bool:
        return not isinstance(exc, PermanentError)

    predicate = retry_on or _default_retry_on

    def decorator(fn: Callable[..., T]) -> Callable[..., T]:
        @wraps(fn)
        def wrapper(*args, **kwargs) -> T:
            last_exc: BaseException | None = None
            for attempt in range(1, max_attempts + 1):
                try:
                    return fn(*args, **kwargs)
                except Exception as exc:  # noqa: BLE001
                    last_exc = exc
                    if not predicate(exc) or attempt == max_attempts:
                        raise
                    delay = min(max_delay, base_delay * (2 ** (attempt - 1)))
                    time.sleep(delay)
            raise last_exc  # pragma: no cover
        return wrapper
    return decorator
