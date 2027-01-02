import json
import os
import re
import socket
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union
from urllib import parse

_ALLOWED_SCHEMES = {"socks5", "socks4", "http"}
_DEFAULT_PORTS = {"socks4": 1080, "socks5": 1080, "http": 8080}
_LOCAL_BIND_HOSTS = {"", "0.0.0.0", "::", "*", "[::]"}
_COMMON_LOCAL_PROXY_PORTS = (7897, 7890, 10808, 10809, 2080, 7891, 1080)


def normalize_proxy_dict(raw: Dict[str, Any]) -> Dict[str, Any]:
    scheme = str(raw.get("scheme") or "").strip().lower()
    if scheme == "socks5h":
        scheme = "socks5"
    elif scheme == "https":
        scheme = "http"
    if scheme not in _ALLOWED_SCHEMES:
        raise ValueError(f"不支持的代理协议: {scheme!r}，仅支持 socks5、socks4、http")

    hostname = str(raw.get("hostname") or raw.get("host") or "").strip()
    if hostname in _LOCAL_BIND_HOSTS:
        hostname = "127.0.0.1"
    if not hostname:
        raise ValueError("代理配置缺少主机地址 (hostname)")

    raw_port = raw.get("port")
    if raw_port is None or str(raw_port).strip() == "":
        port = _DEFAULT_PORTS[scheme]
    else:
        try:
            port = int(raw_port)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"代理端口无效: {raw_port!r}") from exc
    if not (1 <= port <= 65535):
        raise ValueError(f"代理端口超出范围 (1-65535): {port}")

    username = raw.get("username")
    password = raw.get("password")
    username = str(username) if username not in (None, "") else None
    password = str(password) if password not in (None, "") else None

    return {
        "scheme": scheme,
        "hostname": hostname,
        "port": port,
        "username": username,
        "password": password,
    }


def format_proxy_url(proxy: Dict[str, Any], mask_password: bool = False) -> str:
    norm = normalize_proxy_dict(proxy)
    auth = ""
    if norm["username"]:
        user = parse.quote(norm["username"], safe="")
        if norm["password"]:
            pwd = "***" if mask_password else parse.quote(norm["password"], safe="")
            auth = f"{user}:{pwd}@"
        else:
            auth = f"{user}@"
    return f"{norm['scheme']}://{auth}{norm['hostname']}:{norm['port']}"


def parse_proxy_url(url: str) -> Dict[str, Any]:
    text = url.strip()
    if not text:
        raise ValueError("代理地址不能为空")

    lower = text.lower()
    if lower.startswith(("tg://proxy", "https://t.me/proxy", "http://t.me/proxy")):
        raise ValueError(
            "检测到 Telegram MTProto 代理链接 (tg://proxy)，Kurigram 仅支持 SOCKS5/HTTP 代理，"
            "请改用本地代理软件的 SOCKS5/HTTP 端口或 Clash/v2rayN 配置文件。"
        )

    if lower.startswith(("tg://socks", "https://t.me/socks", "http://t.me/socks")):
        parsed = parse.urlparse(text)
        qs = parse.parse_qs(parsed.query)
        server = (qs.get("server") or [""])[0].strip()
        port = (qs.get("port") or [""])[0].strip()
        user = (qs.get("user") or [None])[0]
        pwd = (qs.get("pass") or [None])[0]
        if not server or not port:
            raise ValueError(f"tg://socks 链接缺少 server 或 port 参数: {text}")
        return normalize_proxy_dict(
            {
                "scheme": "socks5",
                "hostname": server,
                "port": port,
                "username": user,
                "password": pwd,
            }
        )

    if "://" not in text:
        # 支持 "127.0.0.1:7890" 或 "socks=127.0.0.1:10808"
        if text.startswith("socks="):
            text = "socks5://" + text[len("socks=") :]
        elif text.startswith("http="):
            text = "http://" + text[len("http=") :]
        elif text.startswith("https="):
            text = "http://" + text[len("https=") :]
        elif re.match(r"^[^/\s:]+:\d{1,5}$", text):
            text = "http://" + text
        else:
            raise ValueError(f"无法识别的代理地址格式: {url}")

    parsed = parse.urlparse(text)
    if not parsed.hostname:
        raise ValueError(f"无法解析代理主机地址: {url}")
    if (
        parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or (parsed.scheme.lower() == "https" and parsed.port is None)
    ):
        raise ValueError(
            "这看起来是网页或机场订阅链接，不能直接作为代理地址。\n"
            "请先在本地代理客户端（Clash/v2rayN）中导入该订阅，然后填入本地代理端口（如 socks5://127.0.0.1:7890 或 127.0.0.1:7890）；\n"
            "如果代理软件已开启 TUN 全局模式无需代理端口，请输入 clear 清除已保存的代理即可直连。"
        )
    return normalize_proxy_dict(
        {
            "scheme": parsed.scheme,
            "hostname": parsed.hostname,
            "port": parsed.port,
            "username": parse.unquote(parsed.username) if parsed.username else None,
            "password": parse.unquote(parsed.password) if parsed.password else None,
        }
    )


