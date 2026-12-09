class LLMGatewayError(Exception):
    """Raised when the gateway cannot return a valid response."""


class InvalidChatRequest(LLMGatewayError):
    """Identify input errors so callers can distinguish them from upstream failures."""


class PricingUnavailable(InvalidChatRequest):
    """Block calls to unpriced models while a spending limit is enabled."""


class SpendLimitExceeded(LLMGatewayError):
    """Reject new upstream work after recorded spend reaches the daily limit."""


class UsageStoreError(LLMGatewayError):
    """Report unavailable usage accounting separately from provider failures."""


class ProviderHTTPError(LLMGatewayError):
    """Expose the upstream HTTP status so routing can act on it."""

    def __init__(self, provider: str, status_code: int):
        self.status_code = status_code
        super().__init__(f"{provider} API error (HTTP {status_code}).")
