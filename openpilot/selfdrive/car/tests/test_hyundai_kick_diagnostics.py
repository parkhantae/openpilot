"""Ioniq diagnostic events must never change turn signal admission."""
from openpilot.selfdrive.car.tests.test_hyundai_kick import output as output


def test_gate_diagnostic_is_bounded_and_does_not_admit_missing_stock(output):
  gate, _ = output
  events = []
  gate.event = lambda name, **data: events.append((name, data))
  assert not gate.update(True, 10.)
  assert not gate.update(True, 10.1)
  assert len(events) == 1
  name, data = events[0]
  assert name == 'canfdIndicatorGate'
  assert data['owner_held'] and data['enabled']
  assert not data['stock_ready'] and not data['driver_valid'] and not data['ready']
  assert not gate.update(True, 12.1)
  assert len(events) == 2


def test_gate_diagnostic_failure_does_not_change_admission(output):
  gate, _ = output
  def fail(*args, **kwargs):
    raise RuntimeError('test diagnostic failure')
  gate.event = fail
  assert not gate.update(True, 10.)
