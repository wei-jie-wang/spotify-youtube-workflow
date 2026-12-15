import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class APIError(RuntimeError):
    def __init__(self, status, message, reason=None):
        self.status = status
        self.reason = reason
        super().__init__(message)


def reason(error):
    """Google's machine-readable error reason (e.g. quotaExceeded, invalid_grant); never the raw body."""
    try:
        body = json.loads(error.read() or b"{}")
    except (ValueError, OSError):
        return None
    detail = body.get("error") if isinstance(body, dict) else None
    if isinstance(detail, dict):
        found = (detail.get("errors") or [{}])[0].get("reason")
    else:
        found = detail
    return found if isinstance(found, str) and re.fullmatch(r"[A-Za-z_]{1,64}", found) else None


def request(url, params=None, headers=None, form=None, method=None, body=None, retries=3):
    """retries=1 for writes: a retried insert that had actually succeeded would duplicate it."""
    if params:
        url += "?" + urlencode(params)
    headers = dict(headers or {})
    data = urlencode(form).encode() if form is not None else None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    for attempt in range(retries):
        try:
            with urlopen(Request(url, data=data, headers=headers, method=method), timeout=30) as response:
                raw = response.read()
                return json.loads(raw) if raw else {}
        except HTTPError as e:
            if (e.code == 429 or e.code >= 500) and attempt < retries - 1:
                try:
                    delay = float(e.headers.get("Retry-After", 2 ** attempt))
                except ValueError:
                    delay = 2 ** attempt
                if delay <= 30:
                    time.sleep(max(0, delay))
                    continue
            why = reason(e)
            # Never print a request URL or body: they may contain an API key or token.
            raise APIError(e.code, f"API HTTP {e.code}{'（' + why + '）' if why else ''}；請確認授權、存取權限或配額，之後 resume。", why) from None
        except (URLError, TimeoutError):
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            raise APIError(0, "API 連線失敗；已完成的 checkpoint 可供 resume。") from None
