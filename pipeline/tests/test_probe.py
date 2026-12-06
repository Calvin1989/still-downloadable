import dataclasses
import socket
import ssl
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import URLError

import pytest
from local_server import serve

from sdl.config import load_config
from sdl.probe import error_kind, find_marker, parse_total, probe_all, probe_url

NOW = datetime(2026, 12, 7, 2, 17, tzinfo=UTC)


@pytest.fixture
def server(monkeypatch):
    for k in ("http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY"):
        monkeypatch.delenv(k, raising=False)
    base, paths, close = serve()
    base_paths = paths
    yield base, base_paths
    close()


@pytest.fixture
def cfg_with_markers(cfg):
    return dataclasses.replace(
        cfg, gdrive_quota_markers=("Quota exceeded",), gdrive_confirm_markers=("scan this file",)
    )


def test_parse_total():
    assert parse_total(206, {"Content-Range": "bytes 0-4095/170498071"}) == 170498071
    assert parse_total(206, {"Content-Range": "bytes 0-4095/*"}) is None
    assert parse_total(200, {"Content-Length": "123"}) == 123
    assert parse_total(200, {}) is None


def test_range_supported(server, cfg):
    base, _ = server
    c = probe_url(base + "/range.tar.gz", cfg, NOW)
    assert (c.http_status, c.total_bytes, c.detected) == (206, 1000000, "gzip")
    assert (c.date, c.time, c.error) == ("2026-12-07", "02:17", "")
    assert c.head_hex == "1f8b0800" + "00" * 12


def test_server_ignores_range_we_stop_early(server, cfg):
    base, _ = server
    t = time.monotonic()
    c = probe_url(base + "/norange.bin", cfg, NOW)
    assert c.http_status == 200 and c.total_bytes == 10000000
    assert time.monotonic() - t < 5  # 没有把 10 MB 读完


def test_chunked_has_no_size(server, cfg):
    base, _ = server
    c = probe_url(base + "/chunked.zip", cfg, NOW)
    assert c.total_bytes is None and c.detected == "zip"


def test_redirect_to_html_page(server, cfg):
    base, _ = server
    c = probe_url(base + "/moved.zip", cfg, NOW)
    assert c.http_status == 200 and c.detected == "html" and c.final_host == "127.0.0.1"


@pytest.mark.parametrize("path,status", [("/missing", 404), ("/limited", 429), ("/forbidden", 403)])
def test_error_statuses_recorded(server, cfg, path, status):
    base, _ = server
    c = probe_url(base + path, cfg, NOW)
    assert c.http_status == status and c.error == ""


def test_query_string_kept(server, cfg):
    base, paths = server
    c = probe_url(base + "/q?export=download&id=AbC-_1", cfg, NOW)
    assert c.detected == "gzip"
    assert paths[-1] == "/q?export=download&id=AbC-_1"


def test_probe_all_keeps_order(server, cfg):
    base, _ = server
    urls = [base + "/missing", base + "/range.tar.gz", base + "/limited"]
    assert [c.url for c in probe_all(urls, cfg, NOW)] == urls


def test_unreachable_port_is_network_error(cfg):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()  # 这个端口现在没有人监听
    c = probe_url(f"http://127.0.0.1:{port}/x.zip", cfg, NOW)
    assert c.http_status is None and c.error.startswith("other:")


@pytest.mark.parametrize(
    "exc,kind",
    [
        (URLError(socket.gaierror(-2, "Name or service not known")), "dns"),
        (URLError(TimeoutError("timed out")), "timeout"),
        (TimeoutError("timed out"), "timeout"),
        (ConnectionResetError(), "reset"),
        (URLError(ssl.SSLError("bad cert")), "ssl"),
        (URLError(ConnectionRefusedError()), "other:ConnectionRefusedError"),
        (ValueError("x"), "other:ValueError"),
    ],
)
def test_error_kind(exc, kind):
    assert error_kind(exc) == kind


def test_find_marker(cfg_with_markers):
    assert find_marker(b"<html>Quota exceeded for this file</html>", cfg_with_markers) == (
        "gdrive_quota"
    )
    assert find_marker(b"<html>can't scan this file for viruses</html>", cfg_with_markers) == (
        "gdrive_confirm"
    )
    assert find_marker(b"<html>nothing</html>", cfg_with_markers) == ""


def test_find_marker_without_configured_markers(cfg):
    assert find_marker(b"<html>Quota exceeded</html>", cfg) == ""


GDRIVE = Path(__file__).parent / "fixtures" / "gdrive"


@pytest.mark.parametrize(
    "name,marker",
    [
        ("0B7EVK8r0v71pZjFTYXZWM3FlRnM.html", "gdrive_confirm"),  # CelebA，1.3G
        ("1Ka0XfEMiwgCYPdTI-vv6eUElOBnKFKQ2.html", "gdrive_confirm"),  # PCam，6.0G
        ("1lvsqvsFi3W-pE1SqNZI0s8NR9rC1tsja.html", "gdrive_confirm"),  # PubMed，839M
        ("137RyRjvTBkBiIfeYBNZBtViDHQ6_Ewsp.html", ""),  # 文件不存在的 404 页
    ],
)
def test_real_google_drive_pages(name, marker):
    # 真实页面，2026-12-06 由 sample-gdrive 工作流在 GitHub Actions 上抓取；用正式配置
    assert find_marker((GDRIVE / name).read_bytes(), load_config()) == marker
