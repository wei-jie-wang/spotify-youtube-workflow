import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class APIError(RuntimeError):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


def request(url, params=None, headers=None, form=None):
    if params:
        url += "?" + urlencode(params)
    data = urlencode(form).encode() if form is not None else None
    for attempt in range(3):
        try:
            with urlopen(Request(url, data=data, headers=headers or {}), timeout=30) as response:
                return json.load(response)
        except HTTPError as e:
            if (e.code == 429 or e.code >= 500) and attempt < 2:
                try:
                    delay = float(e.headers.get("Retry-After", 2 ** attempt))
                except ValueError:
                    delay = 2 ** attempt
                if delay <= 30:
                    time.sleep(max(0, delay))
                    continue
            # Never print a request URL: it may contain an API key.
            raise APIError(e.code, f"API HTTP {e.code}；請確認授權、存取權限或配額，之後 resume。") from None
        except (URLError, TimeoutError):
            if attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise APIError(0, "API 連線失敗；已完成的 checkpoint 可供 resume。") from None
