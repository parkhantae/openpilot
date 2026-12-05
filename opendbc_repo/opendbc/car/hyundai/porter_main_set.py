"""Driver-authorized bounded SET pulses; no remembered-speed RES requests."""
import math
import os
import time

from opendbc.car.hyundai.porter import PORTER_BUTTON_MIN_PRESS_INTERVAL_S


# CLU11 normally arrives every 20 ms. Preserve transport headroom rather than
# holding its counter for another 10 ms control tick before automatic SET.
PORTER_SET_MAX_SAMPLE_AGE_S = .008


def porter_can_clock_nanos(replay_now_nanos):
  # C++ CAN envelopes use CLOCK_BOOTTIME. CI.apply's live now_nanos instead
  # uses MONOTONIC: never mix them after suspend, or change steering's clock.
  if "REPLAY" in os.environ:
    return replay_now_nanos
  clock = getattr(time, "CLOCK_BOOTTIME", None)
  return time.monotonic_ns() if clock is None else time.clock_gettime_ns(clock)


class PorterMainSet:
  def __init__(self, initial_main=False, allow_startup_gas=False, two_press=False, single_press=False, long_press=False,
               minimum_pedal_hold_s=.1):
    # Keep legacy protocol fixtures compatible; the live Porter controller
    # explicitly selects the shared one-second pedal intent policy.
    if not math.isfinite(minimum_pedal_hold_s) or minimum_pedal_hold_s < .1:
      raise ValueError('Invalid pedal hold duration')
    self.minimum_pedal_hold_s = minimum_pedal_hold_s
    self.main = bool(initial_main)
    self.main_known = False
    self.previous_main = False
    self.previous_stock = False
    self.armed = False
    self.last_time = None
    self.last_press_time = None
    self.last_key = None
    self.sample_key = None
    self.sample_seen = 0.
    self.sample_age_s = 0.
    self.late_samples = 0
    self.since = None
    self.pressing = False
    self.pedal_started = False
    self.started = 0.
    self.frames = 0
    self.press_slots = 0
    self.next_request = 0.
    self.unknown_retry_at = 0.
    self.attempts = 0
    self.retry_wait = 1.
    self.pending_release = False
    self.previous_gas = False
    self.gas_release_since = None
    self.settling_release_deadline = None
    self.main_since = None
    self.raw_previous_gas = False
    self.rearm_gas_since = None
    self.rearm_release_since = None
    self.sent_key = None
    self.awaiting_stock = False
    self.requests = 0
    self.acks = 0
    self.timeouts = 0
    self.response = "idle"
    self.response_reason = "idle"
    self.allow_startup_gas = allow_startup_gas
    self.startup_released = False
    self.startup_gas_since = None
    self.startup_valid_since = None
    self.startup_grant = False
    self.startup_grant_since = None
    self.two_press = two_press
    # Versioned profiles can schedule a single press. Keep their pedal,
    # freshness and timing guards without scheduling a second press.
    self.single_press = single_press
    self.long_press = bool(long_press and single_press and two_press)
    self.pair_remaining = 0
    self.pair_deadline = None
    self.pair_index = 0
    self.pair_gas_since = None
    self.response_started = 0.

  def update(self, now, key, *, main_pressed, manual_button, blocked, request, stock_enabled, configured,
             gas_pressed=False, pedal_only=False, release_eligible=True, sample_age_s=None, tx_now_s=None):
    # The versioned short-pulse policy always needs a fresh pedal cue, including
    # while lateral control is active. Legacy profiles/tests retain their path.
    held_pedal_required = self.two_press or self.minimum_pedal_hold_s >= 1.
    pedal_only = pedal_only or held_pedal_required
    if key is not None and key != self.sample_key:
      self.sample_key = key
      self.sample_seen = now
    fresh = key is not None and key != self.last_key
    # MAIN/driver observations must still be processed even when a CLU11
    # sample is too old to authorize SET. Consume a late sample once, wait for
    # a new one, and never extend the pedal cue or pulse deadline to compensate.
    self.sample_age_s = now - self.sample_seen if sample_age_s is None else sample_age_s
    set_fresh = fresh and (not self.two_press or
                          (math.isfinite(self.sample_age_s) and
                           0 <= self.sample_age_s <= PORTER_SET_MAX_SAMPLE_AGE_S + 1e-9))
    if fresh and not set_fresh:
      self.late_samples += 1
    if fresh:
      self.last_key = key
    clock_ok = math.isfinite(now) and (self.last_time is None or 0 <= now - self.last_time <= .1 + 1e-9)
    self.last_time = now
    if not clock_ok:
      self.armed = False
    if not configured:
      # Disabling automatic SET revokes permission, not the vehicle's MAIN
      # state. Erasing MAIN here also inverts subsequent physical MAIN edges
      # and leaves a known-OFF latch after the option is enabled again.
      self.armed = False
    tx_fresh = key is not None and key != self.sent_key
    press_clock = now if tx_now_s is None else tx_now_s
    press_ready = (not self.long_press or
                   (math.isfinite(press_clock) and
                    (self.last_press_time is None or
                     press_clock - self.last_press_time >= PORTER_BUTTON_MIN_PRESS_INTERVAL_S - 1e-9)))

    def send(button):
      self.sent_key = key
      if button == 2:
        self.last_press_time = press_clock
      # A missing response does not reveal whether Panda accepted the pulse.
      # Cover its maximum three-second wait from the last possible SET/release,
      # rather than guessing native attempt phase from intended requests.
      self.unknown_retry_at = now + 3.
      if self.response in ("no_response", "interrupted"):
        self.next_request = max(self.next_request, self.unknown_retry_at)
      if self.two_press and button == 0:
        self.next_request = max(self.next_request, now + .08 if self.pair_remaining else self.unknown_retry_at)
      return button

    stock_rising = stock_enabled and not self.previous_stock
    self.previous_stock = stock_enabled
    observation_started = self.response_started if self.two_press else self.started
    # Actuation already stops on these conditions below. Revoke the pending
    # response observation as well, before processing a timeout or stock ON.
    # Otherwise a cancelled pair is reported as ECU non-response, or an ON
    # after lost authorization is credited to that cancelled request.
    interruption = (
      "main_button" if main_pressed else
      "driver_button" if manual_button else
      "input_blocked" if blocked else
      "gas_override" if gas_pressed else
      "option_off" if not configured else
      "clock_gap" if not clock_ok else
      "release_ineligible" if self.two_press and not release_eligible else
      "request_withdrawn" if self.two_press and not request and not stock_enabled else None)
    if self.awaiting_stock and interruption is not None:
      self.awaiting_stock = False
      self.response = "interrupted"
      self.response_reason = interruption
      self.next_request = max(self.next_request, self.unknown_retry_at)
    if self.awaiting_stock and clock_ok and now - observation_started > .5 + 1e-9:
      self.awaiting_stock = False
      self.timeouts += 1
      self.response = "no_response"
      self.response_reason = "ack_deadline"
      self.next_request = max(self.next_request, self.unknown_retry_at)
    if stock_rising:
      if (self.awaiting_stock and clock_ok and configured and now - observation_started <= .5 + 1e-9 and
          not manual_button and not main_pressed and not blocked and not gas_pressed):
        self.acks += 1
        self.response = "engaged"
        self.response_reason = "stock_on"
      elif self.awaiting_stock:
        self.response = "interrupted"
        self.response_reason = "stock_on_interrupted"
        self.next_request = max(self.next_request, self.unknown_retry_at)
      self.awaiting_stock = False
    if configured and stock_rising and not main_pressed:
      # Stock engagement proves MAIN is on, but never restores revoked permission.
      self.main = True
      self.main_known = True
      if self.main_since is None:
        self.main_since = now
    if fresh:
      if main_pressed and not self.previous_main:
        self.main_known = True
        self.main = not self.main
        self.armed = self.main and configured
        self.main_since = now if self.main else None
      self.previous_main = main_pressed
      if manual_button == 4:
        self.armed = False
    if blocked:
      self.armed = False
    startup_ready = (self.allow_startup_gas and configured and self.main and not self.main_known and clock_ok and
                     not blocked and not main_pressed and not manual_button and not stock_enabled)
    if not startup_ready:
      self.startup_released = self.startup_grant = False
      self.startup_gas_since = self.startup_valid_since = None
    else:
      if self.startup_valid_since is None:
        self.startup_valid_since = now
      if not gas_pressed:
        self.startup_released = True
      if gas_pressed and not self.raw_previous_gas and self.startup_released:
        self.startup_gas_since = now
      elif not gas_pressed and self.raw_previous_gas:
        if (self.startup_gas_since is not None and now - self.startup_gas_since >= self.minimum_pedal_hold_s - 1e-9 and
            now - self.startup_valid_since >= .5 - 1e-9 and request):
          # A fresh driver pedal cycle grants one bounded trial, NOT knowledge
          # of OEM MAIN state. Only actual stock ON may synchronize that state.
          self.startup_grant = True
          self.startup_grant_since = now
          self.previous_gas = True
          self.main_since = self.startup_valid_since
        self.startup_gas_since = None
      if gas_pressed or not request:
        self.startup_grant = False
      if (self.startup_grant and not self.pressing and self.startup_grant_since is not None and
          now - self.startup_grant_since > .1 + 1e-9):
        self.startup_grant = False
    rearm_ready = (configured and self.main and self.main_known and clock_ok and not blocked and not main_pressed and
                   not manual_button and not stock_enabled)
    if not rearm_ready or self.armed:
      self.rearm_gas_since = None
      self.rearm_release_since = None
    else:
      if gas_pressed:
        self.rearm_release_since = None
        if not self.raw_previous_gas:
          self.rearm_gas_since = now
      elif not gas_pressed and self.raw_previous_gas:
        if self.rearm_gas_since is not None and now - self.rearm_gas_since >= self.minimum_pedal_hold_s - 1e-9 and release_eligible:
          self.rearm_release_since = now
        self.rearm_gas_since = None
      if self.rearm_release_since is not None:
        if not release_eligible or now - self.rearm_release_since > .1 + 1e-9:
          self.rearm_release_since = None
        elif request:
          # A brief lead/plan block at release must not erase a fresh driver
          # cycle after brake/CANCEL. Rearm only with a currently valid request,
          # and keep the original release time so recovery cannot renew the cue.
          self.armed = True
          self.gas_release_since = self.rearm_release_since
          self.rearm_release_since = None
    self.raw_previous_gas = gas_pressed
    eligible = (self.armed or self.startup_grant) and configured and clock_ok and not blocked and not main_pressed and not manual_button
    pair_continuing = self.two_press and not self.single_press and (self.pressing or self.pair_remaining > 0)
    qualified_pair_release = False
    if held_pedal_required:
      if not eligible or stock_enabled:
        self.pair_gas_since = None
      elif gas_pressed:
        if not self.previous_gas:
          self.pair_gas_since = now
      elif self.previous_gas:
        qualified_pair_release = (release_eligible and
                                  ((self.pair_gas_since is not None and
                                    now - self.pair_gas_since >= self.minimum_pedal_hold_s - 1e-9) or
                                   (not self.two_press and self.startup_grant and self.startup_grant_since == now)))
        self.pair_gas_since = None
    if self.two_press and (not eligible or gas_pressed or not request or
                           not release_eligible or key is None or
                           (self.pair_deadline is not None and now > self.pair_deadline + 1e-9)):
      # A second press is a bounded continuation of this release, never a cue
      # retained through a new pedal, driver override, target loss or RX gap.
      if self.pair_remaining or self.pressing:
        self.next_request = max(self.next_request, self.unknown_retry_at)
      self.pair_remaining = 0
      self.pair_deadline = None
    if eligible and not stock_enabled and self.previous_gas and not gas_pressed:
      self.gas_release_since = now if not held_pedal_required or qualified_pair_release else None
      self.settling_release_deadline = None
      if (self.long_press and self.main_known and self.gas_release_since is not None and request and
          self.main_since is not None and now < self.main_since + .5 and now >= self.next_request - 1e-9):
        # MAIN can be enabled while the driver is already on the pedal. Keep
        # that qualifying release only through MAIN settling and one fresh-RX
        # window, never through a request/override loss or a retry quiet period.
        self.settling_release_deadline = min(now + .5, self.main_since + .6)
    self.previous_gas = gas_pressed if eligible and not stock_enabled else False
    if not eligible or stock_enabled or gas_pressed or (self.two_press and not release_eligible):
      # A below-floor/invalid release cannot become an engagement cue merely
      # because speed or another vehicle condition recovers on the next tick.
      self.gas_release_since = None
    elif not request and self.gas_release_since is not None and now - self.gas_release_since > .1 + 1e-9:
      # A brief lead/plan transition may straddle pedal release. Keep only a
      # 100ms observation window; never turn it into a delayed engagement queue.
      self.gas_release_since = None
    if (pedal_only and self.gas_release_since is not None and
        now > (self.settling_release_deadline if self.settling_release_deadline is not None else
               self.gas_release_since + .1) + 1e-9):
      # Inactive controls must not queue a later engagement behind retry limits.
      self.gas_release_since = None
    if self.settling_release_deadline is not None and not request:
      self.gas_release_since = None
    if self.gas_release_since is None:
      self.settling_release_deadline = None
    if (not eligible or (stock_enabled and not pair_continuing) or not request or gas_pressed or
        (self.two_press and not release_eligible) or
        (pedal_only and self.pressing and not self.pedal_started)):
      self.since = None
      if self.pressing:
        self.pending_release = True
        self.startup_grant = False
      self.pressing = False
      if stock_enabled:
        self.attempts = 0
      if tx_fresh and self.pending_release and not main_pressed and not manual_button:
        self.pending_release = False
        return send(0)
      return None
    if self.pending_release:
      if tx_fresh:
        self.pending_release = False
        return send(0)
      return None
    if self.pressing:
      if (now - self.started >= (.06 if self.two_press and not self.long_press else .12) - 1e-9 or
          self.press_slots >= (3 if self.two_press and not self.long_press else 6)):
        self.pressing = False
        self.startup_grant = False
        self.pending_release = True
        self.next_request = now + (.08 if self.two_press and self.pair_remaining else self.retry_wait)
        if tx_fresh:
          self.pending_release = False
          return send(0)
      elif set_fresh and tx_fresh:
        # Only the newly received, timely sample may carry another SET frame.
        # An early sample still consumes its slot; do not make up skipped
        # positive frames at a later release opportunity.
        self.press_slots += 1
        if press_ready:
          self.frames += 1
          return send(2)
      return None
    if pedal_only:
      self.since = None
    elif self.since is None:
      self.since = now
    # Gas release is the driver's immediate SET cue. Do not add a 100ms
    # confirmation dwell once all request/override guards are already valid.
    # Native MAIN settling, retry quiet periods and fresh-sample timing remain.
    release_ready = (self.gas_release_since is not None and self.main_since is not None and
                     now - self.main_since >= .5 - 1e-9)
    pair_ready = (self.two_press and self.main_known and self.pair_remaining > 0 and
                  self.pair_deadline is not None and now <= self.pair_deadline - .06 + 1e-9)
    start_ready = release_ready or pair_ready or (not pedal_only and now - self.since >= .5 - 1e-9)
    if now + (1e-9 if self.two_press else 0.) >= self.next_request and start_ready:
      # A pedal release or retry deadline between RX updates must wait for
      # the next sample, rather than sending its predecessor late. Normal
      # engaged speed matching keeps its independent timing policy.
      if not set_fresh or not tx_fresh or not press_ready:
        return None
      second_press = pair_ready and not release_ready
      self.pedal_started = release_ready or second_press
      if not second_press:
        self.response_started = now
      if self.two_press:
        self.pair_index = 2 if second_press else 1
        self.pair_remaining = int(not self.single_press and not second_press and self.main_known)
        # New versioned Panda profile: two <=60ms/3-frame presses separated by
        # an explicit release and 80ms gap, at most six SET frames in 240ms.
        self.pair_deadline = now + .24 if self.pair_remaining else None
      self.awaiting_stock = not stock_enabled
      self.requests += 1
      self.response = "engaged" if stock_enabled else "pending"
      self.response_reason = "stock_on" if stock_enabled else "awaiting_stock"
      self.gas_release_since = None
      self.settling_release_deadline = None
      self.pressing = True
      self.started = now
      self.frames = 1
      self.press_slots = 1
      self.attempts += 1
      self.retry_wait = 3. if self.attempts >= 3 else 1.
      if self.attempts >= 3:
        self.attempts = 0
      # Reserve the retry quiet period at the first SET, including attempts
      # interrupted by a new pedal/target change before normal pulse completion.
      self.next_request = now + self.retry_wait
      return send(2)
    return None
