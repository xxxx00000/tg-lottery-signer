import json
import logging
import mimetypes
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, unquote, urlparse

from .service import GuiService, get_task_templates, resolve_static_dir

logger = logging.getLogger("tg-signer")

_ALLOWED_ORIGINS = ("http://127.0.0.1", "http://localhost")
_ALLOWED_HOSTS = ("127.0.0.1", "localhost", "[::1]")


_EXPLICIT_MIME_TYPES = {
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
}


class _GuiHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, SO_REUSEADDR permits two live listeners on the same port.
    allow_reuse_address = sys.platform != "win32"

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_cls: type[BaseHTTPRequestHandler],
        *,
        service: GuiService,
        static_dir: Path,
    ) -> None:
        self.service = service
        self.static_dir = static_dir
        super().__init__(server_address, handler_cls)


class _GuiRequestHandler(BaseHTTPRequestHandler):
    server: _GuiHTTPServer

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        logger.debug("GUI HTTP: " + format, *args)

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_bytes(self, status: int, content_type: str, data: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _check_host(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        if not host:
            return True
        return any(
            host == base or host.startswith(base + ":") for base in _ALLOWED_HOSTS
        )

    def _check_origin(self) -> bool:
        origin = (self.headers.get("Origin") or "").strip().lower()
        if not origin:
            return True
        return any(
            origin == base or origin.startswith(base + ":") for base in _ALLOWED_ORIGINS
        )

    def _read_json_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        if length > 2 * 1024 * 1024:
            raise ValueError("请求体超过 2 MB 限制")
        body = self.rfile.read(length)
        if not body:
            return {}
        parsed = json.loads(body.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("请求体必须是 JSON 对象")
        return parsed

    def _serve_static(self, rel_path: str) -> None:
        clean = rel_path.lstrip("/") or "index.html"
        static_root = self.server.static_dir.resolve()
        candidate = (static_root / clean).resolve()
        if static_root not in candidate.parents and candidate != static_root:
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "禁止访问"})
            return
        if not candidate.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "文件不存在"})
            return
        suffix = candidate.suffix.lower()
        if suffix in _EXPLICIT_MIME_TYPES:
            content_type = _EXPLICIT_MIME_TYPES[suffix]
        else:
            mime, _ = mimetypes.guess_type(str(candidate))
            content_type = mime or "application/octet-stream"
            if (
                content_type.startswith("text/")
                or content_type == "application/javascript"
            ):
                content_type += "; charset=utf-8"
        self._send_bytes(HTTPStatus.OK, content_type, candidate.read_bytes())

    def do_GET(self) -> None:  # noqa: N802
        if not self._check_host():
            self._send_json(
                HTTPStatus.FORBIDDEN, {"ok": False, "error": "拒绝非法 Host 头"}
            )
            return
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        svc = self.server.service

        try:
            if path in {"/", "/index.html"}:
                self._serve_static("index.html")
                return
            if path.startswith("/static/"):
                self._serve_static(path[len("/static/") :])
                return
            if path == "/api/overview":
                task = (qs.get("task") or [None])[0]
                self._send_json(
                    HTTPStatus.OK, {"ok": True, "data": svc.get_overview(task)}
                )
                return
            if path == "/api/templates":
                self._send_json(
                    HTTPStatus.OK, {"ok": True, "data": get_task_templates()}
                )
                return
            if path == "/api/tasks":
                kind = (qs.get("kind") or [None])[0]
                self._send_json(
                    HTTPStatus.OK, {"ok": True, "data": svc.list_tasks(kind)}
                )
                return
            if path.startswith("/api/tasks/"):
                parts = [unquote(p) for p in path[len("/api/tasks/") :].split("/") if p]
                if len(parts) == 2:
                    data = svc.get_task(parts[0], parts[1])
                    self._send_json(HTTPStatus.OK, {"ok": True, "data": data})
                    return
            if path == "/api/proxy":
                run_test = (qs.get("test") or ["0"])[0] in {"1", "true", "yes"}
                self._send_json(
                    HTTPStatus.OK,
                    {"ok": True, "data": svc.get_proxy_status(run_test=run_test)},
                )
                return
            if path == "/api/autostart":
                task = (qs.get("task") or [None])[0]
                self._send_json(
                    HTTPStatus.OK,
                    {"ok": True, "data": svc.get_autostart_status(task)},
                )
                return
            if path == "/api/logs":
                fname = (qs.get("file") or ["autostart.log"])[0]
                lines = int((qs.get("lines") or ["120"])[0])
                self._send_json(
                    HTTPStatus.OK,
                    {"ok": True, "data": svc.read_logs(fname, lines=lines)},
                )
                return
            if path == "/api/dialogs":
                limit = int((qs.get("limit") or ["40"])[0])
                self._send_json(
                    HTTPStatus.OK,
                    {"ok": True, "data": svc.fetch_dialogs(limit=limit)},
                )
                return
            self._send_json(
                HTTPStatus.NOT_FOUND, {"ok": False, "error": f"未知路径: {path}"}
            )
        except FileNotFoundError as exc:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": str(exc)})
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:  # noqa: BLE001
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)}
            )

    def do_POST(self) -> None:  # noqa: N802
        if not self._check_host() or not self._check_origin():
            self._send_json(
                HTTPStatus.FORBIDDEN, {"ok": False, "error": "拒绝非本机来源请求"}
            )
            return
        parsed = urlparse(self.path)
        path = parsed.path
        svc = self.server.service

        try:
            body = self._read_json_body()
            if path.startswith("/api/tasks/"):
                parts = [unquote(p) for p in path[len("/api/tasks/") :].split("/") if p]
                if len(parts) == 2:
                    kind, name = parts
                    config = body.get("config", body)
                    saved = svc.save_task(kind, name, config)
                    self._send_json(HTTPStatus.OK, {"ok": True, "data": saved})
                    return
                if len(parts) == 3 and parts[2] == "validate":
                    kind = parts[0]
                    config = body.get("config", body)
                    normalized = svc.validate_task_payload(kind, config)
                    self._send_json(
                        HTTPStatus.OK,
                        {"ok": True, "data": {"valid": True, "config": normalized}},
                    )
                    return
                if len(parts) == 3 and parts[2] == "rename":
                    kind, old_name, _ = parts
                    new_name = body.get("new_name") or ""
                    renamed = svc.rename_task(kind, old_name, new_name)
                    self._send_json(HTTPStatus.OK, {"ok": True, "data": renamed})
                    return
            if path == "/api/proxy":
                data = svc.save_proxy(
                    source=body.get("source"),
                    from_system=bool(body.get("from_system", False)),
                    run_test=bool(body.get("test", True)),
                )
                self._send_json(HTTPStatus.OK, {"ok": True, "data": data})
                return
            if path.startswith("/api/autostart/"):
                action = path[len("/api/autostart/") :].strip("/")
                raw_pw = body.get("proxy_wait")
                proxy_wait = 180 if raw_pw is None else max(0, int(raw_pw))
                data = svc.autostart_action(
                    action,
                    task_name=body.get("task"),
                    proxy_wait=proxy_wait,
                )
                self._send_json(HTTPStatus.OK, {"ok": True, "data": data})
                return
            self._send_json(
                HTTPStatus.NOT_FOUND, {"ok": False, "error": f"未知路径: {path}"}
            )
        except FileNotFoundError as exc:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": str(exc)})
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:  # noqa: BLE001
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)}
            )

    def do_DELETE(self) -> None:  # noqa: N802
        if not self._check_host() or not self._check_origin():
            self._send_json(
                HTTPStatus.FORBIDDEN, {"ok": False, "error": "拒绝非本机来源请求"}
            )
            return
        parsed = urlparse(self.path)
        path = parsed.path
        svc = self.server.service

        try:
            if path.startswith("/api/tasks/"):
                parts = [unquote(p) for p in path[len("/api/tasks/") :].split("/") if p]
                if len(parts) == 2:
                    data = svc.delete_task(parts[0], parts[1])
                    self._send_json(HTTPStatus.OK, {"ok": True, "data": data})
                    return
            if path == "/api/proxy":
                self._send_json(HTTPStatus.OK, {"ok": True, "data": svc.clear_proxy()})
                return
            self._send_json(
                HTTPStatus.NOT_FOUND, {"ok": False, "error": f"未知路径: {path}"}
            )
        except FileNotFoundError as exc:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": str(exc)})
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:  # noqa: BLE001
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)}
            )


