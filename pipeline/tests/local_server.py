"""测试用的本地 HTTP 服务器，模拟各种下载地址的返回。只监听 127.0.0.1。"""

from __future__ import annotations

import contextlib
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

GZIP_HEAD = b"\x1f\x8b\x08\x00" + b"\x00" * 4092
ZIP_HEAD = b"PK\x03\x04" + b"\x00" * 100
HTML = b"<!DOCTYPE html><html><body>Sign in</body></html>"


class Handler(BaseHTTPRequestHandler):
    paths: list[str]  # 由 serve() 设置，记录收到的完整路径

    def log_message(self, *args):  # 安静
        pass

    def _send(self, status: int, body: bytes, headers: dict[str, str]) -> None:
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            self.wfile.write(body)

    def do_GET(self):  # noqa: C901 - 路由表
        self.paths.append(self.path)
        p = self.path.split("?")[0]
        if p == "/range.tar.gz":
            self._send(
                206,
                GZIP_HEAD,
                {"Content-Range": "bytes 0-4095/1000000", "Content-Length": str(len(GZIP_HEAD))},
            )
        elif p == "/norange.bin":
            self.send_response(200)
            self.send_header("Content-Length", "10000000")
            self.end_headers()
            chunk = b"\x00" * 65536
            try:
                for _ in range(10000000 // 65536 + 1):  # 慢慢发：整个读完要 15 秒以上
                    self.wfile.write(chunk)
                    time.sleep(0.1)
            except (BrokenPipeError, ConnectionResetError):
                pass
        elif p == "/chunked.zip":
            self.send_response(200)
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                self.wfile.write(b"%x\r\n%s\r\n0\r\n\r\n" % (len(ZIP_HEAD), ZIP_HEAD))
        elif p == "/missing":
            self._send(404, b"not found", {})
        elif p == "/limited":
            self._send(429, b"slow down", {})
        elif p == "/forbidden":
            self._send(403, b"<Error>AccessDenied</Error>", {"Content-Type": "application/xml"})
        elif p == "/moved.zip":
            self._send(302, b"", {"Location": "/login"})
        elif p == "/login":
            self._send(200, HTML, {"Content-Type": "text/html", "Content-Length": str(len(HTML))})
        elif p == "/q":
            self._send(200, GZIP_HEAD, {"Content-Length": str(len(GZIP_HEAD))})
        else:
            self._send(500, b"unknown route", {})


def serve():
    """启动服务器，返回 (基地址, 收到的路径列表, 关闭函数)。"""
    paths: list[str] = []
    handler = type("H", (Handler,), {"paths": paths})
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def close():
        httpd.shutdown()
        httpd.server_close()

    return base, paths, close
