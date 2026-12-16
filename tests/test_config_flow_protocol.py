"""Setup probes for protocol 3.5 Smart IR hubs that answer ERR 900."""

import asyncio
import importlib.util
import sys
import types
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_DIR = ROOT / "custom_components" / "localtuya_rc"
PACKAGE_NAME = "localtuya_rc_cfgtest"


def _install_module(name, **attributes):
    module = types.ModuleType(name)
    module.__dict__.update(attributes)
    sys.modules[name] = module
    return module


def _load_config_flow():
    """Load config_flow.py without a Home Assistant installation."""
    homeassistant = _install_module("homeassistant")
    homeassistant.__path__ = []

    class ConfigFlow:
        def __init_subclass__(cls, domain=None, **kwargs):
            return super().__init_subclass__(**kwargs)

    class OptionsFlow:
        pass

    config_entries = _install_module(
        "homeassistant.config_entries",
        ConfigFlow=ConfigFlow,
        OptionsFlow=OptionsFlow,
    )
    homeassistant.config_entries = config_entries
    _install_module("homeassistant.core", callback=lambda func: func)
    helpers = _install_module("homeassistant.helpers")
    helpers.__path__ = []
    _install_module(
        "homeassistant.helpers.config_validation",
        string=str,
        boolean=bool,
    )
    _install_module(
        "homeassistant.const",
        CONF_NAME="name",
        CONF_HOST="host",
        CONF_DEVICE_ID="device_id",
        CONF_REGION="region",
        CONF_CLIENT_ID="client_id",
        CONF_CLIENT_SECRET="client_secret",
    )
    _install_module(
        "voluptuous",
        Required=lambda value, **_kwargs: value,
        In=lambda values: values,
        Schema=lambda schema: schema,
    )

    class Cloud:
        pass

    tinytuya = _install_module(
        "tinytuya",
        Contrib=types.SimpleNamespace(IRRemoteControlDevice=object),
        Cloud=Cloud,
        ERR_JSON=900,
    )
    tinytuya.__path__ = []

    package = _install_module(PACKAGE_NAME)
    package.__path__ = [str(PACKAGE_DIR)]

    const_spec = importlib.util.spec_from_file_location(
        f"{PACKAGE_NAME}.const", PACKAGE_DIR / "const.py"
    )
    const_module = importlib.util.module_from_spec(const_spec)
    sys.modules[const_spec.name] = const_module
    const_spec.loader.exec_module(const_module)

    status_spec = importlib.util.spec_from_file_location(
        f"{PACKAGE_NAME}.status", PACKAGE_DIR / "status.py"
    )
    status_module = importlib.util.module_from_spec(status_spec)
    sys.modules[status_spec.name] = status_module
    status_spec.loader.exec_module(status_module)

    spec = importlib.util.spec_from_file_location(
        f"{PACKAGE_NAME}.config_flow", PACKAGE_DIR / "config_flow.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


CONFIG_FLOW = _load_config_flow()


def test_auto_tries_protocol_35_before_older_versions():
    assert CONFIG_FLOW.TUYA_VERSIONS[0] == 3.5
    assert 3.3 in CONFIG_FLOW.TUYA_VERSIONS


def test_auto_prefers_control_type_2_on_newer_protocols():
    candidates = CONFIG_FLOW.LocalTuyaIRConfigFlow._control_type_candidates
    assert candidates("Auto", 3.5) == [2, 1, 0]
    assert candidates("Auto", "3.4") == [2, 1, 0]
    assert candidates("Auto", 3.3) == [1, 2, 0]
    assert candidates("1", 3.5) == [1]
    assert candidates(2, 3.3) == [2]


def test_protocol_mismatch_does_not_try_more_control_types():
    exhausted = CONFIG_FLOW.LocalTuyaIRConfigFlow._control_type_probe_exhausted
    assert exhausted("protocol_mismatch") is True
    assert exhausted("bad_key_or_version") is True
    assert exhausted("bad_response_format") is False
    assert exhausted("cannot_connect_timeout") is False


def test_connection_passes_protocol_version_as_float():
    recorded = {}

    class FakeDevice:
        def __init__(self, **kwargs):
            recorded.update(kwargs)
            self.control_type = kwargs.get("control_type", 0)

        def status(self):
            return {"dps": {"1": ""}}

    CONFIG_FLOW.Contrib.IRRemoteControlDevice = FakeDevice
    flow = CONFIG_FLOW.LocalTuyaIRConfigFlow()
    device, status = flow._test_connection(
        "device-id", "192.0.2.10", "local-key", "3.5", 2
    )

    assert isinstance(device, FakeDevice)
    assert recorded["version"] == 3.5
    assert recorded["control_type"] == 2
    assert status == {"dps": {"1": ""}}


def test_protocol_35_err900_with_control_type_is_a_successful_probe():
    class FakeDevice:
        def __init__(self, **kwargs):
            self.control_type = kwargs.get("control_type", 0)

        def status(self):
            return {
                "Error": "Invalid JSON Response from Device",
                "Err": "900",
                "Payload": "json obj data unvalid",
            }

    CONFIG_FLOW.Contrib.IRRemoteControlDevice = FakeDevice
    flow = CONFIG_FLOW.LocalTuyaIRConfigFlow()
    device, status = flow._test_connection(
        "device-id", "192.0.2.10", "local-key", "3.5", 2
    )

    assert flow._probe_failure(status, None, "3.5", device, "2") is None


def test_auto_does_not_guess_control_type_for_a_hub_without_dp_query():
    """status() cannot tell control type 1 from 2 on these hubs."""

    class FakeDevice:
        control_type = 2

    flow = CONFIG_FLOW.LocalTuyaIRConfigFlow()
    status = {
        "Error": "Invalid JSON Response from Device",
        "Err": "900",
        "invalid_json": "json obj data unvalid",
    }

    assert flow._probe_failure(status, None, 3.5, FakeDevice(), "Auto") == "no_control_type"


def test_err900_on_protocol_33_is_still_a_failure():
    class FakeDevice:
        control_type = 1

    flow = CONFIG_FLOW.LocalTuyaIRConfigFlow()
    status = {"Error": "Invalid JSON", "Err": "900", "Payload": None}

    assert flow._probe_failure(status, None, 3.3, FakeDevice()) == "bad_response_format"


def test_err900_without_a_control_type_is_still_a_failure():
    class FakeDevice:
        control_type = 0

    flow = CONFIG_FLOW.LocalTuyaIRConfigFlow()
    status = {"Error": "Invalid JSON", "Err": 900, "Payload": None}

    assert flow._probe_failure(status, None, 3.5, FakeDevice()) == "bad_response_format"


def _form_flow():
    async def run_in_executor(func, *args):
        return func(*args)

    flow = CONFIG_FLOW.LocalTuyaIRConfigFlow()
    flow.hass = types.SimpleNamespace(async_add_executor_job=run_in_executor)
    flow.async_show_form = lambda **kwargs: kwargs
    return flow


def _submit_cloud_step(monkeypatch, devices, raw):
    class FakeCloud:
        def __init__(self, *_args):
            self.getdevices_raw = None

        def getconnectstatus(self):
            return {"Error": "Missing DeviceID Parameter", "Err": "912", "Payload": None}

        def getdevices(self):
            self.getdevices_raw = raw
            return devices

    monkeypatch.setattr(CONFIG_FLOW, "Cloud", FakeCloud)
    return asyncio.run(_form_flow().async_step_cloud({
        CONFIG_FLOW.CONF_REGION: "eu",
        CONFIG_FLOW.CONF_CLIENT_ID: "client-id",
        CONFIG_FLOW.CONF_CLIENT_SECRET: "client-secret",
    }))


def test_cloud_step_shows_the_error_returned_by_tuya(monkeypatch):
    """Issue #25: an expired IoT Core subscription looked like an empty account."""
    form = _submit_cloud_step(monkeypatch, [], {
        "result": [],
        "success": False,
        "code": 28841002,
        "msg": "No permissions. Your subscription to cloud development plan has expired.",
    })

    assert form["errors"] == {"base": "cloud_api_error"}
    assert form["description_placeholders"] == {
        "cloud_message": "No permissions. Your subscription to cloud development plan has expired. (code 28841002)",
    }


def test_cloud_step_shows_a_tinytuya_error(monkeypatch):
    form = _submit_cloud_step(
        monkeypatch,
        {"Error": "Error Response from Tuya Cloud", "Err": "913", "Payload": "Unable to get device list"},
        None,
    )

    assert form["errors"] == {"base": "cloud_api_error"}
    assert form["description_placeholders"] == {"cloud_message": "Unable to get device list"}


def test_cloud_step_without_devices_still_reports_an_empty_account(monkeypatch):
    form = _submit_cloud_step(monkeypatch, [], {"result": [], "success": True})

    assert form["errors"] == {"base": "cloud_no_devices"}


def test_failed_config_step_does_not_leak_errors_into_a_new_flow():
    """Issue #45: a mutable `errors={}` default kept the last error."""

    class FakeDevice:
        def __init__(self, **kwargs):
            self.control_type = kwargs.get("control_type", 0)

        def status(self):
            return {"Error": "Check device key or version", "Err": "914", "Payload": None}

    CONFIG_FLOW.Contrib.IRRemoteControlDevice = FakeDevice
    failed = asyncio.run(_form_flow().async_step_config({
        CONFIG_FLOW.CONF_NAME: "IR",
        CONFIG_FLOW.CONF_HOST: "192.0.2.10",
        CONFIG_FLOW.CONF_DEVICE_ID: "device-id",
        CONFIG_FLOW.CONF_LOCAL_KEY: "wrong-key",
        CONFIG_FLOW.CONF_PERSISTENT_CONNECTION: False,
        CONFIG_FLOW.CONF_PROTOCOL_VERSION: "3.3",
        CONFIG_FLOW.CONF_CONTROL_TYPE: "1",
    }))
    assert failed["errors"] == {"base": "bad_key_or_version"}

    fresh = _form_flow()
    assert asyncio.run(fresh.async_step_config())["errors"] == {}
    assert asyncio.run(fresh.async_step_pre_scan())["errors"] == {}
    fresh.cloud_devices = []
    assert asyncio.run(fresh.async_step_ask_ip())["errors"] == {}