def _extract_clash_auth(data: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    auth = data.get("authentication")
    if isinstance(auth, list) and auth:
        first = str(auth[0])
        if ":" in first:
            user, pwd = first.split(":", 1)
            return user or None, pwd or None
    return None, None


def parse_clash_yaml(text: str) -> Dict[str, Any]:
    try:
        import yaml  # type: ignore
    except ModuleNotFoundError as exc:
        raise ValueError("解析 Clash YAML 需要 pyyaml，请先安装 pyyaml") from exc

    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ValueError("Clash 配置文件格式无效，根节点应为字典")

    bind_host = str(data.get("bind-address") or "127.0.0.1").strip()
    if bind_host in _LOCAL_BIND_HOSTS:
        bind_host = "127.0.0.1"
    username, password = _extract_clash_auth(data)

    for key, scheme in (
        ("mixed-port", "socks5"),
        ("socks-port", "socks5"),
        ("port", "http"),
    ):
        port_val = data.get(key)
        if port_val:
            return normalize_proxy_dict(
                {
                    "scheme": scheme,
                    "hostname": bind_host,
                    "port": port_val,
                    "username": username,
                    "password": password,
                }
            )

    raise ValueError(
        "Clash 配置中未找到 mixed-port、socks-port 或 port，无法提取本地代理端口"
    )


def parse_proxy_json(text: str) -> Dict[str, Any]:
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("JSON 代理配置格式无效，根节点应为对象")

    # 1. tg-signer proxy.json 格式
    if "scheme" in data and ("hostname" in data or "host" in data) and "port" in data:
        return normalize_proxy_dict(data)

    # 2. v2rayN guiNConfig.json 格式 (inbound: [{localPort, protocol}])
    inbound = data.get("inbound")
    if isinstance(inbound, list):
        candidates = []
        for item in inbound:
            if not isinstance(item, dict):
                continue
            proto = str(item.get("protocol") or "").lower()
            port = item.get("localPort") or item.get("port")
            if proto in {"socks", "socks5"} and port:
                candidates.append((0, "socks5", "127.0.0.1", port))
            elif proto == "http" and port:
                candidates.append((1, "http", "127.0.0.1", port))
        if candidates:
            candidates.sort(key=lambda x: x[0])
            _, scheme, host, port = candidates[0]
            return normalize_proxy_dict(
                {"scheme": scheme, "hostname": host, "port": port}
            )

    # 3. Sing-box / Xray / V2Ray config.json 格式 (inbounds: [...])
    inbounds = data.get("inbounds")
    if isinstance(inbounds, list):
        candidates = []
        for item in inbounds:
            if not isinstance(item, dict):
                continue
            kind = str(item.get("type") or item.get("protocol") or "").lower()
            port = item.get("listen_port") or item.get("port")
            host = str(item.get("listen") or "127.0.0.1").strip()
            if not port:
                continue
            if kind in {"mixed", "socks", "socks5"}:
                priority = 0 if kind == "mixed" else 1
                candidates.append((priority, "socks5", host, port))
            elif kind == "http":
                candidates.append((2, "http", host, port))
        if candidates:
            candidates.sort(key=lambda x: x[0])
            _, scheme, host, port = candidates[0]
            return normalize_proxy_dict(
                {"scheme": scheme, "hostname": host, "port": port}
            )

    raise ValueError(
        "无法从 JSON 文件识别代理入站配置 (支持 proxy.json / v2rayN / Sing-box / Xray)"
    )


def parse_env_or_text(text: str) -> Dict[str, Any]:
    env_map: Dict[str, str] = {}
    standalone: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line and not line.lower().startswith(
            ("tg://", "http://", "https://")
        ):
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if val:
                env_map[key.upper()] = val
        else:
            standalone.append(line)

    for key in ("TG_PROXY", "ALL_PROXY", "HTTPS_PROXY", "HTTP_PROXY"):
        if key in env_map:
            return parse_proxy_url(env_map[key])

    for item in standalone:
        try:
            return parse_proxy_url(item)
        except ValueError:
            continue

    raise ValueError("未能从文本或 .env 文件中解析出有效代理地址")


def parse_proxy_source(source: Union[str, Path]) -> Dict[str, Any]:
    if isinstance(source, Path):
        path = source.expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"代理配置文件不存在: {path}")
        return _parse_proxy_file(path)

    text = str(source).strip()
    if not text:
        raise ValueError("代理来源不能为空")

    lower = text.lower()
    if "://" in text or lower.startswith(("tg://", "socks=", "http=", "https=")):
        return parse_proxy_url(text)

    candidate_path = Path(text).expanduser()
    if candidate_path.is_file():
        return _parse_proxy_file(candidate_path)

    # 检查是否像 host:port
    if re.match(r"^[^/\s:]+:\d{1,5}$", text):
        return parse_proxy_url(text)

    raise ValueError(f"既不是有效的代理 URL，也不是存在的文件路径: {source}")