class LocalGuiServer:
    """可嵌入托盘进程或独立运行的本地 Web GUI 服务器。"""

    def __init__(
        self,
        service: GuiService,
        *,
        host: str = "127.0.0.1",
        port: int = 18765,
        static_dir: Optional[Path] = None,
        allow_port_fallback: bool = True,
    ) -> None:
        self.service = service
        self.host = host
        self.requested_port = port
        self.static_dir = static_dir or resolve_static_dir()
        self.allow_port_fallback = allow_port_fallback
        self._httpd: Optional[_GuiHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    @property
    def port(self) -> int:
        if self._httpd is None:
            return self.requested_port
        return int(self._httpd.server_address[1])

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"

    @property
    def is_running(self) -> bool:
        return (
            self._httpd is not None
            and self._thread is not None
            and self._thread.is_alive()
        )

    def start(self) -> str:
        with self._lock:
            if self.is_running:
                return self.url
            try:
                httpd = _GuiHTTPServer(
                    (self.host, self.requested_port),
                    _GuiRequestHandler,
                    service=self.service,
                    static_dir=self.static_dir,
                )
            except OSError:
                if not self.allow_port_fallback:
                    raise
                httpd = _GuiHTTPServer(
                    (self.host, 0),
                    _GuiRequestHandler,
                    service=self.service,
                    static_dir=self.static_dir,
                )
            self._httpd = httpd
            thread = threading.Thread(
                target=httpd.serve_forever,
                name="tg-lottery-gui-http",
                daemon=True,
            )
            self._thread = thread
            thread.start()
            return self.url

    def open_browser(self) -> str:
        url = self.start()
        webbrowser.open(url)
        return url

    def stop(self) -> None:
        with self._lock:
            httpd = self._httpd
            thread = self._thread
            self._httpd = None
            self._thread = None
        if httpd is not None:
            try:
                httpd.shutdown()
                httpd.server_close()
            except Exception:  # noqa: BLE001
                pass
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)


def run_gui_server(
    *,
    project_dir: Path | str = ".",
    workdir: Path | str = ".signer",
    session_dir: Path | str = ".",
    account: str = "my_account",
    default_task: str = "lottery",
    host: str = "127.0.0.1",
    port: int = 18765,
    open_browser: bool = True,
) -> int:
    service = GuiService(
        project_dir=project_dir,
        workdir=workdir,
        session_dir=session_dir,
        account=account,
        default_task=default_task,
    )
    server = LocalGuiServer(service, host=host, port=port)
    url = server.start()
    print("============================================")
    print("  TG Lottery Signer 可视化管理界面已启动")
    print(f"  访问地址: {url}")
    print(f"  工作目录: {service.workdir}")
    print("  按 Ctrl+C 停止管理界面服务")
    print("============================================")
    if open_browser:
        webbrowser.open(url)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        print("\n正在关闭管理界面服务...")
    finally:
        server.stop()
    return 0
