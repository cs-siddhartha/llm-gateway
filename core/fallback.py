from collections.abc import Callable, Sequence
from http import HTTPStatus
from typing import Never

from core.errors import (
    LLMGatewayError,
    PricingUnavailable,
    ProviderHTTPError,
    SpendLimitExceeded,
    UsageStoreError,
)

FALLBACK_HTTP_STATUSES = {HTTPStatus.TOO_MANY_REQUESTS, HTTPStatus.SERVICE_UNAVAILABLE}


def run_with_fallbacks[Result](
    targets: Sequence[tuple[str, str]], attempt: Callable[[str, str], Result]
) -> Result:
    """Run targets in order until one succeeds or an error stops fallback."""
    failures = []
    for provider, model in targets:
        try:
            return attempt(provider, model)
        except PricingUnavailable, SpendLimitExceeded, UsageStoreError:
            raise
        except LLMGatewayError as exc:
            failures.append(exc)
            if not _can_fallback(exc):
                break

    _raise_attempt_failures(failures)


def _can_fallback(error: LLMGatewayError) -> bool:
    """Decide from the upstream error whether another target may be tried."""
    return (
        isinstance(error, ProviderHTTPError)
        and error.status_code in FALLBACK_HTTP_STATUSES
    )


def _raise_attempt_failures(failures: list[LLMGatewayError]) -> Never:
    """Preserve a lone error or report all failures after trying a backup."""
    if not failures:
        raise LLMGatewayError("At least one route target is required.")
    if len(failures) == 1:
        raise failures[0]

    backup_errors = " ".join(map(str, failures[1:]))
    raise LLMGatewayError(
        f"Primary request failed: {failures[0]} Fallback failed: {backup_errors}"
    ) from failures[-1]