def _parse_proxy_file(path: Path) -> Dict[str, Any]:
    content = path.read_text(encoding="utf-8-sig")
    suffix = path.suffix.lower()
    if suffix in {".yaml", ".yml"}:
        return parse_clash_yaml(content)
    if suffix == ".json":
        return parse_proxy_json(content)
    return parse_env_or_text(content)


def _parse_windows_proxy_server(proxy_server: str) -> Optional[Dict[str, Any]]:
    raw = proxy_server.strip()
    if not raw:
        return None
    if "=" in raw:
        mapping: Dict[str, str] = {}
        for part in raw.split(";"):
            if "=" in part:
                k, v = part.split("=", 1)
                mapping[k.strip().lower()] = v.strip()
        for key, scheme in (("socks", "socks5"), ("https", "http"), ("http", "http")):
            if key in mapping and mapping[key]:
                return parse_proxy_url(f"{scheme}://{mapping[key]}")
        return None
    return parse_proxy_url(raw)


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            break
        buf.extend(chunk)
    return bytes(buf)


def _probe_socks5_handshake(
    sock: socket.socket,
    username: Optional[str] = None,
    password: Optional[str] = None,
) -> Tuple[bool, Optional[str]]:
    if username:
        greeting = b"\x05\x02\x00\x02"
    else:
        greeting = b"\x05\x01\x00"
    sock.sendall(greeting)
    resp = _recv_exact(sock, 2)
    if len(resp) < 2 or resp[0] != 0x05:
        return (
            False,
            "目标端口未响应有效的 SOCKS5 协议握手（可能是 HTTP 代理或非代理端口）",
        )

    method = resp[1]
    if method == 0x00:
        return True, None
    if method == 0x02:
        if not username:
            return False, "SOCKS5 代理需要用户名和密码认证"
        u_bytes = username.encode("utf-8")
        p_bytes = (password or "").encode("utf-8")
        if len(u_bytes) > 255 or len(p_bytes) > 255:
            return False, "SOCKS5 代理用户名或密码长度超出协议限制"
        sock.sendall(
            b"\x01" + bytes([len(u_bytes)]) + u_bytes + bytes([len(p_bytes)]) + p_bytes
        )
        auth_resp = _recv_exact(sock, 2)
        if len(auth_resp) == 2 and auth_resp[1] == 0x00:
            return True, None
        return False, "SOCKS5 代理用户名或密码认证失败"
    if method == 0xFF:
        return False, "SOCKS5 代理拒绝了认证方式（可能需要用户名/密码）"
    return False, f"SOCKS5 代理返回不支持的认证方式: {method}"


