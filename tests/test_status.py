"""Recognition of IR hubs that do not implement DP_QUERY."""

import importlib.util
import sys
import types
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STATUS_PATH = ROOT / "custom_components" / "localtuya_rc" / "status.py"


def _load_status():
    tinytuya = types.ModuleType("tinytuya")
    tinytuya.ERR_JSON = 900
    sys.modules["tinytuya"] = tinytuya
    spec = importlib.util.spec_from_file_location("localtuya_rc_status_under_test", STATUS_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


STATUS = _load_status()


def test_dp_query_unsupported_matches_the_decrypted_text():
    status = {
        "Error": "Invalid JSON Response from Device",
        "Err": "900",
        "Payload": "json obj data unvalid",
    }
    assert STATUS.dp_query_unsupported(status) is True


def test_dp_query_unsupported_matches_invalid_json_field():
    status = {
        "Error": "Invalid JSON Response from Device",
        "Err": 900,
        "invalid_json": "json obj data unvalid",
    }
    assert STATUS.dp_query_unsupported(status) is True


def test_dp_query_unsupported_rejects_other_errors_and_a_normal_status():
    assert STATUS.dp_query_unsupported(
        {"Error": "Unexpected Payload from Device", "Err": "904", "Payload": None}
    ) is False
    assert STATUS.dp_query_unsupported(
        {"Error": "Check device key or version", "Err": "914", "Payload": "json obj data unvalid"}
    ) is False
    assert STATUS.dp_query_unsupported({"dps": {"1": "study"}}) is False
    assert STATUS.dp_query_unsupported(None) is False
