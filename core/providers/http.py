import requests

import constants
from core.errors import LLMGatewayError, ProviderHTTPError


def post_json(provider: str, url: str, *, headers: dict, payload: dict) -> dict:
    """Send an upstream request and normalize transport, HTTP, and JSON errors."""
    response = _send_request(provider, url, headers=headers, payload=payload)
    if not 200 <= response.status_code < 300:
        raise ProviderHTTPError(provider, response.status_code)
    return _decode_json(provider, response)


def _send_request(
    provider: str, url: str, *, headers: dict, payload: dict
) -> requests.Response:
    """Wrap transport errors before any HTTP status or body is available."""
    try:
        return requests.post(
            url, headers=headers, json=payload, timeout=constants.DEFAULT_TIMEOUT
        )
    except requests.Timeout as exc:
        raise LLMGatewayError(f"{provider} request timed out.") from exc
    except requests.ConnectionError as exc:
        raise LLMGatewayError(f"{provider} connection failed.") from exc
    except requests.RequestException as exc:
        raise LLMGatewayError(f"{provider} request failed.") from exc


def _decode_json(provider: str, response: requests.Response) -> dict:
    """Read a successful response as the JSON object expected by adapters."""
    try:
        data = response.json()
    except ValueError as exc:
        raise LLMGatewayError(f"Invalid {provider} response.") from exc
    if not isinstance(data, dict):
        raise LLMGatewayError(f"Invalid {provider} response.")
    return data
