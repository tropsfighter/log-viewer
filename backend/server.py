#!/usr/bin/env python3
"""HTTP server: /api/logs, /api/logs/files, static files from ../frontend."""

from __future__ import annotations

import json
import os
import socket
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from read_log_tail import read_log_tail

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT / "frontend"


def _resolve_logs_dir() -> Path:
    """目录内放 *.log；相对路径相对仓库根目录 ROOT，与启动时 cwd 无关。"""
    raw = (os.environ.get("LOGS_DIR") or "").strip()
    if not raw:
        return ROOT / "sample-logs"
    p = Path(os.path.expandvars(raw)).expanduser()
    if p.is_absolute():
        return p.resolve()
    return (ROOT / p).resolve()


LOGS_DIR = _resolve_logs_dir()

PORT = int(os.environ.get("PORT", "3000"))
try:
    MAX_LINES_CAP = max(1, int(os.environ.get("MAX_LINES", "500")))
except ValueError:
    MAX_LINES_CAP = 500
LOG_FILE_PATH = os.environ.get("LOG_FILE_PATH")

MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
}


def list_log_file_names() -> list[str]:
    names: list[str] = []
    for entry in os.scandir(LOGS_DIR):
        if entry.is_file() and entry.name.lower().endswith(".log"):
            names.append(entry.name)
    return sorted(names, key=str.lower)


def resolve_logs_dir_file(file_param: str) -> dict | None:
    if not file_param or not isinstance(file_param, str):
        return None
    trimmed = file_param.strip()
    if not trimmed:
        return None
    if "/" in trimmed or "\\" in trimmed:
        return {"error": "file 只能是文件名，不能包含路径"}
    base = os.path.basename(trimmed)
    root = LOGS_DIR.resolve()
    full = (root / base).resolve()
    try:
        full.relative_to(root)
    except ValueError:
        return {"error": "非法文件路径"}
    return {"path": str(full), "name": base}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args) -> None:
        sys.stderr.write("%s - - [%s] %s\n" % (self.address_string(), self.log_date_time_string(), format % args))

    def _send_json(self, status: int, body: object) -> None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_text(self, status: int, text: str) -> None:
        data = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_bytes(self, status: int, data: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path or "/"
        qs = parse_qs(parsed.query, keep_blank_values=True)

        def first(name: str) -> str | None:
            vals = qs.get(name)
            if not vals:
                return None
            return vals[0]

        if path == "/api/logs/files":
            self._handle_api_log_files()
            return
        if path == "/api/logs":
            self._handle_api_logs(first("file"), first("lines"), first("q") or "")
            return
        self._serve_static(path)

    def _handle_api_log_files(self) -> None:
        if not LOGS_DIR.is_dir():
            self._send_json(
                503,
                {"error": "日志目录不存在", "path": str(LOGS_DIR.resolve())},
            )
            return
        try:
            names = list_log_file_names()
            self._send_json(
                200,
                {"dir": str(LOGS_DIR.resolve()), "files": [{"name": n} for n in names]},
            )
        except OSError as e:
            self._send_json(500, {"error": "列出日志文件失败", "detail": str(e)})

    def _handle_api_logs(self, file_param: str | None, lines_s: str | None, q: str) -> None:
        resolved: str | None = None
        source_label: str | None = None

        if file_param is not None and file_param != "":
            hit = resolve_logs_dir_file(file_param)
            if hit and "error" in hit:
                self._send_json(400, {"error": hit["error"]})
                return
            if hit and "path" in hit:
                resolved = hit["path"]
                source_label = f"{LOGS_DIR.name}/{hit['name']}"

        if not resolved and LOG_FILE_PATH:
            fp = Path(LOG_FILE_PATH).expanduser()
            if fp.is_absolute():
                resolved = str(fp.resolve())
            else:
                resolved = str((Path.cwd() / fp).resolve())
            source_label = LOG_FILE_PATH

        if not resolved:
            self._send_json(
                400,
                {
                    "error": "请指定查询参数 file（日志目录下的文件名），或设置环境变量 LOG_FILE_PATH",
                },
            )
            return

        try:
            lines_param = int(lines_s) if lines_s else 200
        except ValueError:
            lines_param = 200
        if lines_param < 1:
            lines_param = 200
        lines_param = min(lines_param, MAX_LINES_CAP)

        p = Path(resolved)
        try:
            if not p.exists():
                self._send_json(404, {"error": "日志文件不存在", "path": resolved})
                return
            if not p.is_file():
                self._send_json(400, {"error": "LOG_FILE_PATH 不是文件"})
                return
        except OSError as e:
            self._send_json(500, {"error": "读取日志失败", "detail": str(e)})
            return

        try:
            result = read_log_tail(resolved, lines_param, q)
            self._send_json(
                200,
                {
                    "path": resolved,
                    "source": source_label or resolved,
                    "totalLines": result["totalLines"],
                    "returned": result["returned"],
                    "lines": result["lines"],
                },
            )
        except OSError as e:
            self._send_json(500, {"error": "读取日志失败", "detail": str(e)})

    def _serve_static(self, pathname: str) -> None:
        if pathname == "/":
            pathname = "/index.html"
        rel = pathname.lstrip("/")
        if not rel or ".." in rel:
            self._send_text(400, "Bad path")
            return
        root = FRONTEND_DIR.resolve()
        file_path = (root / rel).resolve()
        try:
            file_path.relative_to(root)
        except ValueError:
            self._send_text(403, "Forbidden")
            return
        if not file_path.is_file():
            self._send_text(404, "Not found")
            return
        try:
            data = file_path.read_bytes()
        except OSError:
            self._send_text(500, "Server error")
            return
        ext = file_path.suffix.lower()
        ctype = MIME.get(ext, "application/octet-stream")
        self._send_bytes(200, data, ctype)


class _ThreadingHTTPServerV6(ThreadingHTTPServer):
    address_family = socket.AF_INET6

    def server_bind(self) -> None:
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        except OSError:
            pass
        super().server_bind()


def _make_server() -> ThreadingHTTPServer:
    """Prefer dual-stack :: so both localhost (IPv6) and 127.0.0.1 work on Windows."""
    try:
        return _ThreadingHTTPServerV6(("::", PORT), Handler)
    except OSError:
        return ThreadingHTTPServer(("0.0.0.0", PORT), Handler)


def main() -> None:
    server = _make_server()
    if LOG_FILE_PATH:
        _fp = Path(LOG_FILE_PATH).expanduser()
        _shown = str(_fp.resolve()) if _fp.is_absolute() else str((Path.cwd() / _fp).resolve())
    else:
        _shown = "(未设置，请在前端选择日志目录下文件)"
    print(
        f"日志查看器: http://127.0.0.1:{PORT}/  （若失败请用此地址，勿用 file:// 打开 HTML）\n"
        f"日志目录 LOGS_DIR: {LOGS_DIR.resolve()}\n"
        f"LOG_FILE_PATH: {_shown}",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止", flush=True)
        server.shutdown()


if __name__ == "__main__":
    main()