def _probe_local_proxy_candidate(
    hostname: str,
    port: int,
    *,
    fallback_scheme: Optional[str] = "http",
    username: Optional[str] = None,
    password: Optional[str] = None,
    timeout: float = 0.4,
) -> Optional[Dict[str, Any]]:
    try:
        with socket.create_connection((hostname, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            try:
                ok_socks5, _ = _probe_socks5_handshake(
                    sock, username=username, password=password
                )
            except OSError:
                ok_socks5 = False
            if ok_socks5:
                return normalize_proxy_dict(
                    {
                        "scheme": "socks5",
                        "hostname": hostname,
                        "port": port,
                        "username": username,
                        "password": password,
                    }
                )
            if fallback_scheme:
                return normalize_proxy_dict(
                    {
                        "scheme": fallback_scheme,
                        "hostname": hostname,
                        "port": port,
                        "username": username,
                        "password": password,
                    }
                )
    except OSError:
        return None
    return None


def _detect_windows_registry_proxy() -> Tuple[bool, Optional[Dict[str, Any]]]:
    import winreg

    reg_path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path) as key:
            try:
                enabled_raw, _ = winreg.QueryValueEx(key, "ProxyEnable")
                enabled = int(enabled_raw) == 1
            except (OSError, ValueError, TypeError):
                enabled = False
            try:
                server, _ = winreg.QueryValueEx(key, "ProxyServer")
            except OSError:
                server = ""
            parsed = _parse_windows_proxy_server(str(server)) if server else None
            return enabled, parsed
    except OSError:
        return False, None


def detect_system_proxy() -> Optional[Dict[str, Any]]:
    for env_key in (
        "TG_PROXY",
        "ALL_PROXY",
        "all_proxy",
        "HTTPS_PROXY",
        "https_proxy",
        "HTTP_PROXY",
        "http_proxy",
    ):
        val = os.environ.get(env_key, "").strip()
        if val:
            try:
                return parse_proxy_url(val)
            except ValueError:
                pass

    if sys.platform == "win32":
        enabled, reg_proxy = _detect_windows_registry_proxy()
        if enabled and reg_proxy:
            return reg_proxy
        if reg_proxy:
            probed = _probe_local_proxy_candidate(
                reg_proxy["hostname"],
                reg_proxy["port"],
                fallback_scheme=reg_proxy["scheme"],
                username=reg_proxy.get("username"),
                password=reg_proxy.get("password"),
                timeout=0.4,
            )
            if probed:
                return probed
        for port in _COMMON_LOCAL_PROXY_PORTS:
            probed = _probe_local_proxy_candidate(
                "127.0.0.1",
                port,
                fallback_scheme=None,
                timeout=0.25,
            )
            if probed:
                return probed

    return None


def proxy_config_path(workdir: Union[str, Path]) -> Path:
    return Path(workdir) / "proxy.json"


def save_proxy_config(
    workdir: Union[str, Path],
    proxy: Dict[str, Any],
    env_file: Optional[Union[str, Path]] = None,
) -> Path:
    norm = normalize_proxy_dict(proxy)
    path = proxy_config_path(workdir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fp:
        json.dump(norm, fp, ensure_ascii=False, indent=2)

    if env_file is not None:
        env_path = Path(env_file)
        env_line = f"TG_PROXY={format_proxy_url(norm)}"
        if env_path.is_file():
            lines = env_path.read_text(encoding="utf-8").splitlines()
            replaced = False
            new_lines = []
            for line in lines:
                if line.strip().startswith("TG_PROXY="):
                    new_lines.append(env_line)
                    replaced = True
                else:
                    new_lines.append(line)
            if not replaced:
                new_lines.append(env_line)
            env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        else:
            env_path.write_text(env_line + "\n", encoding="utf-8")

    return path


def load_proxy_config(workdir: Union[str, Path]) -> Optional[Dict[str, Any]]:
    path = proxy_config_path(workdir)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return normalize_proxy_dict(data)
    except (OSError, json.JSONDecodeError, ValueError):
        return None
    return None


def clear_proxy_config(workdir: Union[str, Path]) -> bool:
    path = proxy_config_path(workdir)
    if path.is_file():
        path.unlink()
        return True
    return False


def test_proxy_connection(
    proxy: Dict[str, Any], timeout: float = 3.0
) -> Tuple[bool, float, Optional[str]]:
    norm = normalize_proxy_dict(proxy)
    start = time.perf_counter()
    try:
        with socket.create_connection(
            (norm["hostname"], norm["port"]), timeout=timeout
        ) as sock:
            if norm["scheme"] == "socks5":
                remaining = max(0.5, timeout - (time.perf_counter() - start))
                sock.settimeout(remaining)
                ok_socks5, err = _probe_socks5_handshake(
                    sock,
                    username=norm.get("username"),
                    password=norm.get("password"),
                )
                latency_ms = (time.perf_counter() - start) * 1000.0
                if not ok_socks5:
                    return False, latency_ms, err
                return True, latency_ms, None
            latency_ms = (time.perf_counter() - start) * 1000.0
            return True, latency_ms, None
    except OSError as exc:
        latency_ms = (time.perf_counter() - start) * 1000.0
        return False, latency_ms, str(exc)
