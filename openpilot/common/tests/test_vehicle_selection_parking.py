"""Use actual CAN-FD packing/CRC and cereal events; never connect to vehicle IPC."""

from collections import deque
from types import SimpleNamespace as NS

import pytest

from opendbc.can.packer import CANPacker
from openpilot.cereal import log
from openpilot.common.vehicle_selection_parking import MAX_EVENTS, MAX_FRAMES, PassiveParkMonitor, ParkingReader

START = 10_000_000_000
STEP = 10_000_000


def event(timestamp, packets, *, valid=True):
  msg = log.Event.new_message(logMonoTime=timestamp, valid=valid)
  msg.init('can', len(packets))
  for frame, (address, data, bus) in zip(msg.can, packets, strict=True):
    frame.address, frame.dat, frame.src = address, data, bus
  return msg


def packets(packer, *, bus=0, gear=0, speed=0):
  return [packer.make_can_msg('ACCELERATOR', bus, {'GEAR': gear}),
          packer.make_can_msg('WHEEL_SPEEDS', bus, {f'WHEEL_SPEED_{i}': speed for i in range(1, 5)})]


def feed(monitor, packer, *, start=START, count=60, **values):
  for i in range(count):
    now = start + i * STEP
    monitor.receive(event(now, packets(packer, **values)), now)
  return now


@pytest.mark.parametrize('bus', [0, 1])
def test_actual_ev_park_needs_both_signals_and_continuous_dwell(bus):
  monitor, packer = PassiveParkMonitor(), CANPacker('hyundai_canfd_generated')
  now = feed(monitor, packer, count=40, bus=bus)
  assert not monitor.parked(now)
  now = feed(monitor, packer, start=now + STEP, count=20, bus=bus)
  assert monitor.parked(now)
  assert not monitor.parked(now + 260_000_000)
  now = feed(monitor, packer, start=now + 300_000_000, count=20, bus=bus)
  assert not monitor.parked(now)  # stale evidence cannot survive a gap


@pytest.mark.parametrize('bus', [2, 128, 129])
def test_camera_bus_and_tx_receipts_never_confirm_park(bus):
  monitor, packer = PassiveParkMonitor(), CANPacker('hyundai_canfd_generated')
  now = feed(monitor, packer, bus=bus)
  assert not monitor.parked(now)


@pytest.mark.parametrize('only', [0, 1])
def test_missing_gear_or_wheels_never_confirms_park(only):
  monitor, packer = PassiveParkMonitor(), CANPacker('hyundai_canfd_generated')
  for i in range(70):
    now = START + i * STEP
    monitor.receive(event(now, [packets(packer)[only]]), now)
  assert not monitor.parked(now)


@pytest.mark.parametrize('kind', ['crc', 'length', 'counter', 'invalid', 'stale', 'future', 'reordered', 'oversized'])
def test_bad_input_immediately_revokes_park(kind):
  monitor, packer = PassiveParkMonitor(), CANPacker('hyundai_canfd_generated')
  now = feed(monitor, packer)
  assert monitor.parked(now)
  old = packets(packer)
  now += STEP
  monitor.receive(event(now, old), now)
  now += STEP
  data = packets(packer)
  timestamp, valid = now, True
  if kind in ('crc', 'length'):
    address, payload, bus = data[0]
    if kind == 'crc':
      payload = bytes([payload[0] ^ 1]) + payload[1:]
    else:
      payload = payload[:-1]
    data[0] = address, payload, bus
  elif kind == 'counter':
    data = old
  elif kind == 'invalid':
    valid = False
  elif kind == 'stale':
    timestamp -= 300_000_000
  elif kind == 'future':
    timestamp += 1
  elif kind == 'reordered':
    timestamp -= STEP
  elif kind == 'oversized':
    data *= MAX_FRAMES
  monitor.receive(event(timestamp, data, valid=valid), now)
  assert not monitor.parked(now)


@pytest.mark.parametrize('gear,speed', [(5, 0), (6, 0), (7, 0), (0, 0.5), (0, 20)])
def test_nonpark_or_wheel_motion_immediately_revokes_park(gear, speed):
  monitor, packer = PassiveParkMonitor(), CANPacker('hyundai_canfd_generated')
  now = feed(monitor, packer)
  assert monitor.parked(now)
  now += STEP
  monitor.receive(event(now, packets(packer, gear=gear, speed=speed)), now)
  assert not monitor.parked(now)


def test_contradictory_other_bus_is_not_hidden_by_good_park_bus():
  monitor, packer = PassiveParkMonitor(), CANPacker('hyundai_canfd_generated')
  now = feed(monitor, packer)
  other = CANPacker('hyundai_canfd_generated')
  now = feed(monitor, other, start=now + STEP, count=2, bus=1, gear=5)
  assert not monitor.parked(now)


class Socket:
  def __init__(self, events):
    self.events = deque(events)

  def receive(self, non_blocking=False):
    assert non_blocking
    return self.events.popleft() if self.events else None


def test_reader_is_lazy_receive_only_and_releases_resources(monkeypatch):
  import sys

  socket = Socket([])
  opens = []
  message = NS(sub_sock=lambda name, **kw: opens.append((name, kw)) or socket, log_from_bytes=lambda value: value)
  monkeypatch.setitem(sys.modules, 'openpilot.cereal.messaging', message)
  import openpilot.cereal
  monkeypatch.setattr(openpilot.cereal, 'messaging', message, raising=False)
  reader = ParkingReader(clock=lambda: now)
  assert reader.socket is None
  assert not opens
  packer = CANPacker('hyundai_canfd_generated')
  for i in range(60):
    now = START + i * STEP
    socket.events.append(event(now, packets(packer)))
    ready = reader.parked(now / 1e9)
  assert ready
  assert opens == [('can', {'timeout': 0})]
  reader.close()
  assert reader.socket is reader.monitor is reader.messaging is None


@pytest.mark.parametrize('fault', ['overload', 'exception'])
def test_reader_fails_closed_and_drops_unexamined_backlog(fault):
  reader = ParkingReader(clock=lambda: START)
  msg = event(START, [])
  reader.socket = Socket([msg] * (MAX_EVENTS + 1))
  if fault == 'exception':
    reader.socket.receive = lambda **kw: (_ for _ in ()).throw(RuntimeError('IPC unavailable'))
  reader.monitor = PassiveParkMonitor()
  reader.messaging = NS(log_from_bytes=lambda value: value)
  assert not reader.parked(START / 1e9)
  assert reader.socket is reader.monitor is reader.messaging is None


def test_counter_wrap_and_a_single_moving_wheel():
  monitor, packer = PassiveParkMonitor(), CANPacker('hyundai_canfd_generated')
  now = feed(monitor, packer, count=320)
  assert monitor.parked(now)
  data = [packer.make_can_msg('ACCELERATOR', 0, {'GEAR': 0}),
          packer.make_can_msg('WHEEL_SPEEDS', 0, {'WHEEL_SPEED_4': 1})]
  now += STEP
  monitor.receive(event(now, data), now)
  assert not monitor.parked(now)
