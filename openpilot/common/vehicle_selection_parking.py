"""Receive-only Ioniq EV Park evidence for the manual vehicle selector.

This does not identify a vehicle, change settings or authorize vehicle control.
It is used only while the selection panel is visible, when the running vehicle
parser cannot provide valid Park feedback after moving the device between cars.
"""

import math
import time

MAX_AGE_NS = 250_000_000
PARK_DWELL_NS = 500_000_000
MAX_EVENTS = 64
MAX_FRAMES = 4096


class _ParkBus:
  def __init__(self, dbc, gear, gear_signal, wheels, wheel_signals, bus):
    from opendbc.can.parser import CANParser

    self.parser = CANParser(dbc, [(gear, 50), (wheels, 50)], bus)
    self.gear, self.gear_signal = gear, gear_signal
    self.wheels, self.wheel_signals = wheels, wheel_signals
    self.addresses = {s.address: s.size for s in self.parser.message_states.values()}
    self.reset()

  def reset(self):
    self.seen = {}
    self.since = None

  def receive(self, timestamp, address, data):
    if len(data) != self.addresses[address]:
      return False
    updated = self.parser.update([(timestamp, [(address, data, self.parser.bus)])])
    if address not in updated or self.parser.message_states[address].counter_fail:
      return False
    self.seen[address] = timestamp
    return True

  def fresh(self, name, now):
    address = self.parser.dbc.name_to_msg[name].address
    return address in self.seen and 0 <= now - self.seen[address] <= MAX_AGE_NS

  def unsafe(self, now):
    if self.fresh(self.gear, now) and self.parser.vl[self.gear][self.gear_signal] != 0:  # EV ACCELERATOR: P=0
      return True
    if self.fresh(self.wheels, now):
      return any(not math.isfinite(v) or abs(v) > 0.36 for v in
                 (self.parser.vl[self.wheels][s] for s in self.wheel_signals))
    return False

  def parked(self, now):
    complete = self.fresh(self.gear, now) and self.fresh(self.wheels, now) and not self.unsafe(now)
    if not complete:
      self.since = None
      return False
    if self.since is None:
      self.since = now
    return now - self.since >= PARK_DWELL_NS


class PassiveParkMonitor:
  def __init__(self):
    self.buses = [
      _ParkBus('hyundai_canfd_generated', 'ACCELERATOR', 'GEAR', 'WHEEL_SPEEDS',
               tuple(f'WHEEL_SPEED_{i}' for i in range(1, 5)), bus) for bus in (0, 1)
    ]
    self.last_event = None

  def reset(self):
    for bus in self.buses:
      bus.reset()
    self.last_event = None

  def parked(self, now):
    if any(bus.unsafe(now) for bus in self.buses):
      for bus in self.buses:
        bus.since = None
      return False
    # Evaluate every bus; short circuiting must not hide stale evidence.
    parked = [bus.parked(now) for bus in self.buses]
    return any(parked)

  def receive(self, event, now):
    timestamp = event.logMonoTime
    if (not event.valid or event.which() != 'can' or not 0 <= now - timestamp <= MAX_AGE_NS
        or (self.last_event is not None and timestamp <= self.last_event) or len(event.can) > MAX_FRAMES):
      self.reset()
      return
    self.parked(timestamp)  # Expire gaps before accepting a new sample.
    self.last_event = timestamp
    for frame in event.can:
      for bus in self.buses:
        if frame.src == bus.parser.bus and frame.address in bus.addresses:
          if not bus.receive(timestamp, frame.address, frame.dat):
            self.reset()
            return
    self.parked(timestamp)


class ParkingReader:
  """Bounded nonblocking CAN subscription. No sockets exist outside the panel."""
  def __init__(self, *, clock=time.monotonic_ns):
    self.socket = None
    self.monitor = None
    self.messaging = None
    self.clock = clock

  def close(self):
    self.socket = self.monitor = self.messaging = None

  def parked(self, now):
    try:
      if self.socket is None:
        from openpilot.cereal import messaging
        self.messaging = messaging
        self.monitor = PassiveParkMonitor()
        self.socket = messaging.sub_sock('can', timeout=0)
      frames = 0
      for _ in range(MAX_EVENTS):
        raw = self.socket.receive(non_blocking=True)
        now_ns = max(int(now * 1e9), self.clock())
        if raw is None:
          return self.monitor.parked(now_ns)
        event = self.messaging.log_from_bytes(raw)
        if event.which() != 'can':
          self.monitor.reset()
          return False
        frames += len(event.can)
        if frames > MAX_FRAMES:
          break
        self.monitor.receive(event, now_ns)
      # Drop an overloaded subscription; never authorize from an unexamined tail.
      self.close()
    except Exception:
      self.close()
    return False
