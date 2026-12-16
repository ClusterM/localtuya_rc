"""Tests for the notification shown after learning a command."""

import asyncio
import types

from test_remote_recovery import _make_remote, remote_module  # noqa: F401


class _Storage:
    def __init__(self):
        self.saved = None

    async def async_load(self):
        return {}

    async def async_save(self, data):
        self.saved = data


def test_learn_notification_quotes_device_and_command_names(remote_module, monkeypatch):
    """Issue #26: an unquoted `command: off` example is read back as False."""
    remote, device_class = _make_remote(remote_module, [])
    device_class.receive_button = lambda _self, _timeout: "captured-code"
    device_class.base64_to_pulses = staticmethod(lambda _code: [9000, 4500, 560, 560, 560])
    monkeypatch.setattr(
        remote_module,
        "rc_auto_decode",
        lambda _pulses, force_raw=False: "raw:9000,4500,560" if force_raw else "nec:addr=0x01,cmd=0x02",
    )
    messages = []
    monkeypatch.setattr(remote_module, "async_create", lambda _hass, message, **_kwargs: messages.append(message))

    async def run_in_executor(func, *args):
        return func(*args)

    remote.hass = types.SimpleNamespace(async_add_executor_job=run_in_executor)
    remote.entity_id = "remote.test"
    remote.schedule_update_ha_state = lambda: None
    remote._storage = _Storage()

    asyncio.run(remote.async_learn_command(device="living room", command=["off"]))

    assert remote._storage.saved == {"living room": {"off": "nec:addr=0x01,cmd=0x02"}}
    assert '  device: "living room"\n  command: "off"</pre>' in messages[-1]
