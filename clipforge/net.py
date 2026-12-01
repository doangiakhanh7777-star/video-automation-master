"""Gọi HTTP có thử lại cho lỗi tạm thời (429/5xx/timeout); hết lượt thì raise lỗi rõ ràng."""
import time
from collections.abc import Callable

import httpx

RETRY_STATUS = {429, 500, 502, 503, 504}
# Máy chủ quá tải (Gemini 503) thường kéo dài vài chục giây → chờ tăng dần, tổng ~1 phút.
RETRY_DELAYS = (2, 4, 8, 16, 30)
MAX_RETRY_AFTER = 60


# Mã lỗi trong body (ElevenLabs: detail.status; OpenAI: error.code) — phân biệt hết credit với key sai.
QUOTA_CODES = {"quota_exceeded", "insufficient_quota"}
CODE_HINTS = {**{c: "hết credit/quota" for c in QUOTA_CODES}, "missing_permissions": "API key thiếu quyền",
              "invalid_api_key": "API key sai hoặc hết hạn"}


class APIError(RuntimeError):
    def __init__(self, msg: str, status: int | None = None, code: str = ""):
        super().__init__(msg)
        self.status, self.code = status, code


def _wait_for(resp: httpx.Response | None, attempt: int) -> float:
    """Theo header Retry-After (giây) nếu có, không thì theo RETRY_DELAYS."""
    if resp is not None and (ra := resp.headers.get("retry-after", "").strip()).isdigit():
        return min(float(ra), MAX_RETRY_AFTER)
    return RETRY_DELAYS[min(attempt, len(RETRY_DELAYS) - 1)]


def _detail(resp: httpx.Response) -> tuple[str, str]:
    """→ (mã lỗi, thông điệp)."""
    try:
        body = resp.json()
    except ValueError:
        return "", resp.text[:300]
    if isinstance(body, dict):
        err = body.get("error") or body.get("detail") or body
        if isinstance(err, dict):
            return str(err.get("status") or err.get("code") or ""), str(err.get("message") or err)[:300]
        return "", str(err)[:300]
    return "", str(body)[:300]


def post(client: httpx.Client, url: str, **kw) -> httpx.Response:
    return request(client, "POST", url, **kw)


def request(client: httpx.Client, method: str, url: str, *, service: str, retries: int = len(RETRY_DELAYS),
            log: Callable[[str], None] | None = None, **kw) -> httpx.Response:
    for attempt in range(retries + 1):
        last = attempt == retries
        try:
            resp = client.request(method, url, **kw)
        except httpx.TimeoutException as e:
            if last:
                raise APIError(f"{service}: hết thời gian chờ phản hồi sau {retries + 1} lần thử ({e}).") from e
            reason, resp = "hết thời gian chờ", None
        except httpx.HTTPError as e:
            raise APIError(f"{service}: lỗi kết nối mạng ({e}).") from e
        else:
            if resp.status_code < 400:
                return resp
            if resp.status_code not in RETRY_STATUS or last:
                code, msg = _detail(resp)
                hint = CODE_HINTS.get(code) or {401: "API key sai hoặc hết hạn", 403: "không có quyền",
                                                429: "vượt giới hạn/quota"}.get(resp.status_code, "")
                tried = f" (đã thử {attempt + 1} lần)" if attempt else ""
                raise APIError(f"{service}: HTTP {resp.status_code} {hint}{tried} — {msg}".replace("  ", " "),
                               resp.status_code, code)
            reason = f"HTTP {resp.status_code} (máy chủ bận/quá tải)"
        wait = _wait_for(resp, attempt)
        if log:
            log(f"{service}: {reason} → thử lại lần {attempt + 1}/{retries} sau {wait:.0f}s")
        time.sleep(wait)
    raise AssertionError("unreachable")
