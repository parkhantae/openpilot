"""Porter EV metric conventional-cruise state, inferred from recorded OEM CAN.

No direct acceleration/brake actuation. Missing/faulted input disables cruise.
"""
import math

# Confirmed on the 2024 Porter II EV: the conventional-cruise ECU accepts
# SET- down to 30 km/h and does not expose a lower set speed. Button emulation
# cannot override that ECU limit.
PORTER_CRUISE_MIN_KPH = 30
PORTER_CRUISE_MAX_KPH = 160
PORTER_PEDAL_SET_MIN_HOLD_S = 1.0
PORTER_LEAD_REACTION_S = 8.0
PORTER_LEAD_HOLD_S = 0.6
PORTER_LEAD_OPENING_CONFIRM_S = 0.5
PORTER_BUTTON_ACCEL_CONFIRM_S = 0.5
# Leave room for normal ~19–20 ms RX jitter while rejecting bunched 10 ms
# dispatches. This is a host pacing bound, not an OEM timing spec.
PORTER_BUTTON_MIN_PRESS_INTERVAL_S = 0.015
PORTER_GAP_TIME_S = (1.0, 1.3, 1.6, 2.0)
PORTER_PLANNER_GAP_TIME_S = (1.1, 1.2, 1.4, 1.6)


def porter_conventional_cruise(CP):
  return (getattr(CP, "carFingerprint", None) == "HYUNDAI_PORTER_II_EV" and
          getattr(CP, "pcmCruise", False) and not getattr(CP, "openpilotLongitudinalControl", True))


def porter_gap_enabled(params):
  return hasattr(params, "get_bool") and params.get_bool("PorterGapUse")


def porter_base_gap_time_s(params, gap_level):
  """Select a validated base without copying common or legacy stored values."""
  index = min(4, max(1, int(gap_level or 2))) - 1
  dedicated = porter_gap_enabled(params)
  defaults = PORTER_GAP_TIME_S if dedicated else PORTER_PLANNER_GAP_TIME_S
  try:
    key = f"{'PorterGap' if dedicated else 'TFollowGap'}{index + 1}"
    if hasattr(params, "get") and params.get(key) is None:
      return defaults[index]
    value = params.get_int(key)
  except (KeyError, TypeError, ValueError):
    return defaults[index]
  return value * 0.01 if 40 <= value <= 300 else defaults[index]


def porter_gap_time_s(params, gap_level, planner_time_s=None):
  """Use the fresh planner's applied TF, or the selected mode's base."""
  if planner_time_s is not None and math.isfinite(planner_time_s) and .3 <= planner_time_s <= 30:
    return planner_time_s
  return porter_base_gap_time_s(params, gap_level)


def porter_lead_reaction_s(params):
  if porter_gap_enabled(params):
    try:
      value = params.get_int("PorterLeadReactionTime")
      if 40 <= value <= 80:
        return value * .1
    except (KeyError, TypeError, ValueError):
      pass
  return PORTER_LEAD_REACTION_S


def porter_steer_request_frames(configured_frames):
  # Hyundai's native safety requires 89 matching requests before another
  # nonzero-torque request-bit cut. A lower user setting resets safety's
  # torque history on rejection, so subsequent commands can remain blocked.
  return max(89, configured_frames)


def pcm_cruise_min_kph(CP):
  return PORTER_CRUISE_MIN_KPH if CP.brand == "hyundai" and CP.carFingerprint == "HYUNDAI_PORTER_II_EV" else 30


def porter_auto_set_speed_valid(CP, CS):
  """Versioned dashboard-speed eligibility with independent wheel plausibility."""
  if not any(c.safetyParam in (11265, 15361, 15489, 60417) for c in getattr(CP, "safetyConfigs", ())):
    return math.isfinite(CS.vEgo) and 30 <= CS.vEgo * 3.6 <= 160
  cluster = getattr(CS, "vEgoCluster", float("nan")) * 3.6
  wheels = getattr(CS, "wheelSpeeds", None)
  fl = getattr(wheels, "fl", float("nan")) * 3.6
  rr = getattr(wheels, "rr", float("nan")) * 3.6
  # Require both wheels to reach 30 km/h before current automatic SET, rather
  # than granting a low-speed attempt solely on a higher dashboard reading.
  # Older compatibility profiles retain their existing plausibility policy.
  wheel_min = PORTER_CRUISE_MIN_KPH if any(c.safetyParam in (15361, 15489) for c in CP.safetyConfigs) else 25
  return (all(math.isfinite(v) for v in (cluster, fl, rr)) and
          30 - 1e-5 <= cluster <= 160 + 1e-5 and wheel_min - 1e-5 <= fl <= 160 + 1e-5 and wheel_min - 1e-5 <= rr <= 160 + 1e-5 and
          ((fl >= 30 - 1e-5 and rr >= 30 - 1e-5) or
           (abs(cluster - fl) <= 5 + 1e-5 and abs(cluster - rr) <= 5 + 1e-5)))


