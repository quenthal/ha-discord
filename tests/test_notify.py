"""Focused regression tests with real nextcord and minimal HA interface doubles.

These tests do not start Home Assistant or connect to Discord.
"""

import asyncio
import builtins
import importlib.util
import sys
import threading
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock

import nextcord
import pytest


class HomeAssistantError(Exception):
    def __init__(self, *args, translation_key=None, **kwargs):
        super().__init__(*args)
        self.translation_key = translation_key


@pytest.fixture
def notify(monkeypatch):
    modules = {
        "homeassistant": {},
        "homeassistant.components": {},
        "homeassistant.components.notify": {
            "ATTR_DATA": "data", "ATTR_TARGET": "target",
            "BaseNotificationService": object,
            "NotifyEntity": object, "NotifyEntityDescription": dict,
        },
        "homeassistant.config_entries": {"ConfigSubentry": object},
        "homeassistant.const": {"CONF_API_TOKEN": "api_token", "CONF_URL": "url"},
        "homeassistant.core": {"HomeAssistant": object},
        "homeassistant.exceptions": {"HomeAssistantError": HomeAssistantError},
        "homeassistant.helpers": {},
        "homeassistant.helpers.aiohttp_client": {"async_get_clientsession": lambda _: None},
        "homeassistant.helpers.device_registry": {},
        "homeassistant.helpers.entity_platform": {"AddConfigEntryEntitiesCallback": object},
        "homeassistant.helpers.typing": {"ConfigType": dict, "DiscoveryInfoType": dict},
        # Package stub so notify.py's relative imports resolve without __init__.py.
        "discord_test": {"DiscordConfigEntry": object},
    }
    for name, attributes in modules.items():
        module = ModuleType(name)
        module.__dict__.update(attributes)
        monkeypatch.setitem(sys.modules, name, module)
    sys.modules["homeassistant.helpers"].device_registry = sys.modules[
        "homeassistant.helpers.device_registry"
    ]
    package = Path(__file__).parents[1] / "custom_components/discord"
    sys.modules["discord_test"].__path__ = [str(package)]
    for name in ("const", "notify"):
        spec = importlib.util.spec_from_file_location(
            f"discord_test.{name}", package / f"{name}.py"
        )
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, spec.name, module)
        spec.loader.exec_module(module)
    return module


@pytest.fixture
def setup(notify, monkeypatch):
    config = SimpleNamespace(is_allowed_path=lambda _: True)
    hass = SimpleNamespace(config=config, async_add_executor_job=asyncio.to_thread)
    service = notify.DiscordNotificationService(hass, "test-token")
    channel = SimpleNamespace(send=AsyncMock())
    bot = SimpleNamespace(
        login=AsyncMock(), close=AsyncMock(),
        fetch_channel=AsyncMock(return_value=channel),
        fetch_user=AsyncMock(return_value=channel),
    )
    monkeypatch.setattr(notify.nextcord, "Client", lambda: bot)
    return service, bot, channel


async def test_local_disk_io_stays_off_event_loop(setup, monkeypatch, tmp_path):
    service, bot, channel = setup
    path = tmp_path / "image.png"
    path.write_bytes(b"image contents")
    main_thread = threading.get_ident()
    real_open = builtins.open
    reads = []

    class CheckedFile:
        def __init__(self, file):
            self.file = file

        def __enter__(self):
            return self

        def read(self):
            assert threading.get_ident() != main_thread
            reads.append(True)
            return self.file.read()

        def __exit__(self, *_):
            assert threading.get_ident() != main_thread
            self.file.close()

    def checked_open(*args, **kwargs):
        assert threading.get_ident() != main_thread
        return CheckedFile(real_open(*args, **kwargs))

    monkeypatch.setattr(builtins, "open", checked_open)
    received = []

    async def send(message, *, files, embeds):
        received.append([(f.filename, f.fp.read()) for f in files])

    channel.send.side_effect = send
    await service.async_send_message("hello", target=[1, 2], data={"images": [str(path)]})
    assert received == [[("image.png", b"image contents")]] * 2
    assert reads == [True]
    bot.close.assert_awaited_once()


