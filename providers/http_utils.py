"""Shared HTTP helper: retry with back-off on rate limits / transient server errors."""
from __future__ import annotations

import json
import socket
import time
import urllib.error
import urllib.request

USER_AGENT = "Climate-GIS-Toolkit/2.1"
RETRY_STATUS = {429, 500, 502, 503, 504}


class ProviderError(RuntimeError):
    """A provider request failed in a way the user should be told about (friendly message)."""


def _http_message(err: urllib.error.HTTPError) -> str:
    try:
        body = err.read().decode("utf-8", errors="ignore").strip()[:300]
    except Exception:
        body = ""
    if err.code == 429:
        return "Rate limit reached (HTTP 429). Please wait a minute and try again, or request a smaller area/period."
    return f"HTTP Error {err.code}: {body or err.reason}"


def fetch_bytes(url: str, timeout: float = 45, retries: int = 3, backoff: float = 2.0) -> bytes:
    """GET `url`; retry on 429/5xx/network errors with exponential back-off."""
    last_msg = "unknown error"
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as err:  # must come before URLError (its parent)
            last_msg = _http_message(err)
            if err.code not in RETRY_STATUS:
                raise ProviderError(last_msg) from err
        except urllib.error.URLError as err:
            last_msg = f"Network error: {err.reason}"
        except (socket.timeout, TimeoutError) as err:
            last_msg = "The server took too long to respond (timeout)."
            if attempt == retries:
                raise ProviderError(last_msg) from err
        if attempt < retries:
            time.sleep(backoff * (2 ** attempt))
    raise ProviderError(last_msg)


def fetch_json(url: str, timeout: float = 45, retries: int = 3, backoff: float = 2.0):
    raw = fetch_bytes(url, timeout=timeout, retries=retries, backoff=backoff)
    try:
        return json.loads(raw.decode("utf-8"))
    except ValueError as err:
        raise ProviderError("The server returned an invalid (non-JSON) response.") from err