def porter_navi_target_kph(planner_target_kph, navi_target_kph):
  """Apply the current navigation cap to the stock-cruise button target."""
  if not math.isfinite(planner_target_kph):
    return planner_target_kph
  if math.isfinite(navi_target_kph) and 0 < navi_target_kph <= 250:
    planner_target_kph = min(planner_target_kph, navi_target_kph)
  return max(PORTER_CRUISE_MIN_KPH, planner_target_kph)


def porter_plan_allows_recovery(plan, *, valid):
  """A fresh rising plan may release an old cap outside the projected gap."""
  if not valid or plan is None:
    return False
  speeds = getattr(plan, "speeds", ())
  if not len(speeds):
    return False
  acceleration, current = getattr(plan, "aTarget", None), getattr(plan, "vTargetNow", None)
  try:
    if not all(math.isfinite(v) for v in (acceleration, current)) or acceleration <= 0 or current < 0:
      return False
    previous = current
    for speed in speeds:
      if not math.isfinite(speed) or speed < previous - 1e-5:
        return False
      previous = speed
  except TypeError:
    return False
  return (getattr(plan, "shouldStop", True) is False and
          getattr(plan, "xState", None) in (0, 1, 2) and getattr(plan, "trafficState", None) in (0, 2))


def _porter_projected_gap_margin(ego_speed, lead_distance, lead_relative_speed, gap_level, gap_time_s, reaction_s):
  gap_index = min(len(PORTER_GAP_TIME_S), max(1, int(gap_level or 2))) - 1
  time_s = PORTER_GAP_TIME_S[gap_index]
  if gap_time_s is not None and math.isfinite(gap_time_s) and 0.0 <= gap_time_s <= 30.0:
    time_s = gap_time_s
  desired_distance = max(7.0, 5.0 + ego_speed * time_s)
  if not math.isfinite(reaction_s) or not 4 <= reaction_s <= PORTER_LEAD_REACTION_S:
    reaction_s = PORTER_LEAD_REACTION_S
  projected_distance = lead_distance + min(0.0, lead_relative_speed) * reaction_s
  return projected_distance - desired_distance


def porter_lead_target_kph(target_kph, ego_speed, lead_distance, lead_relative_speed, gap_level, *,
                           lead_visible=True, gap_time_s=None, reaction_s=PORTER_LEAD_REACTION_S, cluster_ratio=1.):
  """Lower the conventional-cruise button target before a closing lead reaches the selected gap."""
  if not math.isfinite(cluster_ratio) or not .5 <= cluster_ratio <= 1.5:
    return min(target_kph, PORTER_CRUISE_MIN_KPH)
  values = (target_kph, ego_speed, lead_distance, lead_relative_speed)
  if not lead_visible or not all(math.isfinite(v) for v in values) or ego_speed < 0 or lead_distance <= 0:
    return target_kph
  if lead_relative_speed > 0.2:
    return target_kph
  if _porter_projected_gap_margin(ego_speed, lead_distance, lead_relative_speed, gap_level, gap_time_s, reaction_s) >= 0:
    return target_kph

  lead_speed_kph = max(0.0, ego_speed + lead_relative_speed) * 3.6 / cluster_ratio
  return max(PORTER_CRUISE_MIN_KPH, min(target_kph, lead_speed_kph))