async def test_url_buffers_are_fresh_for_each_target(setup):
    service, _, channel = setup
    service.async_get_file_from_url = AsyncMock(return_value=bytearray(b"download"))
    received, attachments = [], []

    async def send(message, *, files, embeds):
        received.append(files[0].fp.read())
        attachments.append(files[0])
        files[0].close()

    channel.send.side_effect = send
    await service.async_send_message("hello", target=[1, 2], data={"urls": ["https://example.com/image.png"]})
    assert received == [b"download", b"download"]
    assert attachments[0] is not attachments[1]
    assert all(f.fp.closed for f in attachments)


@pytest.mark.parametrize("kind", ["disallowed", "missing", "unreadable"])
async def test_unusable_local_files_are_skipped(setup, monkeypatch, tmp_path, kind):
    service, _, channel = setup
    path = tmp_path / "image.png"
    if kind != "missing":
        path.write_bytes(b"image")
    if kind == "disallowed":
        service.hass.config.is_allowed_path = lambda _: False
    if kind == "unreadable":
        def denied(*args, **kwargs):
            raise PermissionError("test")
        monkeypatch.setattr(builtins, "open", denied)
    await service.async_send_message("hello", target=[1], data={"images": [str(path)]})
    assert channel.send.await_args.kwargs["files"] == []


async def test_send_failure_closes_buffers_and_client(setup, tmp_path):
    service, bot, channel = setup
    path = tmp_path / "image.png"
    path.write_bytes(b"image")
    attachments = []

    async def fail(message, *, files, embeds):
        attachments.extend(files)
        raise RuntimeError("send failed")

    channel.send.side_effect = fail
    with pytest.raises(RuntimeError, match="send failed"):
        await service.async_send_message("hello", target=[1], data={"images": [str(path)]})
    assert all(f.fp.closed for f in attachments)
    bot.close.assert_awaited_once()


async def test_login_failure_closes_client(setup):
    service, bot, _ = setup
    bot.login.side_effect = nextcord.LoginFailure("test")
    with pytest.raises(nextcord.LoginFailure):
        await service.async_send_message("hello", target=[1])
    bot.close.assert_awaited_once()


async def test_unknown_target_does_not_break_next_target(setup):
    service, bot, channel = setup
    missing = nextcord.NotFound(SimpleNamespace(status=404, reason="Not Found"), "missing")
    bot.fetch_channel.side_effect = [missing, channel]
    bot.fetch_user.side_effect = missing
    await service.async_send_message("hello", target=[1, 2])
    channel.send.assert_awaited_once()
    bot.close.assert_awaited_once()


async def test_empty_attachment_is_preserved(setup, tmp_path):
    service, _, channel = setup
    path = tmp_path / "empty.txt"
    path.write_bytes(b"")
    received = []

    async def send(message, *, files, embeds):
        received.append(files[0].fp.read())

    channel.send.side_effect = send
    await service.async_send_message("hello", target=[1], data={"images": [str(path)]})
    assert received == [b""]


async def test_discord_error_raises_and_closes_client(setup):
    service, bot, channel = setup
    channel.send.side_effect = nextcord.HTTPException(
        SimpleNamespace(status=500, reason="Server Error"), "failed"
    )
    with pytest.raises(HomeAssistantError) as error:
        await service.async_send_message("hello", target=[1])
    assert error.value.translation_key == "communication_error"
    bot.close.assert_awaited_once()


async def test_multiple_images_are_read_in_one_executor_job(setup, tmp_path):
    service, _, channel = setup
    paths = []
    for name in ("a.png", "b.png"):
        path = tmp_path / name
        path.write_bytes(name.encode())
        paths.append(str(path))
    jobs = []

    async def executor_job(func, *args):
        jobs.append(func)
        return await asyncio.to_thread(func, *args)

    service.hass.async_add_executor_job = executor_job
    await service.async_send_message("hello", target=[1], data={"images": paths})
    files = channel.send.await_args.kwargs["files"]
    assert [f.filename for f in files] == ["a.png", "b.png"]
    assert len(jobs) == 1
