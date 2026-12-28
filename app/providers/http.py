import requests

from app import constants
from app.errors import LLMGatewayError, ProviderHTTPError


def post_json(provider: str, url: str, *, headers: dict, payload: dict) -> dict:
    """Send an upstream request and normalize transport, HTTP, and JSON errors."""
    response = send_request(provider, url, headers=headers, payload=payload)
    check_status(provider, response)
    return _decode_json(provider, response)


def check_status(provider: str, response: requests.Response) -> None:
    """Give routing the same status error for buffered and streaming requests."""
    if not 200 <= response.status_code < 300:
        raise ProviderHTTPError(provider, response.status_code)


def send_request(
    provider: str, url: str, *, headers: dict, payload: dict, stream: bool = False
) -> requests.Response:
    """Wrap transport errors before any HTTP status or body is available."""
    try:
        return requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=constants.DEFAULT_TIMEOUT,
            stream=stream,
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