class PorterLeadTracker:
  """Keep brief radar dropouts from releasing a conventional-cruise lead cap."""
  def __init__(self, hold_seconds=PORTER_LEAD_HOLD_S):
    self.hold_seconds = hold_seconds
    self.stock_enabled = None
    self.adaptive_tracker = None
    self.last_seen = None
    self.last_update = None
    self.distance = 0.0
    self.relative_speed = 0.0
    self.closing = False
    self.opening_since = None
    self.decel_cap = None
    self.decel_cap_time = None
    self.recovery_ready = False

  def _reset_tracking(self):
    stock_enabled = self.stock_enabled
    self.__init__(self.hold_seconds)
    self.stock_enabled = stock_enabled

  def sync_driver_speed(self, speed_kph):
    """Rebase stale recovery memory only after a separately checked driver cue."""
    self.decel_cap = self.decel_cap_time = None
    if self.adaptive_tracker is not None:
      self.adaptive_tracker.last_target = speed_kph
      self.adaptive_tracker._reset_vision_confirmation()

  def holding_lead(self, now):
    tracker = self.adaptive_tracker if self.adaptive_tracker is not None else self
    return tracker.last_seen is not None and now - tracker.last_seen <= self.hold_seconds

  def observe_stock_cruise(self, enabled, *, valid):
    """Clear the preceding session only after valid stock OFF then ON."""
    if not valid:
      return
    previous = self.stock_enabled
    self.stock_enabled = bool(enabled)
    if enabled and previous is False:
      self._reset_tracking()

  def update(self, now, target_kph, stock_target_kph, ego_speed, lead_distance,
             lead_relative_speed, gap_level, *, lead_visible=True, gap_time_s=None,
             reaction_s=PORTER_LEAD_REACTION_S, recovery_allowed=True, adaptive=False,
             button_interval_s=.3, planner_accel_ready=False, cluster_ratio=1.,
             lead_radar=True, lead_sample_id=None):
    if not math.isfinite(cluster_ratio) or not .5 <= cluster_ratio <= 1.5:
      self.recovery_ready = False
      previous = self.decel_cap
      if self.adaptive_tracker is not None:
        self.adaptive_tracker.recovery_ready = False
        self.adaptive_tracker.clear_since = self.adaptive_tracker.open_road_since = None
        self.adaptive_tracker._reset_vision_confirmation()
        previous = self.adaptive_tracker.last_target
      limits = [v for v in (target_kph, stock_target_kph, previous) if v is not None and math.isfinite(v)]
      held = min(limits) if limits else PORTER_CRUISE_MIN_KPH
      if self.adaptive_tracker is not None:
        self.adaptive_tracker.last_target = held
      return held
    if adaptive:
      if self.adaptive_tracker is None:
        self._reset_tracking()
        self.adaptive_tracker = PorterAdaptiveLeadTracker(self.hold_seconds)
      result = self.adaptive_tracker.update(
        now, target_kph, stock_target_kph, ego_speed, lead_distance, lead_relative_speed, gap_level,
        lead_visible=lead_visible, gap_time_s=gap_time_s, reaction_s=reaction_s, recovery_allowed=recovery_allowed,
        button_interval_s=button_interval_s, planner_accel_ready=planner_accel_ready, cluster_ratio=cluster_ratio,
        lead_radar=lead_radar, lead_sample_id=lead_sample_id)
      self.recovery_ready = self.adaptive_tracker.recovery_ready
      return result
    if self.adaptive_tracker is not None:
      self._reset_tracking()
    self.recovery_ready = False
    if (self.last_update is not None and
        (not math.isfinite(now) or now < self.last_update or now - self.last_update > self.hold_seconds)):
      self.decel_cap = self.decel_cap_time = None
    finite_lead = (lead_visible and all(math.isfinite(v) for v in (now, lead_distance, lead_relative_speed)) and
                   lead_distance > 0)
    if finite_lead:
      self.last_seen = now
      self.last_update = now
      self.distance = lead_distance
      self.relative_speed = lead_relative_speed
      if lead_relative_speed > 0.2:
        self.opening_since = now if self.opening_since is None else self.opening_since
      else:
        self.opening_since = None
    elif (self.last_seen is not None and math.isfinite(now) and now >= self.last_seen and
          now - self.last_seen <= self.hold_seconds):
      # Project a closing lead forward while radar briefly loses it. Never
      # project an opening lead farther away during the hold.
      self.distance = max(0.1, self.distance + min(0.0, self.relative_speed) * (now - self.last_update))
      self.last_update = now
      self.opening_since = None
    else:
      self.last_seen = None
      self.last_update = None
      self.closing = False
      self.opening_since = None
      self.decel_cap = self.decel_cap_time = None
      # Explicit absence can clear a completed hold; malformed visible-lead
      # data must not be mistaken for an empty road.
      self.recovery_ready = recovery_allowed and not lead_visible and math.isfinite(ego_speed) and ego_speed >= 0
      return min(target_kph, stock_target_kph) if not self.recovery_ready and math.isfinite(stock_target_kph) else target_kph

    opening_confirmed = (self.opening_since is not None and
                         now - self.opening_since >= PORTER_LEAD_OPENING_CONFIRM_S)
    self.closing = not opening_confirmed
    # Vision relative speed can briefly cross zero while range is noisy. Keep
    # the existing cap until opening is confirmed or its hold expires. A
    # separate projected-gap check below releases the old stock-speed ceiling.
    effective_relative_speed = self.relative_speed if opening_confirmed else min(self.relative_speed, 0.2)
    lead_target_kph = porter_lead_target_kph(
      target_kph, ego_speed, self.distance, effective_relative_speed, gap_level, lead_visible=True,
      gap_time_s=gap_time_s, reaction_s=reaction_s, cluster_ratio=cluster_ratio)
    if opening_confirmed:
      self.decel_cap = self.decel_cap_time = None
    elif lead_target_kph < min(target_kph, stock_target_kph):
      self.decel_cap = lead_target_kph
      self.decel_cap_time = now
    if self.decel_cap_time is not None:
      # One noisy projection must not erase a deceleration target before the
      # next bounded button request. Only a real lead constraint refreshes
      # this timer; ordinary samples cannot prolong an old cap indefinitely.
      if 0 <= now - self.decel_cap_time <= self.hold_seconds:
        lead_target_kph = min(lead_target_kph, self.decel_cap)
      else:
        self.decel_cap = self.decel_cap_time = None
    target_kph = lead_target_kph
    gap_clear = (finite_lead and math.isfinite(ego_speed) and ego_speed >= 0 and
                 _porter_projected_gap_margin(ego_speed, self.distance, self.relative_speed,
                                              gap_level, gap_time_s, reaction_s) >= 0)
    self.recovery_ready = recovery_allowed and gap_clear and self.decel_cap is None
    if ((self.closing and not gap_clear) or not recovery_allowed) and math.isfinite(stock_target_kph):
      # RES can restore the Porter's memorized speed in one large jump. Do not
      # raise it inside the projected gap without confirmed opening. Outside
      # that gap, an expired lead cap must not pin a recovered planner target
      # to the old stock setting until vehicle speed falls all the way to it.
      target_kph = min(target_kph, stock_target_kph)
    return target_kph


