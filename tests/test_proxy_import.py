import json
import socket
import threading

import pytest
from click.testing import CliRunner

import tg_signer.proxy_import as proxy_import
from tg_signer.cli import tg_signer as cli_app
from tg_signer.core import get_proxy
from tg_signer.proxy_import import (
    clear_proxy_config,
    detect_system_proxy,
    format_proxy_url,
    load_proxy_config,
    parse_clash_yaml,
    parse_env_or_text,
    parse_proxy_json,
    parse_proxy_source,
    parse_proxy_url,
    save_proxy_config,
)


def test_parse_proxy_urls_and_tg_links():
    p1 = parse_proxy_url("socks5h://alice:s%40cret@127.0.0.1:7890")
    assert p1 == {
        "scheme": "socks5",
        "hostname": "127.0.0.1",
        "port": 7890,
        "username": "alice",
        "password": "s@cret",
    }
    assert (
        format_proxy_url(p1, mask_password=True) == "socks5://alice:***@127.0.0.1:7890"
    )

    p2 = parse_proxy_url("tg://socks?server=10.0.0.2&port=1080&user=u1&pass=p1")
    assert p2 == {
        "scheme": "socks5",
        "hostname": "10.0.0.2",
        "port": 1080,
        "username": "u1",
        "password": "p1",
    }

    p3 = parse_proxy_url("https://t.me/socks?server=127.0.0.1&port=10808")
    assert p3["scheme"] == "socks5"
    assert p3["port"] == 10808

    with pytest.raises(ValueError, match="MTProto"):
        parse_proxy_url("tg://proxy?server=1.2.3.4&port=443&secret=dd00")

    with pytest.raises(ValueError, match="订阅"):
        parse_proxy_url("https://sub.example.com/api/v1/client/subscribe?token=abc")
    with pytest.raises(ValueError, match="订阅"):
        parse_proxy_url("https://sub.example.com")


def test_parse_clash_yaml():
    yaml_text = """
bind-address: 0.0.0.0
mixed-port: 7890
socks-port: 7891
port: 7892
authentication:
  - "admin:pass123"
"""
    parsed = parse_clash_yaml(yaml_text)
    assert parsed == {
        "scheme": "socks5",
        "hostname": "127.0.0.1",
        "port": 7890,
        "username": "admin",
        "password": "pass123",
    }

    http_only = parse_clash_yaml("port: 8888\n")
    assert http_only == {
        "scheme": "http",
        "hostname": "127.0.0.1",
        "port": 8888,
        "username": None,
        "password": None,
    }


def test_parse_v2rayn_and_singbox_json():
    v2rayn = {
        "inbound": [
            {"localPort": 10809, "protocol": "http"},
            {"localPort": 10808, "protocol": "socks"},
        ]
    }
    assert parse_proxy_json(json.dumps(v2rayn))["port"] == 10808
    assert parse_proxy_json(json.dumps(v2rayn))["scheme"] == "socks5"

    singbox = {
        "inbounds": [
            {"type": "http", "listen": "127.0.0.1", "listen_port": 2081},
            {"type": "mixed", "listen": "::", "listen_port": 2080},
        ]
    }
    parsed_sb = parse_proxy_json(json.dumps(singbox))
    assert parsed_sb == {
        "scheme": "socks5",
        "hostname": "127.0.0.1",
        "port": 2080,
        "username": None,
        "password": None,
    }


def test_parse_env_and_file_roundtrip(tmp_path):
    env_text = """
# comment
ALL_PROXY=http://127.0.0.1:7890
TG_PROXY="socks5://127.0.0.1:7891"
"""
    assert parse_env_or_text(env_text)["port"] == 7891

    clash_file = tmp_path / "clash.yaml"
    clash_file.write_text("mixed-port: 7890\n", encoding="utf-8")
    parsed = parse_proxy_source(clash_file)

    env_file = tmp_path / ".env"
    saved_path = save_proxy_config(tmp_path, parsed, env_file=env_file)
    assert saved_path.is_file()
    assert "TG_PROXY=socks5://127.0.0.1:7890" in env_file.read_text(encoding="utf-8")

    loaded = load_proxy_config(tmp_path)
    assert loaded == parsed
    assert get_proxy(None, workdir=tmp_path) == parsed

    assert clear_proxy_config(tmp_path) is True
    assert load_proxy_config(tmp_path) is None


