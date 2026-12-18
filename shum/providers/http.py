"""Small HTTPS client: certificate checks always on, polite rate limit, size limits."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from typing import Callable

from .. import __version__

USER_AGENT = f"switchwave-ultimate-manager/{__version__}"
TIMEOUT = 20


class HttpError(Exception):
    """Network or server problem, message in Portuguese."""

    def __init__(self, message: str, code: int = 0):
        super().__init__(message)
        self.code = code


class RateLimiter:
    def __init__(self, min_interval: float):
        self.min_interval = min_interval
        self._last = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            delay = self._last + self.min_interval - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self._last = time.monotonic()


def _open(req: urllib.request.Request, timeout: float):
    if not req.full_url.startswith("https://"):
        raise HttpError("Somente HTTPS é permitido")
    try:
        return urllib.request.urlopen(req, timeout=timeout)  # default SSL context: certificates verified
    except urllib.error.HTTPError as e:
        raise HttpError(f"O servidor respondeu com erro {e.code}", e.code) from None
    except urllib.error.URLError as e:
        raise HttpError(f"Sem conexão com o servidor ({e.reason})") from None
    except TimeoutError:
        raise HttpError("O servidor demorou demais para responder") from None


def post_json(url: str, payload: dict, limiter: RateLimiter | None = None, timeout: float = TIMEOUT) -> dict:
    if limiter:
        limiter.wait()
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    with _open(req, timeout) as r:
        data = r.read(20 * 1024 * 1024)
    try:
        return json.loads(data)
    except ValueError:
        raise HttpError("Resposta inesperada do servidor") from None


def post_form(url: str, form: dict, timeout: float = TIMEOUT) -> dict:
    import urllib.parse

    req = urllib.request.Request(url, data=urllib.parse.urlencode(form).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded",
                                          "User-Agent": USER_AGENT})
    with _open(req, timeout) as r:
        data = r.read(1024 * 1024)
    try:
        return json.loads(data)
    except ValueError:
        raise HttpError("Resposta inesperada do servidor") from None


def get_text(url: str, limiter: RateLimiter | None = None, timeout: float = TIMEOUT, max_bytes: int = 8 * 1024 * 1024,
             headers: dict | None = None) -> str:
    return get_bytes(url, limiter, timeout, max_bytes, headers).decode("utf-8", "replace")


def get_bytes(url: str, limiter: RateLimiter | None = None, timeout: float = TIMEOUT, max_bytes: int = 8 * 1024 * 1024,
              headers: dict | None = None) -> bytes:
    if limiter:
        limiter.wait()
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with _open(req, timeout) as r:
        data = r.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HttpError("Resposta grande demais")
    return data


def get_json(url: str, limiter: RateLimiter | None = None, timeout: float = TIMEOUT, headers: dict | None = None,
             retries: int = 0) -> dict:
    """retries: extra attempts after 503/429 ("slow down"), waiting 2 s, 4 s, 8 s…"""
    for attempt in range(retries + 1):
        if limiter:
            limiter.wait()
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json",
                                                   **(headers or {})})
        try:
            with _open(req, timeout) as r:
                data = r.read(20 * 1024 * 1024)
            break
        except HttpError as e:
            if e.code not in (429, 503) or attempt == retries:
                raise
            time.sleep(2 ** (attempt + 1))
    try:
        return json.loads(data)
    except ValueError:
        raise HttpError("Resposta inesperada do servidor") from None


def download(url: str, dest: str, max_bytes: int, progress: Callable[[int, int], None] | None = None,
             cancel: Callable[[], bool] | None = None, limiter: RateLimiter | None = None) -> int:
    """Stream url into dest (a new file). Returns the size. Refuses anything over max_bytes."""
    if limiter:
        limiter.wait()
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    done = 0
    with _open(req, 60) as r, open(dest, "xb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        if total > max_bytes:
            raise HttpError(f"Arquivo grande demais ({total // 1048576} MB)")
        while True:
            if cancel and cancel():
                raise HttpError("Download cancelado")
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            done += len(chunk)
            if done > max_bytes:
                raise HttpError("Arquivo grande demais")
            f.write(chunk)
            if progress:
                progress(done, total)
    if total and done != total:
        raise HttpError("Download incompleto")
    return done
