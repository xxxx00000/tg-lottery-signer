import json
from click.testing import CliRunner
import pytest

from tg_signer.cli import tg_signer as cli_app
from tg_signer.core import get_proxy
from tg_signer.proxy_import import (
    clear_proxy_config,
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
    assert format_proxy_url(p1, mask_password=True) == "socks5://alice:***@127.0.0.1:7890"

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