class PorterAdaptiveLeadTracker:
  """Distance-error speed cap with bounded recovery; never commands acceleration."""
  # Target rise limit only, not a calibrated vehicle acceleration guarantee.
  RECOVERY_KPH_PER_S = 1.8
  CLEAR_ROAD_RECOVERY_KPH_PER_S = 3.0
  CLEAR_ROAD_CONFIRM_S = 1.0
  VISION_DECEL_CONFIRM_S = .15
  VISION_SAMPLE_MAX_AGE_S = .1

  def __init__(self, hold_seconds=PORTER_LEAD_HOLD_S):
    self.hold_seconds = hold_seconds
    self.last_time = None
    self.last_seen = None
    self.distance = self.relative = 0.
    self.last_target = None
    self.clear_since = None
    self.open_road_since = None
    self.recovery_ready = False
    self._reset_vision_confirmation()

  def _reset_vision_confirmation(self):
    self.vision_decel_since = None
    self.vision_decel_ceiling = None
    self.vision_decel_samples = 0
    self.vision_sample_id = None
    self.vision_sample_seen = None

  def _confirm_vision_cap(self, now, cap, target, stock, *, eligible, sample_id):
    # Only a distant, projected-clear vision lead with an independently rising
    # plan may defer a new reduction. Never raise the preceding target while
    # waiting, or accumulate confirmation from repeated copies of one sample.
    # Sub-step target motion cannot send SET-; do not interrupt normal recovery
    # for it. Clear pending as soon as a complete decrement is no longer needed.
    if (not eligible or self.last_target is None or cap > stock - 1. + 1e-5 or
        not isinstance(sample_id, int) or sample_id <= 0 or
        (self.vision_sample_id is not None and sample_id < self.vision_sample_id)):
      self._reset_vision_confirmation()
      return cap, False
    new_sample = sample_id != self.vision_sample_id
    if new_sample:
      self.vision_sample_id, self.vision_sample_seen = sample_id, now
    if now - self.vision_sample_seen > self.VISION_SAMPLE_MAX_AGE_S + 1e-9:
      self._reset_vision_confirmation()
      return cap, False
    ceiling = self.last_target if self.vision_decel_ceiling is None else self.vision_decel_ceiling
    if cap >= ceiling - 1e-5:
      self._reset_vision_confirmation()
      return cap, False
    if self.vision_decel_since is None:
      self.vision_decel_since, self.vision_decel_ceiling = now, ceiling
      self.vision_decel_samples = 1
    elif new_sample:
      self.vision_decel_samples += 1
    confirmed = (now - self.vision_decel_since >= self.VISION_DECEL_CONFIRM_S - 1e-9 and
                 self.vision_decel_samples >= 3)
    if confirmed:
      return cap, False
    return min(target, self.last_target, stock), True

  def update(self, now, target_kph, stock_target_kph, ego_speed, lead_distance,
             lead_relative_speed, gap_level, *, lead_visible=True, gap_time_s=None,
             reaction_s=PORTER_LEAD_REACTION_S, recovery_allowed=True, button_interval_s=.3, planner_accel_ready=False,
             cluster_ratio=1., lead_radar=True, lead_sample_id=None):
    self.recovery_ready = False
    valid = (all(math.isfinite(v) for v in (now, target_kph, stock_target_kph, ego_speed, cluster_ratio)) and
             ego_speed >= 0 and .5 <= cluster_ratio <= 1.5)
    dt = 0. if self.last_time is None else now - self.last_time
    clock_ok = valid and 0 <= dt <= .1 + 1e-9
    if not clock_ok:
      previous_target = self.last_target
      self.__init__(self.hold_seconds)
      if valid:
        self.last_time = now
        self.last_target = min(target_kph, stock_target_kph,
                               previous_target if previous_target is not None else stock_target_kph)
        return self.last_target
      return PORTER_CRUISE_MIN_KPH
    self.last_time = now
    spacing_valid = math.isfinite(button_interval_s) and button_interval_s >= .3
    recovery_allowed = recovery_allowed and spacing_valid
    spacing_s = button_interval_s if spacing_valid else .3
    fresh = (lead_visible and all(math.isfinite(v) for v in (lead_distance, lead_relative_speed)) and
             lead_distance > 0)
    if fresh:
      self.distance, self.relative, self.last_seen = lead_distance, lead_relative_speed, now
    held = (not fresh and self.last_seen is not None and 0 <= now - self.last_seen <= self.hold_seconds)
    if held:
      self.distance = max(.1, self.distance + min(0., self.relative) * dt)
    cap = target_kph
    clear = not lead_visible and not held
    confirm_vision = False
    if fresh or held:
      response_s = reaction_s if math.isfinite(reaction_s) and 4 <= reaction_s <= 8 else PORTER_LEAD_REACTION_S
      # Unlike the legacy threshold's immediate jump to lead speed, permit a
      # shrinking approach speed while outside the selected distance. At or
      # inside that distance the cap is at or below lead speed.
      margin = _porter_projected_gap_margin(ego_speed, self.distance, 0., gap_level, gap_time_s, response_s)
      lead_speed = max(0., ego_speed + self.relative)
      # Lowering an OEM setpoint is a sequence of one-km/h requests. Reserve
      # that configured request time before spending distance on approach.
      # OEM settings use dashboard km/h; distance, vEgo and vRel use physical
      # units. Convert the lead speed before counting one-km/h button steps.
      lead_cluster_kph = lead_speed * 3.6 / cluster_ratio
      steps = math.ceil(max(0., stock_target_kph - max(PORTER_CRUISE_MIN_KPH, lead_cluster_kph)) - 1e-9)
      approach_s = response_s + steps * spacing_s
      # Inside the requested distance, retain the existing stronger reduction;
      # a longer response estimate must never relax an already-close lead cap.
      distance_time_s = approach_s if margin > 0 else response_s
      cap = min(cap, max(PORTER_CRUISE_MIN_KPH, (lead_speed + margin / distance_time_s) * 3.6 / cluster_ratio))
      # Range reserve alone cannot undo deceleration. A fresh, fully rising
      # plan may release an old stock-speed ceiling outside the projected gap,
      # instead of repeatedly resetting recovery on vision relative-speed noise.
      clear = fresh and (self.relative >= -.2 or planner_accel_ready) and margin + min(0., self.relative) * approach_s >= 0
      # Keep the complete button-delivery reserve plus 5m clearance. Close or
      # rapidly closing leads bypass confirmation on the very next control tick.
      confirm_vision = (not lead_radar and fresh and recovery_allowed and planner_accel_ready and
                        self.distance >= max(40., 2. * (self.distance - margin)) and
                        margin + min(0., self.relative) * approach_s >= 5.)
    cap, vision_pending = self._confirm_vision_cap(
      now, cap, target_kph, stock_target_kph, eligible=confirm_vision, sample_id=lead_sample_id)
    if not recovery_allowed or not clear:
      self.clear_since = None
    elif self.clear_since is None:
      self.clear_since = now
    self.recovery_ready = (self.clear_since is not None and
                           now - self.clear_since >= PORTER_LEAD_OPENING_CONFIRM_S - 1e-9 and
                           not vision_pending)
    open_road = recovery_allowed and clear and (not lead_visible or (fresh and self.relative > .2))
    if not open_road:
      self.open_road_since = None
    elif self.open_road_since is None:
      self.open_road_since = now
    rise_kph_s = self.RECOVERY_KPH_PER_S
    if self.open_road_since is not None and now - self.open_road_since >= self.CLEAR_ROAD_CONFIRM_S - 1e-9:
      rise_kph_s = min(self.CLEAR_ROAD_RECOVERY_KPH_PER_S, 1. / spacing_s)
    if self.last_target is None:
      cap = min(cap, stock_target_kph)
    elif cap > self.last_target:
      # No recovery during dropouts, stale input or a transient gap crossing.
      # Lower planner/navigation targets pass through immediately.
      cap = min(cap, self.last_target + (rise_kph_s * dt if self.recovery_ready else 0.))
    if not recovery_allowed or not clear:
      cap = min(cap, stock_target_kph)
    self.last_target = cap
    return cap

