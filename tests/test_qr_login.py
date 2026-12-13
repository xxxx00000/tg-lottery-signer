from click.testing import CliRunner
import pytest

import tg_signer.cli.signer as signer_cli
from tg_signer.core import Client, get_api_config


def test_get_api_config_reads_dotenv_and_prefers_env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TG_API_ID", raising=False)
    monkeypatch.delenv("TG_API_HASH", raising=False)

    # 无 .env 时使用默认配置
    api_id, api_hash = get_api_config()
    assert api_id == 611335
    assert api_hash == "d524b414d21f4d37f08684c1df41ac9c"

    # 有 .env 时自动读取
    (tmp_path / ".env").write_text(
        '# comment\nTG_API_ID="1234567"\nTG_API_HASH=\'abcdef123456\'\n',
        encoding="utf-8",
    )
    assert get_api_config() == (1234567, "abcdef123456")

    # 显式环境变量优先于 .env
    monkeypatch.setenv("TG_API_ID", "999999")
    monkeypatch.setenv("TG_API_HASH", "env_hash")
    assert get_api_config() == (999999, "env_hash")


def test_cli_login_qr_option_forwarding(monkeypatch):
    calls = []

    class DummySigner:
        def app_run(self, coro):
            import asyncio

            asyncio.run(coro)

        async def login(self, num_of_dialogs, folder=None, **kwargs):
            calls.append(
                {
                    "num_of_dialogs": num_of_dialogs,
                    "folder": folder,
                    "kwargs": kwargs,
                }
            )

    monkeypatch.setattr(signer_cli, "get_signer", lambda *_a, **_k: DummySigner())
    runner = CliRunner()

    res_default = runner.invoke(signer_cli.tg_signer, ["login"])
    assert res_default.exit_code == 0, res_default.output
    assert calls[-1] == {"num_of_dialogs": 50, "folder": None, "kwargs": {}}

    res_qr = runner.invoke(signer_cli.tg_signer, ["login", "--qr", "-n", "30"])
    assert res_qr.exit_code == 0, res_qr.output
    assert calls[-1] == {
        "num_of_dialogs": 30,
        "folder": None,
        "kwargs": {"use_qr": True},
    }


@pytest.mark.asyncio
async def test_client_aenter_passes_use_qr_only_when_enabled(tmp_path, monkeypatch):
    start_calls = []
    client = Client("qr_test", api_id=1, api_hash="x", workdir=tmp_path, in_memory=True)

    async def fake_start(*args, **kwargs):
        start_calls.append((args, kwargs))
        return client

    async def fake_stop():
        return None

    monkeypatch.setattr(client, "start", fake_start)
    monkeypatch.setattr(client, "stop", fake_stop)

    async with client:
        pass
    assert start_calls[-1] == ((), {})

    client._use_qr = True
    async with client:
        pass
    assert start_calls[-1] == ((), {"use_qr": True})


def test_qrcode_and_pillow_generate_png(tmp_path):
    from qrcode import QRCode

    qr = QRCode(version=1, border=2)
    qr.add_data("tg://login?token=example123")
    img = qr.make_image(fill_color="black", back_color="white")
    out = tmp_path / "qr.png"
    img.save(out)
    assert out.is_file()
    assert out.stat().st_size > 100
