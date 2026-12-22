"""The manual vehicle queue must stay private across Carrot Web updates."""
import json

import pytest

from openpilot.common.vehicle_selection import IONIQ5, PENDING
from openpilot.selfdrive.carrot.server.services import params


def test_pending_choice_is_not_writable_through_web(monkeypatch):
  monkeypatch.setattr(params, "HAS_PARAMS", False)
  monkeypatch.setattr(params, "_mem_store", {})
  with pytest.raises(ValueError, match="controlled internally"):
    params.set_param_value(PENDING, {"version": 2, "vehicle": IONIQ5, "boot": "other"})
  assert PENDING not in params._mem_store


def test_legacy_backup_omits_pending_choice_and_opt_ins(tmp_path):
  path = tmp_path / "params_backup.json"
  path.write_text(json.dumps({
    PENDING: {"version": 2, "vehicle": IONIQ5, "boot": "other"},
    "DriverMonitoringSessionDisabled": "1",
    "JetsonLegacyUpdatePending": "1",
    "DriverMonitoringEnabled": "0",
    "ModelVSignalDecel": "1",
    "CarrotResearchMode": "1",
    "DriverMonitoringMode": "1",
  }), encoding="utf-8")
  assert params.read_param_backup_values(str(path)) == {"DriverMonitoringMode": "1"}


def test_restore_cannot_select_a_vehicle_or_enable_research(monkeypatch):
  monkeypatch.setattr(params, "HAS_PARAMS", True)
  monkeypatch.setattr(params, "Params", object)
  monkeypatch.setattr(params, "ParamKeyType", object)
  monkeypatch.setattr(params, "_catalog_definitions", dict)
  monkeypatch.setattr(params, "get_param_values", lambda names, defaults: {})
  monkeypatch.setattr(params, "resolve_param_type", lambda *args: pytest.fail("protected key reached restore"))
  data = {PENDING: {"version": 2, "vehicle": IONIQ5, "boot": "other"}, "CarrotResearchMode": True}
  preview = params.preview_param_restore_values(data)
  assert {item["key"]: item["status"] for item in preview["entries"]} == {PENDING: "invalid", "CarrotResearchMode": "skipped"}
  assert preview["summary"]["selected"] == 0
  assert params.restore_param_values_from_backup(data) == {"ok_cnt": 0, "fail_cnt": 0, "fails": []}