def update_porter_state(ret, cp, main_enabled, is_metric):
  ret.cruiseState.nonAdaptive = True
  ret.cruiseState.enabled = False
  ret.cruiseState.available = False
  ret.cruiseState.speed = 0.0
  required = {"E_EMS11": 100_000_000, "TCS13": 100_000_000,
              "ELECT_GEAR": 100_000_000, "TCS15": 300_000_000}
  fresh = bool(cp.can_valid) and is_metric
  for name, max_age in required.items():
    timestamp = max(cp.ts_nanos.get(name, {}).values(), default=0)
    age = cp._last_update_nanos - timestamp
    fresh = fresh and timestamp > 0 and 0 <= age <= max_age
  if not fresh:
    ret.accFaulted = True
    return
  tcs = cp.vl["TCS13"]
  ret.brakePressed = tcs["DriverOverride"] == 2 or tcs["DriverBraking"] == 1
  ret.brakeHoldActive = cp.vl["TCS15"]["AVH_LAMP"] == 2
  ret.parkingBrake = bool(tcs["PBRAKE_ACT"])
  ret.brakeLights = bool(tcs["BrakeLight"] or ret.brakePressed)
  target = cp.vl["E_EMS11"]["Cruise_Limit_Target"]
  valid_target = math.isfinite(target) and (target == 0 or PORTER_CRUISE_MIN_KPH <= target <= PORTER_CRUISE_MAX_KPH)
  ret.accFaulted = tcs["ACCEnable"] != 0 or not valid_target
  if ret.accFaulted:
    return
  active = target > 0 and not (ret.brakePressed or ret.brakeHoldActive or ret.parkingBrake)
  ret.cruiseState.available = bool(main_enabled or active)
  ret.cruiseState.enabled = active
  ret.cruiseState.speed = target / 3.6 if active else 0.0


