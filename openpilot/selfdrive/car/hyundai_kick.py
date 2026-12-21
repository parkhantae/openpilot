"""Coordinate native Kick output with external adapters and model lamp isolation."""
from collections import deque
from openpilot.common.tbt_signal import lane_request
from openpilot.common.runtime_diagnostics import PhaseTiming
from openpilot.selfdrive.car.bluetooth_tap import BluetoothTap

from opendbc.car.hyundai.values import CAR, HyundaiSafetyFlags, HyundaiExtFlags
from opendbc.car.hyundai.hyundaicanfd import CanBus
from opendbc.car.hyundai.stalks import CLASSIC_STALK, ALT_STALK, decode_stalk
from opendbc.car.hyundai.spas import ParkingSession, StockMonitor, SPAS
from openpilot.selfdrive.carrot.bluetooth.model import atomic_json, read_json, MAC, RUNTIME
from tools.jetlink.blink_owner import Owner  # noqa: TID251 -- shared physical output lease
from tools.jetlink.blink_protocol import Process, fresh  # noqa: TID251 -- common indicator policy worker


class KickOutput:
  def __init__(self, cp, params, *, event=None):
    self.configured = (cp.brand == 'hyundai' and not cp.passive and
                       any(cfg.safetyParam & HyundaiSafetyFlags.CANFD_BLINKER_KICK for cfg in cp.safetyConfigs))
    self.params = params
    self.update_timing = PhaseTiming()
    self.event = event
    self.owner = Owner('CANFD Kick', nonblocking_acquire=True)
    self.bus = CanBus(cp).ECAN if self.configured else None
    self.stalk_address = ALT_STALK if getattr(cp, 'extFlags', 0) & HyundaiExtFlags.CANFD_ALT_BLINKER_STALKS else CLASSIC_STALK
    self.contract = StockMonitor(self.bus)
    self.contract_admitted = False
    self.ioniq5_ne = getattr(cp, 'carFingerprint', None) == CAR.HYUNDAI_IONIQ_5
    self.parking_session = None
    self.next_update = self.last_journal = 0.
    self.direction = 0
    self.driver_stamp = self.driver_pressed_at = -1.
    self.driver_direction = None
    self.driver_tap = 0
    self.driver_counts = [0, 0]
    self.source_counts = None
    self.worker = None
    self.worker_retry = self.feedback_at = 0.
    self.record = {}
    self.seen = deque(maxlen=256)
    self.request_id = None
    self.tbt_lane_id = None
    self.bluetooth_lane_id = self.bluetooth_lane_device = None
    self.bluetooth_tap = None
    self.request_side = 0
    self.accepted_id = None
    self.last_sent = -1.
    self.first_sent = None
    self.request_started = self.tap_until = 0.
    self.tapping = False
    self.ready = False
    self.next_gate_diagnostic = 0.

  def observe_driver(self, frames, cs, now):
    if not self.configured:
      return
    # USB/BLE can synthesize lever input. Trust the selected independent message only
    # after Kick has acquired the shared lease and drained their commands.
    exclusive = (self.owner.held and 0 <= now - self.owner.renewed < .2 and
                 self.params.get_bool('CanfdBlinkerKick') and self.params.get_bool('IsOnroad') and cs.canValid)
    source_counts = (getattr(cs, 'leftBlinkerStalkCount', 0), getattr(cs, 'rightBlinkerStalkCount', 0))
    # Preserve ordinary lever events while Kick is off or awaiting ownership.
    # Apply deltas so changing the source cannot manufacture a lever press.
    if self.source_counts is None:
      self.driver_counts = list(source_counts)
    elif not exclusive:
      for index in range(2):
        self.driver_counts[index] = (self.driver_counts[index] + source_counts[index] - self.source_counts[index]) % 256
    self.source_counts = source_counts
    if not exclusive or not 0 <= now - self.driver_stamp < .35:
      self.driver_direction = None
    if exclusive:
      for stamp, packets in frames:
        for address, data, bus in packets:
          if address == 0x7B9 and bus == self.bus and self.parking_session is not None:
            if 0 <= now - stamp / 1e9 < .1:
              self.parking_session.observe(stamp, data)
            else:
              self.parking_session.invalid = True
          if address in SPAS and bus == self.bus:
            if 0 <= now - stamp / 1e9 < .1:
              self.contract.observe(address, bus, data, stamp / 1e9)
              if self.contract.stock[address].consecutive == 0 or (
                  self.request_id is not None and self.contract.stock[address].consecutive < 2):
                self.contract_admitted = False
            else:
              self.contract.stock[address].consecutive = 0
              self.contract_admitted = False
          if address != self.stalk_address or bus != self.bus:
            continue
          lever = decode_stalk(address, data)
          if lever is None or not 0 <= now - stamp / 1e9 < .35:
            self.driver_direction, self.driver_stamp = None, -1.
            continue
          direction, self.driver_tap = lever
          # Establish neutral after startup, loss or an invalid frame before
          # accepting a new press. Count even a press/release in one CAN batch.
          if self.driver_direction is not None:
            if direction in (1, 2) and not self.driver_direction & direction:
              index = direction - 1
              self.driver_counts[index] = (self.driver_counts[index] + 1) % 256
              self.driver_pressed_at = now
            self.driver_direction = direction
          elif direction == 0:
            self.driver_direction = 0
          self.driver_stamp = stamp / 1e9
    cs.turnSignalDriverValid = exclusive and self.driver_direction is not None and 0 <= now - self.driver_stamp < .35
    cs.turnSignalDriverDirection = self.driver_direction if cs.turnSignalDriverValid else 0
    if self.stalk_address == ALT_STALK and cs.turnSignalDriverValid:
      cs.blinkerLever = 1 if self.driver_tap else 2 if self.driver_direction else 0
    cs.leftBlinkerStalkCount, cs.rightBlinkerStalkCount = self.driver_counts

  def update(self, valid, now):
    self.update_timing.reset()
    enabled = self.configured and valid and self.params.get_bool('IsOnroad') and self.params.get_bool('CanfdBlinkerKick')
    self.update_timing.mark('kick_params')
    if not enabled or now >= self.next_update:
      self.owner.acquire(enabled)
      self.next_update = now + .05
    self.update_timing.mark('kick_owner')
    if not enabled or not self.owner.held:
      self.contract = StockMonitor(self.bus)
      self.contract_admitted = False
    # Require ten advancing CRC-valid stock frames before a new request.
    # During an admitted session the ECU may deliberately go quiet; the
    # independent driver message must remain fresh throughout that session.
    stock_ready = self.contract.stock_ready(now)
    if self.request_id is None:
      self.contract_admitted = stock_ready
    driver_active = self.driver_direction not in (None, 0) or 0 <= now - self.driver_pressed_at < .2
    driver_valid = self.driver_direction is not None and 0 <= now - self.driver_stamp < .35
    self.update_timing.mark('kick_contract')
    ready = enabled and self.owner.held and self.contract_admitted and driver_valid and not driver_active
    # Bounded, observational diagnostics only. Do not relax admission or retry
    # consumed requests when any of the checks fails.
    if self.event is not None and self.configured and now >= self.next_gate_diagnostic:
      self.next_gate_diagnostic = now + 2.
      try:
        self.event('canfdIndicatorGate', now=now, ready=bool(ready), enabled=bool(enabled),
                   inputs_valid=bool(valid), owner_held=bool(self.owner.held),
                   stock_ready=bool(stock_ready), contract_admitted=bool(self.contract_admitted),
                   driver_valid=bool(driver_valid), driver_active=bool(driver_active),
                   driver_sample_age=round(now-self.driver_stamp, 3) if self.driver_stamp >= 0. else None,
                   worker_present=self.worker is not None,
                   source_fresh=fresh(self.record.get('stamp'), now, .2),
                   source_ok=self.record.get('ok') is True,
                   request_active=self.request_id is not None)
      except Exception:
        # A diagnostic sink failure must not affect the existing output gate.
        pass
    return ready

  def request(self, cs, now, initialized, ready, *, clock=None, model=None, lateral_active=False):
    """Translate the existing source's fresh hold/tap into a leased SPAS direction."""
    enabled = self.configured and self.params.get_bool('IsOnroad') and self.params.get_bool('CanfdBlinkerKick')
    if self.worker is not None and (not enabled or self.worker.process.poll() is not None):
      self.worker.close(wait=False)
      self.worker = None
      self.record = {}
      self.worker_retry = now + 1.
    if enabled and initialized and self.worker is None and now >= self.worker_retry:
      try:
        self.worker = Process('blink_source.py', 'kick')
      except OSError:
        self.worker_retry = now + 5.
    record = self.worker.latest() if self.worker is not None else None
    # The producer may publish while latest() drains the socket. Judge its
    # timestamp after the read, using the caller's live or replay clock.
    if clock is not None:
      now = clock()
    if isinstance(record, dict):
      self.record = record
    record = self.record
    self.ready = bool(enabled and ready and initialized and cs.canValid and str(cs.gearShifter) == 'drive' and
                      not cs.blinkerLever and not (cs.leftBlinker and cs.rightBlinker))
    healthy = self.ready and fresh(record.get('stamp'), now, .2) and record.get('ok') is True
    hold = record.get('hold')
    candidate = hold if isinstance(hold, dict) else None
    if candidate is None:
      events = record.get('events', [])
      if isinstance(events, list):
        candidate = next((event for event in reversed(events[-4:]) if isinstance(event, dict) and
                          fresh(event.get('time'), now, .4)), None)
    candidate = candidate or {}
    ident = candidate.get('id')
    side = {'left': 3, 'right': 4}.get(candidate.get('direction'), 0)
    valid_request = isinstance(ident, str) and 0 < len(ident) <= 100 and side != 0
    if self.request_id is not None:
      continuing = (self.tapping and now < self.tap_until or
                    not self.tapping and valid_request and ident == self.request_id and side == self.request_side)
      if self.bluetooth_tap is not None:
        devices = record.get('devices', [])
        continuing = (healthy and hold is None and isinstance(devices, list) and self.bluetooth_tap.device in devices and
                      self.bluetooth_tap.update(now, cs, model, lateral_active))
      if self.parking_session is not None and self.parking_session.remote_device is not None:
        continuing = continuing and self.remote_live(self.parking_session.remote_device)
        if not self.tapping and not cs.standstill and not self.parking_session.stock_resumed:
          self.parking_session.invalid = True
      opposite = cs.rightBlinker if self.request_side == 3 else cs.leftBlinker
      ended = not healthy or not continuing or opposite or now - self.request_started >= 300.
      if self.bluetooth_lane_id is not None and (ended or not self.bluetooth_lane_live(now)):
        try:
          previous = read_json(RUNTIME/'boundary-indicator.json', {})
          if isinstance(previous, dict) and previous.get('bluetooth_lane_request') == self.bluetooth_lane_id:
            previous.pop('bluetooth_lane_request')
            atomic_json(RUNTIME/'boundary-indicator.json', previous)
        except OSError:
          pass  # Fails closed within 200 ms without renewal; preserve the lamp mask.
        self.bluetooth_lane_id = self.bluetooth_lane_device = None
      if self.tbt_lane_id is not None and (ended or record.get('tbt_lane_request') != self.tbt_lane_id):
        # Keep remaining flashes isolated after cancellation or handover. Only
        # the short steering permission is removed, never its ownership mask.
        try:
          previous = read_json(RUNTIME/'boundary-indicator.json', {})
          if isinstance(previous, dict) and previous.get('tbt_lane_request') == self.tbt_lane_id:
            previous.pop('tbt_lane_request')
            atomic_json(RUNTIME/'boundary-indicator.json', previous)
        except OSError:
          pass  # The permission still expires after 200 ms without renewal.
        self.tbt_lane_id = None
      if ended:
        if self.event is not None:
          self.event('canfdIndicatorRequestEnd', request=self.request_id, side=self.request_side,
                     now=now, started=self.request_started, first_sent=self.first_sent,
                     healthy=healthy, continuing=bool(continuing), opposite=bool(opposite), ready=self.ready,
                     source_stamp=record.get('stamp'), source_ok=record.get('ok'),
                     source_origin=record.get('indicator_origin'), tbt_phase=record.get('tbt_phase'),
                     bluetooth_flashes=self.bluetooth_tap.flashes if self.bluetooth_tap else None,
                     bluetooth_lane_started=self.bluetooth_tap.lane_started if self.bluetooth_tap else False,
                     bluetooth_lane_finished=self.bluetooth_tap.lane_finished if self.bluetooth_tap else False)
        self.request_id, self.request_side, self.accepted_id = None, 0, None
        self.parking_session = None
        self.bluetooth_tap = None
    if valid_request and ident not in self.seen:
      # Consume rejected/expired requests too. Recovery requires a new policy edge.
      self.seen.append(ident)
      if healthy and self.request_id is None and fresh(candidate.get('time'), now, .4) and not (cs.leftBlinker or cs.rightBlinker):
        self.request_id, self.request_side = ident, side
        self.request_started, self.tap_until = now, now + 1.6
        self.tbt_lane_id = (ident if side == 4 and isinstance(hold, dict) and hold.get('source') == 'lane' and
                            record.get('tbt_lane_request') == ident else None)
        self.first_sent = None
        self.tapping = not isinstance(hold, dict)
        device = candidate.get('device')
        devices = record.get('devices', [])
        if self.ioniq5_ne and self.navigation_turn(now):
          self.parking_session = ParkingSession()
        elif (self.ioniq5_ne and isinstance(device, str) and MAC.fullmatch(device) and self.remote_live(device) and
              (self.tapping or cs.standstill)):
          # A verified NE remote request owns only the lamp. Do not grant the
          # general Bluetooth lane-change permission for this indication.
          self.parking_session = ParkingSession(remote_device=device)
        elif (self.tapping and isinstance(device, str) and isinstance(devices, list) and device in devices and
              not (self.ioniq5_ne and record.get('remote_tap_id') is not None)):
          self.bluetooth_lane_id, self.bluetooth_lane_device = ident, device
          self.bluetooth_tap = BluetoothTap(now, side - 2, device, model)
    return self.request_side if healthy else 0

  def remote_live(self, device):
    devices = self.record.get('devices')
    if not isinstance(devices, list) or device not in devices or self.record.get('tbt_lane_request') is not None:
      return False
    hold = self.record.get('hold')
    if self.tapping:
      return hold is None and self.record.get('remote_tap_id') == self.request_id
    return (isinstance(hold, dict) and hold.get('device') == device and hold.get('id') == self.request_id and
            hold.get('source') == self.record.get('indicator_origin') == 'bluetooth' and
            hold.get('direction') == ('left' if self.request_side == 3 else 'right'))

  def navigation_turn(self, now):
    # Only the active TurnJourney is an indication for a guided corner.
    # Lane preparation, voice, observed turns and remote taps have separate ownership.
    hold = self.record.get('hold')
    return (self.ready and not self.tapping and self.record.get('ok') is True and fresh(self.record.get('stamp'), now, .2) and
            isinstance(hold, dict) and hold.get('id') == self.request_id and hold.get('source') == 'turn' and
            hold.get('direction') == ('left' if self.request_side == 3 else 'right') and
            self.record.get('indicator_origin') == 'turn' and self.record.get('turn_phase') in ('approach', 'turning') and
            self.record.get('tbt_lane_request') is None)

  def recovery_session(self, now):
    session = self.parking_session
    if session is None or session.invalid:
      return session
    # Require uninterrupted, neutral stock traffic throughout the handoff.
    if session.remote_device is not None:
      live = (self.ready and self.record.get('ok') is True and fresh(self.record.get('stamp'), now, .2) and
              self.remote_live(session.remote_device) and (not self.tapping or now < self.tap_until))
    else:
      live = self.navigation_turn(now)
    if (not live or not self.contract.stock_ready(now) or self.contract.stock_direction != 0 or
        any(now - s.stamp >= .05 for s in self.contract.stock.values())):
      session.invalid = True
    elif session.restored and not session.stock_resumed:
      session.stock_resumed = all(s.stamp > session.restored / 1e9 for s in self.contract.stock.values())
    return session

  def bluetooth_lane_live(self, now):
    devices = self.record.get('devices', [])
    return (self.ready and self.tapping and self.bluetooth_tap is not None and self.bluetooth_tap.permission(now) and
            self.bluetooth_lane_id is not None and
            self.request_id == self.bluetooth_lane_id and isinstance(devices, list) and self.bluetooth_lane_device in devices and
            self.record.get('hold') is None and self.record.get('ok') is True and fresh(self.record.get('stamp'), now, .2))

  def feedback(self, cs, now, frames):
    """Acknowledge submitted SPAS frames; the common source separately observes the lamps."""
    sent = self.request_id is not None and any(
      address == 0x16A and len(data) == 32 and (data[16] >> 5) & 7 == self.request_side
      for address, data, _ in frames)
    if sent:
      if self.first_sent is None:
        self.first_sent = now
        if self.tapping:
          self.tap_until = now + 1.
      if self.bluetooth_tap is not None:
        self.bluetooth_tap.sent(now)
      self.accepted_id = self.request_id
      self.last_sent = now
    elif not fresh(self.last_sent, now, .2):
      self.accepted_id = None
    if self.worker is not None and now >= self.feedback_at:
      driver = cs.blinkerLever or self.driver_direction not in (None, 0) or now - self.driver_pressed_at < .2
      state = 'driver_override' if driver else 'ready' if self.ready else 'waiting'
      self.worker.send({'stamp': now, 'state': state, 'available': self.ready,
                        'accepted_id': self.accepted_id if self.ready else None,
                        'first_sent': self.first_sent if self.ready and self.accepted_id else None})
      self.feedback_at = now + .05

  def isolate(self, frames, model, now):
    if not self.configured:
      return frames
    directions = {data[16] >> 5 for addr, data, _ in frames if addr == 0x16A and len(data) == 32}
    direction = 1 if 3 in directions else 2 if 4 in directions else 0
    if not direction:
      return frames
    if self.owner.held:
      try:
        if direction != self.direction or now - self.last_journal >= .1:
          previous = read_json(RUNTIME/'boundary-indicator.json', {})
          previous = previous if isinstance(previous, dict) else {}
          mask = previous.get('mask', 0)
          if type(mask) is not int or mask not in (1, 2, 3) or not 0 <= now - previous.get('time', -100.) < 20:
            mask = 0
          journal = {'time':now, 'direction':direction, 'mask':mask | direction}
          hold = self.record.get('hold') or {}
          tbt = (direction == 2 and self.ready and self.tbt_lane_id is not None and
                 self.request_id == self.tbt_lane_id == self.record.get('tbt_lane_request') == hold.get('id') and
                 hold.get('source') == 'lane' and hold.get('direction') == 'right' and self.record.get('ok') is True and
                 fresh(self.record.get('stamp'), now, .2))
          # Never repurpose another indication's mask. Our own acknowledgement
          # may renew the same request; the mask itself is always retained.
          if tbt and model is not None and (model.meta.indicatorIsolationMask == 0 or lane_request(previous, now) == self.tbt_lane_id):
            journal['tbt_lane_request'] = self.tbt_lane_id
          if self.bluetooth_lane_live(now) and direction + 2 == self.request_side:
            journal['bluetooth_lane_request'] = self.bluetooth_lane_id
          atomic_json(RUNTIME/'boundary-indicator.json', journal)
          self.direction, self.last_journal = direction, now
        if model is not None and model.meta.indicatorIsolationMask & direction:
          return frames
      except (OSError, TypeError, ValueError):
        pass
    # Wait for modeld to acknowledge ownership before physical lamp feedback can arrive.
    return [frame for frame in frames if frame[0] not in (0x165, 0x16A)]
