"""Live Porter constructors must distinguish a tap from a held-pedal SET cue."""
import ast
import math
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from opendbc.car.hyundai.porter import PORTER_PEDAL_SET_MIN_HOLD_S
from opendbc.car.hyundai.porter_main_set import PorterMainSet
from opendbc.car.hyundai.porter_pedal_set import PorterPedalCapture
from openpilot.selfdrive.car.porter_set_speed import PorterSetSpeedSync

ROOT = Path(__file__).resolve().parents[4]


def live_constructor(file, attribute, factory):
  tree = ast.parse((ROOT / file).read_text())
  assignment = next(n for n in ast.walk(tree) if isinstance(n, ast.Assign) and
                    any(isinstance(t, ast.Attribute) and t.attr == attribute for t in n.targets))
  env = dict(CP=NS(safetyConfigs=[NS(safetyParam=15489)]),
             PORTER_PEDAL_SET_MIN_HOLD_S=PORTER_PEDAL_SET_MIN_HOLD_S)
  env[factory.__name__] = factory
  return eval(compile(ast.Expression(assignment.value), str(file), 'eval'), env)


def main_state():
  return live_constructor('opendbc_repo/opendbc/car/hyundai/carcontroller.py', 'porter_main_set', PorterMainSet)


def capture_state():
  return live_constructor('openpilot/selfdrive/controls/controlsd.py', 'porter_pedal_capture', PorterPedalCapture)


def sync_state():
  return live_constructor('openpilot/selfdrive/car/cruise.py', 'porter_set_speed_sync', PorterSetSpeedSync)


@pytest.mark.parametrize('factory', [main_state, capture_state, sync_state])
def test_actual_production_constructors_select_one_second(factory):
  assert factory().minimum_pedal_hold_s == 1.


def standby_run(held_ticks, *, cancel=False, late_request=False, interrupted=False, state=None):
  state = state or main_state()
  released = 100 + held_ticks
  output = []
  for tick in range(released + 400):
    gas = 100 <= tick < released
    button = state.update(
      tick * .01, tick // 2, main_pressed=tick < 2,
      manual_button=4 if cancel and tick == 60 else 0,
      blocked=interrupted and released - 1 <= tick <= released + 1,
      request=not gas and not (late_request and released <= tick < released + 20),
      stock_enabled=False, configured=True, gas_pressed=gas, sample_age_s=.004)
    if button is not None:
      output.append((tick, button))
  return state, output, released


@pytest.mark.parametrize('held_ticks', [1, 10, 20, 39, 40, 60, 99, 100, 101, 150])
@pytest.mark.parametrize('cancel', [False, True])
def test_standby_and_cancel_rearm_require_a_long_pedal_then_release(held_ticks, cancel):
  state, output, released = standby_run(held_ticks, cancel=cancel)
  presses = [tick for tick, button in output if button == 2]
  assert bool(presses) == (held_ticks >= 100)
  if presses:
    assert released <= presses[0] <= released + 2
    assert len(presses) <= 6  # Same existing pulse budget, not a longer SET hold.
    assert state.requests == 1
  else:
    assert state.requests == 0


@pytest.mark.parametrize('change', ['late_request', 'interrupted'])
def test_long_release_blocked_or_expired_is_not_run_later(change):
  state, output, _ = standby_run(120, **{change: True})
  assert state.requests == 0
  assert not any(button == 2 for _, button in output)


@pytest.mark.parametrize('held_ticks', [0, 20, 99, 100, 150])
def test_old_pulse_shape_also_obeys_the_selected_one_second_policy(held_ticks):
  state, output, released = standby_run(held_ticks, state=PorterMainSet(minimum_pedal_hold_s=1.))
  presses = [tick for tick, button in output if button == 2]
  assert bool(presses) == (held_ticks >= 100)
  assert state.requests == int(held_ticks >= 100)
  if presses:
    assert released <= presses[0] <= released + 2


@pytest.mark.parametrize('held_ticks', [10, 39, 40, 60, 99, 100, 150])
def test_active_speed_capture_uses_the_same_long_pedal_boundary(held_ticks):
  state = capture_state()
  assert not state.observe(0., False, True)
  for tick in range(1, held_ticks + 1):
    assert not state.observe(tick * .01, True, True)
  assert state.observe((held_ticks + 1) * .01, False, True) == (held_ticks >= 100)
  assert not state.observe((held_ticks + 2) * .01, False, True)


@pytest.mark.parametrize('interruption', ['boot_held', 'invalid', 'clock_gap'])
def test_active_capture_does_not_reuse_an_unqualified_held_pedal(interruption):
  state = capture_state()
  state.observe(0., interruption == 'boot_held', True)
  for tick in range(1, 151):
    if interruption == 'clock_gap' and 70 <= tick < 90:
      continue
    state.observe(tick * .01, True, not (interruption == 'invalid' and tick == 75))
  assert not state.observe(1.51, False, True)


@pytest.mark.parametrize('held_ticks', [20, 60, 99, 100, 150])
def test_confirmed_stock_speed_is_not_adopted_from_a_short_tap(held_ticks):
  state = sync_state()
  cp = NS(carFingerprint='HYUNDAI_PORTER_II_EV', pcmCruise=True, openpilotLongitudinalControl=False,
          safetyConfigs=[NS(safetyParam=15489)])
  cs = NS(gasPressed=False, canValid=True, canTimeout=False, accFaulted=False, gearShifter='drive',
          brakePressed=False, brakeHoldActive=False, parkingBrake=False, vEgoCluster=50 / 3.6,
          cruiseState=NS(enabled=False, available=True, speed=0.))
  cc = NS(cruiseControl=NS(cancel=False, resume=True))

  def update(tick):
    return state.update(tick * .01, cp, cs, cc, configured=True, speed_from_pcm=0)

  update(0)
  cs.gasPressed = True
  for tick in range(1, held_ticks + 1):
    assert update(tick) is None
  cs.gasPressed = False
  assert update(held_ticks + 1) is None
  cs.cruiseState.enabled = True
  cs.cruiseState.speed = 50 / 3.6
  result = update(held_ticks + 3)
  assert result == (50. if held_ticks >= 100 else None)


@pytest.mark.parametrize('factory', [PorterMainSet, PorterPedalCapture, PorterSetSpeedSync])
@pytest.mark.parametrize('duration', [0., -.1, math.nan, math.inf])
def test_invalid_duration_cannot_disable_pedal_intent_guard(factory, duration):
  with pytest.raises(ValueError):
    factory(minimum_pedal_hold_s=duration)
