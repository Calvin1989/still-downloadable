"""检测下载地址：只请求文件开头 range_bytes 个字节，记录事实。

整个项目里只有这个文件发网络请求。解析返回信息的函数是纯函数，单独测试。
"""

from __future__ import annotations

import socket
import ssl
import threading
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from sdl.config import Config
from sdl.formats import detect
from sdl.models import Check

_HEX_BYTES = 16  # 记录开头多少字节的十六进制，排查用


def parse_total(status: int, headers: Mapping[str, str]) -> int | None:
    """从返回信息里读出文件总大小，读不到返回 None。"""
    if status == 206:
        total = (headers.get("Content-Range") or "").rpartition("/")[2].strip()
        return int(total) if total.isdigit() else None
    length = (headers.get("Content-Length") or "").strip()
    return int(length) if length.isdigit() else None


def find_marker(body: bytes, cfg: Config) -> str:
    text = body.decode("utf-8", errors="replace")
    if any(m in text for m in cfg.gdrive_quota_markers):
        return "gdrive_quota"
    if any(m in text for m in cfg.gdrive_confirm_markers):
        return "gdrive_confirm"
    return ""


def error_kind(exc: BaseException) -> str:
    """把网络异常归成几类：dns / timeout / reset / ssl / other:<类名>。"""
    reason = exc.reason if isinstance(exc, URLError) else exc
    if isinstance(reason, socket.gaierror):
        return "dns"
    if isinstance(reason, TimeoutError | socket.timeout):
        return "timeout"
    if isinstance(reason, ConnectionResetError):
        return "reset"
    if isinstance(reason, ssl.SSLError):
        return "ssl"
    return f"other:{type(reason).__name__}"


def _open(url: str, cfg: Config) -> tuple[int, Mapping[str, str], bytes, str]:
    """发一次只取开头的请求，网络错误照常抛出。

    返回 (状态码, 返回信息, 开头的字节, 跳转后的地址)。
    """
    req = Request(
        url,
        headers={"Range": f"bytes=0-{cfg.range_bytes - 1}", "User-Agent": cfg.user_agent},
    )
    try:
        resp = urlopen(req, timeout=cfg.timeout_seconds)
    except HTTPError as e:  # 4xx、5xx：也读一小段正文（Google Drive 的提示页可能带错误状态码）
        resp = e
    with resp:
        body = resp.read(cfg.range_bytes)  # 读到这么多就停，服务器不理 Range 也不会下完整个文件
        status = resp.code if isinstance(resp, HTTPError) else resp.status
        return status, resp.headers, body, resp.geturl() or url


def fetch_head(url: str, cfg: Config) -> bytes:
    """取文件开头的原始字节（做测试样例用）。"""
    return _open(url, cfg)[2]


def probe_url(url: str, cfg: Config, now: datetime) -> Check:
    date, hhmm = now.strftime("%Y-%m-%d"), now.strftime("%H:%M")
    try:
        status, headers, body, final_url = _open(url, cfg)
    except Exception as e:  # noqa: BLE001 - 所有网络错误都要记下来，不能让一个地址拖垮整轮检测
        return _failed(date, hhmm, url, error_kind(e))
    content_type = headers.get("Content-Type") or ""
    return Check(
        date=date,
        time=hhmm,
        url=url,
        http_status=status,
        final_host=urlsplit(final_url).hostname or "",
        content_type=content_type,
        total_bytes=parse_total(status, headers) if status in (200, 206) else None,
        detected=detect(body, content_type),
        head_hex=body[:_HEX_BYTES].hex(),
        page_marker=find_marker(body, cfg),
        error="",
    )


def _failed(date: str, hhmm: str, url: str, error: str) -> Check:
    return Check(date, hhmm, url, None, "", "", None, "unknown", "", "", error)


def probe_all(urls: list[str], cfg: Config, now: datetime | None = None) -> list[Check]:
    """并行检测，同一个网站同时最多 cfg.per_host 个请求。返回顺序和 urls 相同。"""
    now = now or datetime.now(UTC)
    limits = {h: threading.Semaphore(cfg.per_host) for h in {_host(u) for u in urls}}

    def one(url: str) -> Check:
        with limits[_host(url)]:
            return probe_url(url, cfg, now)

    with ThreadPoolExecutor(max_workers=cfg.workers) as pool:
        return list(pool.map(one, urls))


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()