def supports_porter_button_cruise(CP):
  return (CP.brand == "hyundai" and CP.carFingerprint == "HYUNDAI_PORTER_II_EV" and
          CP.pcmCruise and not CP.openpilotLongitudinalControl and
          any(str(config.safetyModel) == "hyundai" and
              config.safetyParam in (1025, 9217, 11265, 15361, 15489, 25601, 58369, 60417) for config in CP.safetyConfigs))


class PorterCruiseButtons:
  """One bounded press/release, then wait for fresh OEM set-speed feedback.

  None means no frame; 0 is an explicit release. Missing acknowledgements use
  bounded retry groups separated by a quiet period. The timing follows observed
  short OEM presses, not a vehicle acceptance claim.
  """
  def __init__(self):
    self.phase = "idle"
    self.status = "inactive"
    self.last_frame = None
    self.sample_frame = None
    self.sample_seen = 0.0
    self.retry_sample_delay = 0.0
    self.preferred_sample_delay = 0.0
    self.request_sample_delay = 0.0
    self.slot_wait_since = None
    self.last_time = None
    self.last_press_time = None
    self.next_request = 0.0
    self.direction = 0
    self.baseline = 0
    self.started = 0.0
    self.hold = 0.06
    self.press_count = 0
    self.press_slots = 0
    self.press_limit = 3
    self.release_count = 0
    self.pending_release = False
    self.acknowledged = False
    self.fault = False
    self.cancel_seen = False
    self.confirm_acceleration = False
    self.accel_since = None
    self.requests = 0
    self.acks = 0
    self.timeouts = 0
    self.consecutive_timeouts = 0
    self.max_consecutive_timeouts = 3
    self.retry_attempts = 0
    self.retry_exhausted = False
    self.ack_timeout = 0.5
    self.retry_backoff = 3.0
    self.recovery_due = None
    self.recovery_due_tx = None
    self.recovery_used = False
    self.recovery_inflight = False
    self.decel_only = False
    self.decel_timeouts = 0

  @property
  def unavailable(self):
    return self.retry_exhausted or self.fault or self.decel_only

  def _discard_recovery(self):
    self.recovery_due = None
    self.recovery_due_tx = None
    if self.recovery_inflight:
      self.retry_exhausted = True
      self.recovery_inflight = False

  def _interrupt(self, fresh):
    # A repeated/missing CLU11 sample cannot carry a new release frame. Keep
    # that obligation after aborting the pulse, including a release transition
    # that has not transmitted its first zero yet.
    self.pending_release |= self.phase == "press" or (self.phase == "release" and self.release_count == 0)
    self.phase = "idle"
    if self.pending_release and fresh:
      self.pending_release = False
      return 0
    return None

  def update(self, now, target, current, frame_key, *, enabled, blocked=False,
             manual=False, cancel=False, press_seconds=0.08, gap_seconds=0.3, acceleration_ready=False,
             tx_now_s=None, retry_limit=None, decel_recovery=False, stock_enabled=None):
    # The extra attempt is a once-per-stock-session token. A transient control
    # inhibit or manual button must not silently replenish it.
    if not (enabled if stock_enabled is None else stock_enabled):
      self.recovery_used = self.decel_only = False
      self._discard_recovery()
    if frame_key != self.sample_frame:
      self.sample_frame = frame_key
      self.sample_seen = now
    fresh = frame_key is not None and frame_key != self.last_frame
    # Each unacknowledged request tries the other RX-relative timing slot.
    # Consume the sample when its delayed slot is reached, so a repeated RX
    # sample can carry one delayed transmission, never a duplicate transmission.
    bypass_delay = (manual or cancel or blocked or not enabled or self.pending_release or
                    frame_key is None or not math.isfinite(now))
    if self.retry_sample_delay and not bypass_delay:
      if fresh and now - self.sample_seen < self.retry_sample_delay - 1e-9:
        self.slot_wait_since = now if self.slot_wait_since is None else self.slot_wait_since
        if now - self.slot_wait_since >= 0.1 - 1e-9:
          # If RX/scheduling never exposes the delayed slot, return to normal
          # timing rather than silently starving all future button requests.
          self.retry_sample_delay = 0.0
          self.slot_wait_since = None
        else:
          fresh = False
      elif fresh:
        self.slot_wait_since = None
    else:
      self.slot_wait_since = None
    if fresh:
      self.last_frame = frame_key
    if not math.isfinite(now) or (self.last_time is not None and now < self.last_time):
      self._discard_recovery()
      self.fault = True
      self.status = "clock_fault"
      if manual:
        self.phase = "idle"
        self.pending_release = False
        return None
      return self._interrupt(fresh)
    if self.last_time is not None and now - self.last_time > 0.1 + 1e-9:
      # A gap without observations is not continuous target confirmation.
      self.accel_since = None
      self._discard_recovery()
    self.last_time = now
    if manual:
      self._discard_recovery()
      self.decel_only = False
      self.decel_timeouts = 0
      self.retry_sample_delay = self.preferred_sample_delay
      self.confirm_acceleration = False
      self.accel_since = None
      self.phase = "idle"
      self.pending_release = False
      self.fault = False
      self.consecutive_timeouts = 0
      self.retry_attempts = 0
      self.retry_exhausted = False
      self.cancel_seen = False
      self.next_request = now + 0.3
      self.status = "manual"
      return None
    if cancel:
      self._discard_recovery()
      self.accel_since = None
      self._interrupt(False)
      self.status = "cancel"
      if fresh and not self.cancel_seen:
        self.cancel_seen = True
        self.pending_release = False
        return 4
      return None
    self.cancel_seen = False
    if not enabled:
      self._discard_recovery()
      self.decel_timeouts = 0
      self.retry_sample_delay = self.preferred_sample_delay
      self.confirm_acceleration = False
      self.accel_since = None
      self.fault = False
      self.consecutive_timeouts = 0
      self.retry_attempts = 0
      if not self.decel_only:
        self.retry_exhausted = False
      self.next_request = now + 0.3
      self.status = "inactive"
      return self._interrupt(fresh)
    finite = all(math.isfinite(v) for v in (target, current, press_seconds, gap_seconds))
    requested_target = target
    if finite:
      target, current = int(target + 0.5), int(current + 0.5)
    valid = (finite and
             PORTER_CRUISE_MIN_KPH <= target <= PORTER_CRUISE_MAX_KPH and
             PORTER_CRUISE_MIN_KPH <= current <= PORTER_CRUISE_MAX_KPH and
             press_seconds > 0 and gap_seconds >= 0)
    if blocked or not valid or frame_key is None:
      self._discard_recovery()
      self.accel_since = None
      self.next_request = now + 0.3
      self.status = "blocked" if valid else "invalid_input"
      return self._interrupt(fresh)
    recovery_response = self.recovery_inflight and self.direction < 0 and current < self.baseline
    if not decel_recovery or (requested_target - current > -1.0 + 1e-5 and not recovery_response):
      was_recovery = self.recovery_inflight
      self._discard_recovery()
      if was_recovery:
        self.status = "retry_exhausted"
        return self._interrupt(fresh)
    if self.confirm_acceleration:
      # After SET-, require a continuously higher target before reversing to
      # RES+. Short planner/lead fluctuations must not undo the reduction.
      # This timer runs during the normal release/ack gap, not after it.
      if requested_target - current >= 1.0 - 1e-5:
        if self.accel_since is None:
          self.accel_since = now
      else:
        self.accel_since = None
    if self.pending_release:
      # Finish the aborted pulse before starting another one, even if the
      # inhibit cleared during a long RX gap. Give the ECU a quiet interval.
      self.next_request = now + max(0.3, gap_seconds)
      self.status = "release"
      return self._interrupt(fresh)
    if self.fault:
      self.status = "fault"
      return None
    if self.retry_exhausted:
      if self.recovery_due is None or now > self.recovery_due + .2:
        self.recovery_due = None
        self.recovery_due_tx = None
        self.status = "retry_exhausted"
        return None
      recovery_clock = now if tx_now_s is None else tx_now_s
      if not math.isfinite(recovery_clock):
        self._discard_recovery()
        self.status = "retry_exhausted"
        return None
      self.status = "recovery_wait"
      if now < self.recovery_due or recovery_clock < self.recovery_due_tx or not fresh:
        return None
      self.recovery_due = None
      self.recovery_due_tx = None
      self.recovery_used = self.recovery_inflight = self.decel_only = True
      self.retry_exhausted = False
      self.phase = "idle"
      self.next_request = now
    if self.decel_only and (not decel_recovery or requested_target - current > -1.0 + 1e-5) and not recovery_response:
      self.status = "decel_only"
      return self._interrupt(fresh)
    if self.phase != "idle":
      change = current - self.baseline
      if change and change * self.direction < 0:
        self.fault = True
        self.status = "wrong_direction"
        return self._interrupt(fresh)
      if change * self.direction > 0:
        if not self.acknowledged:
          self.acks += 1
          self.consecutive_timeouts = 0
          self.retry_attempts = 0
          self.retry_exhausted = False
          self.recovery_inflight = False
          self.decel_timeouts = 0
          # Remember only a positively acknowledged request in this controller
          # session. Manual/disabled paths cannot learn from physical buttons.
          # Attribute a late ACK to the slot used to start this request, even
          # if scheduling fallback changed the current slot while releasing.
          self.preferred_sample_delay = self.request_sample_delay
        self.acknowledged = True
      if now - self.started >= self.ack_timeout and not self.acknowledged:
        self.timeouts += 1
        self.consecutive_timeouts += 1
        self.decel_timeouts = self.decel_timeouts + 1 if self.direction < 0 else 0
        if retry_limit is not None:
          # A fresh unanswered speed request consumes one bounded attempt.
          # Preserve the existing release obligation and all OEM safety gates.
          self.retry_attempts += 1
          if self.recovery_inflight or self.retry_attempts > min(2, max(0, int(retry_limit))):
            self.retry_exhausted = True
            if decel_recovery and self.decel_timeouts == 3 and self.retry_attempts == 3 and not self.recovery_used:
              recovery_clock = now if tx_now_s is None else tx_now_s
              if math.isfinite(recovery_clock):
                self.recovery_due = now + max(3., gap_seconds)
                self.recovery_due_tx = recovery_clock + max(3., gap_seconds)
                self.retry_sample_delay = .01 - self.request_sample_delay
            self.recovery_inflight = False
            self.status = "retry_exhausted"
            return self._interrupt(fresh)
        # Do not spend a full failed group repeating a slot already unanswered.
        # Keep the existing quiet periods and three-miss backoff; only the
        # next request's timing changes, never the successful-slot memory.
        self.retry_sample_delay = .01 - self.request_sample_delay
        if self.consecutive_timeouts >= self.max_consecutive_timeouts:
          # A temporary ECU miss must not disable speed matching for the rest
          # of the drive. Keep each attempt bounded, then retry a new group
          # after a longer quiet period.
          self.consecutive_timeouts = 0
          self.next_request = now + max(self.retry_backoff, gap_seconds)
          self.status = "retry_backoff"
        else:
          # The conventional-cruise ECU can occasionally miss a complete
          # pulse. Retry after a bounded quiet period, then latch after three
          # consecutive misses before entering the longer retry backoff.
          self.next_request = now + max(0.5, gap_seconds)
          self.status = "retry_wait"
        return self._interrupt(fresh)
      if self.phase == "press" and (self.acknowledged or self.press_slots >= self.press_limit or
                                    now - self.started >= self.hold - 1e-9):
        self.phase = "release"
        self.release_count = 0
      if self.phase == "release":
        self.status = "release"
        if fresh:
          self.release_count += 1
          if self.release_count >= 2:
            self.phase = "wait"
          return 0
        return None
      if self.phase == "wait":
        self.status = "acknowledged" if self.acknowledged else "waiting_ack"
        if not self.acknowledged or now < self.next_request:
          return None
        self.phase = "idle"
    if self.phase == "idle":
      # OEM set speed is integral, while the planner target changes continuously.
      # Rounding a 0.5 km/h error used to start a pulse that the next planner
      # update could cancel before the ECU registered it, then latch no_ack.
      # Only start a complete step once the unrounded error reaches 1 km/h.
      at_target = abs(requested_target - current) < 1.0 - 1e-5
      if at_target or now < self.next_request:
        self.status = "at_target" if at_target else "cooldown"
        return None
      if (target > current and self.confirm_acceleration and not acceleration_ready and
          (self.accel_since is None or now - self.accel_since < PORTER_BUTTON_ACCEL_CONFIRM_S - 1e-9)):
        self.status = "accel_confirm"
        return None
      if not fresh:
        self.status = "waiting_frame"
        return None
      self.direction = 1 if target > current else -1
      self.confirm_acceleration = self.direction < 0
      self.accel_since = None
      self.baseline = current
      self.started = now
      self.request_sample_delay = self.retry_sample_delay
      # Bound both elapsed time and actual fresh-sample transmissions. At a
      # large uptime, subtraction can put 60 ms just below the threshold and
      # permit a fourth press. Scheduler/RX jitter must not add extra frames.
      self.hold = min(0.06, max(0.04, press_seconds))
      self.press_limit = math.ceil(self.hold / 0.02 - 1e-9)
      self.press_count = 0
      self.press_slots = 0
      self.next_request = now + max(0.3, gap_seconds)
      self.acknowledged = False
      self.phase = "press"
      self.requests += 1
    self.status = "press"
    if fresh:
      # A skipped early opportunity consumes its slot. Never compensate by
      # sending another positive frame at a later release opportunity.
      self.press_slots += 1
    press_clock = now if tx_now_s is None else tx_now_s
    if (fresh and math.isfinite(press_clock) and
        (self.last_press_time is None or press_clock - self.last_press_time >= PORTER_BUTTON_MIN_PRESS_INTERVAL_S - 1e-9)):
      # RX samples can bunch into adjacent 10 ms control updates. Preserve
      # ordinary ~20 ms presses, but never compress another positive request
      # into that short slot. The sample was consumed above: no queued replay.
      # Releases and all interruption checks remain ahead of this guard.
      self.last_press_time = press_clock
      self.press_count += 1
      return 1 if self.direction > 0 else 2
    return None
