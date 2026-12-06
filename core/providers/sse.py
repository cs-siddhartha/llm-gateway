import json
from collections.abc import Callable, Generator, Iterable
from contextlib import closing

import requests

from core.errors import LLMGatewayError
from core.providers.http import check_status, send_request


def stream_text_deltas(
    provider: str,
    url: str,
    *,
    headers: dict,
    payload: dict,
    parse_event: Callable[[dict], tuple[bool, str | None]],
    done_marker: bytes | None = None,
) -> Generator[str]:
    """Yield text until an adapter recognizes its upstream completion signal."""
    with closing(_post_sse(provider, url, headers=headers, payload=payload)) as events:
        for data in events:
            if data == done_marker:
                return
            done, text = _parse_event(provider, data, parse_event)
            if done:
                return
            if text:
                yield text
    raise LLMGatewayError(f"{provider} stream ended before completion.")


def text_part(part: dict, kind: str) -> str | None:
    """Select text from a provider block or delta with the expected type."""
    return part["text"] if part["type"] == kind else None


def _parse_event(provider, data, parse_event):
    """Normalize malformed frames and upstream errors during a stream."""
    try:
        event = json.loads(data)
        if not isinstance(event, dict):
            raise TypeError("Expected a JSON object")
        if event.get("error") is not None:
            raise LLMGatewayError(f"{provider} reported a streaming error.")
        done, text = parse_event(event)
        if text is not None and not isinstance(text, str):
            raise TypeError("Expected a text delta")
    except (ValueError, AttributeError, KeyError, IndexError, TypeError) as exc:
        raise LLMGatewayError(f"Invalid {provider} streaming response.") from exc
    return done, text


def _post_sse(provider, url, *, headers, payload) -> Generator[bytes]:
    """Keep the response open while events are read and close it on cancellation."""
    headers = {**headers, "Accept": "text/event-stream"}
    with send_request(
        provider, url, headers=headers, payload=payload, stream=True
    ) as response:
        check_status(provider, response)
        try:
            # For chunked HTTP, requests can yield each upstream chunk as it arrives.
            chunk_size = None if response.raw.chunked else 1
            yield from _event_data(_lines(response.iter_content(chunk_size=chunk_size)))
        except requests.RequestException as exc:
            raise LLMGatewayError(f"{provider} stream interrupted.") from exc


def _lines(chunks: Iterable[bytes]) -> Generator[bytes]:
    """Split streaming bytes into lines even when an HTTP chunk ends mid-line."""
    buffer = bytearray()
    for chunk in chunks:
        buffer.extend(chunk)
        while (end := buffer.find(b"\n")) >= 0:
            line = bytes(buffer[:end]).removesuffix(b"\r")
            del buffer[: end + 1]
            yield line


def _event_data(lines: Iterable[bytes]) -> Generator[bytes]:
    """Read SSE data fields and dispatch one frame at each blank line."""
    parts = []
    for line in lines:
        if not line:
            if parts:
                yield b"\n".join(parts)
                parts.clear()
            continue

        field, _, value = line.partition(b":")
        if field == b"data":
            parts.append(value.removeprefix(b" "))