def test_cli_import_proxy_commands(tmp_path, monkeypatch):
    runner = CliRunner()
    workdir = tmp_path / "signer_wd"
    clash_file = tmp_path / "my_clash.yml"
    clash_file.write_text("socks-port: 10808\n", encoding="utf-8")

    res = runner.invoke(
        cli_app,
        ["-w", str(workdir), "import-proxy", str(clash_file)],
    )
    assert res.exit_code == 0, res.output
    assert "socks5://127.0.0.1:10808" in res.output

    res_show = runner.invoke(cli_app, ["-w", str(workdir), "import-proxy", "--show"])
    assert res_show.exit_code == 0, res_show.output
    assert "socks5://127.0.0.1:10808" in res_show.output

    res_clear = runner.invoke(cli_app, ["-w", str(workdir), "import-proxy", "--clear"])
    assert res_clear.exit_code == 0, res_clear.output
    assert load_proxy_config(workdir) is None

    monkeypatch.setattr(
        "tg_signer.cli.signer.detect_system_proxy",
        lambda: {
            "scheme": "http",
            "hostname": "127.0.0.1",
            "port": 7890,
            "username": None,
            "password": None,
        },
    )
    res_sys = runner.invoke(
        cli_app, ["-w", str(workdir), "import-proxy", "--from-system"]
    )
    assert res_sys.exit_code == 0, res_sys.output
    assert load_proxy_config(workdir)["port"] == 7890


def _start_mock_tcp_server(handler):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(5)
    port = srv.getsockname()[1]
    stop_flag = threading.Event()

    def serve():
        srv.settimeout(0.2)
        while not stop_flag.is_set():
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with conn:
                conn.settimeout(1.0)
                try:
                    handler(conn)
                except OSError:
                    pass

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    return srv, port, stop_flag, thread


def test_socks5_handshake_validation():
    # 1. Valid SOCKS5 no-auth
    def handle_ok(conn):
        data = conn.recv(16)
        if data.startswith(b"\x05"):
            conn.sendall(b"\x05\x00")

    srv, port, stop, t = _start_mock_tcp_server(handle_ok)
    try:
        ok, _, err = proxy_import.test_proxy_connection(
            {"scheme": "socks5", "hostname": "127.0.0.1", "port": port}, timeout=2.0
        )
        assert ok is True and err is None
    finally:
        stop.set()
        srv.close()
        t.join(timeout=2)

    # 2. SOCKS5 requiring username/password auth
    def handle_auth(conn):
        greeting = conn.recv(16)
        if b"\x02" not in greeting[2:]:
            conn.sendall(b"\x05\xff")
            return
        conn.sendall(b"\x05\x02")
        sub = conn.recv(64)
        if b"alice" in sub and b"secret" in sub:
            conn.sendall(b"\x01\x00")
        else:
            conn.sendall(b"\x01\x01")

    srv, port, stop, t = _start_mock_tcp_server(handle_auth)
    try:
        ok_no_auth, _, err_no_auth = proxy_import.test_proxy_connection(
            {"scheme": "socks5", "hostname": "127.0.0.1", "port": port}, timeout=2.0
        )
        assert ok_no_auth is False and err_no_auth

        ok_auth, _, err_auth = proxy_import.test_proxy_connection(
            {
                "scheme": "socks5",
                "hostname": "127.0.0.1",
                "port": port,
                "username": "alice",
                "password": "secret",
            },
            timeout=2.0,
        )
        assert ok_auth is True and err_auth is None
    finally:
        stop.set()
        srv.close()
        t.join(timeout=2)

    # 3. Non-SOCKS5 port returns protocol error
    def handle_http(conn):
        conn.recv(16)
        conn.sendall(b"HTTP/1.1 400 Bad Request\r\n\r\n")

    srv, port, stop, t = _start_mock_tcp_server(handle_http)
    try:
        ok_bad, _, err_bad = proxy_import.test_proxy_connection(
            {"scheme": "socks5", "hostname": "127.0.0.1", "port": port}, timeout=2.0
        )
        assert ok_bad is False
        assert "SOCKS5" in (err_bad or "")
    finally:
        stop.set()
        srv.close()
        t.join(timeout=2)


def test_detect_system_proxy_windows_disabled_fallback(monkeypatch):
    for key in (
        "TG_PROXY",
        "ALL_PROXY",
        "all_proxy",
        "HTTPS_PROXY",
        "https_proxy",
        "HTTP_PROXY",
        "http_proxy",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(proxy_import.sys, "platform", "win32")

    def handle_socks5(conn):
        data = conn.recv(16)
        if data.startswith(b"\x05"):
            conn.sendall(b"\x05\x00")

    srv, port, stop, t = _start_mock_tcp_server(handle_socks5)
    try:
        # Case A: ProxyEnable=0 but ProxyServer recorded and listening as mixed-port
        monkeypatch.setattr(
            proxy_import,
            "_detect_windows_registry_proxy",
            lambda: (
                False,
                {
                    "scheme": "http",
                    "hostname": "127.0.0.1",
                    "port": port,
                    "username": None,
                    "password": None,
                },
            ),
        )
        detected = detect_system_proxy()
        assert detected is not None
        assert detected["scheme"] == "socks5"
        assert detected["port"] == port

        # Case B: No registry entry, falls back to common local proxy port probe
        monkeypatch.setattr(
            proxy_import, "_detect_windows_registry_proxy", lambda: (False, None)
        )
        monkeypatch.setattr(proxy_import, "_COMMON_LOCAL_PROXY_PORTS", (port,))
        detected2 = detect_system_proxy()
        assert detected2 is not None
        assert detected2["scheme"] == "socks5"
        assert detected2["port"] == port
    finally:
        stop.set()
        srv.close()
        t.join(timeout=2)
