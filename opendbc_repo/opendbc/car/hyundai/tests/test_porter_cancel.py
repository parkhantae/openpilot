import ast
import math
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

from opendbc.car.hyundai.porter import porter_gap_time_s, porter_auto_set_speed_valid, porter_lead_reaction_s
from opendbc.car.hyundai.porter_cancel import PorterLowSpeedCancel, porter_cancel_target, porter_cancel_speed_kph


class TestPorterCancelTarget(unittest.TestCase):
  def target(self, planner=50, selected=60, navigation=None, ego=10, distance=100, relative=0, visible=False):
    return porter_cancel_target(planner, selected, navigation, ego, distance, relative, 2, lead_visible=visible)

  def test_raw_stop_navigation_and_selected_targets(self):
    self.assertEqual(self.target(planner=0), 0)
    self.assertEqual(self.target(navigation=20), 20)
    self.assertEqual(self.target(selected=25), 25)
    self.assertEqual(self.target(navigation=0), 50)
    self.assertEqual(self.target(planner=None, selected=0, navigation=0), None)

  def test_only_existing_close_lead_constraint_can_supply_low_target(self):
    self.assertEqual(self.target(ego=10, distance=12, relative=-9, visible=True), 3.6)
    self.assertEqual(self.target(ego=10, distance=100, relative=-1, visible=True), 50)
    self.assertEqual(self.target(ego=5, distance=12, relative=1, visible=True), 50)
    self.assertEqual(self.target(ego=10, distance=12, relative=-9, visible=False), 50)

  def test_invalid_values_are_not_stop_requests(self):
    self.assertIsNone(self.target(planner=float('nan'), selected=-1, navigation=255))
    self.assertEqual(self.target(distance=float('nan'), visible=True), 50)


class TestPorterLowSpeedCancel(unittest.TestCase):
  def setUp(self):
    self.c = PorterLowSpeedCancel()

  def step(self, tick, target=20, eligible=True, enabled=True, speed=30):
    return self.c.update(tick * .01, target, eligible=eligible, cruise_enabled=enabled, cancel_speed=speed)

  def test_configurable_strict_boundary_and_unchanged_confirmation(self):
    for speed in (10, 20, 25, 30, 40, 60):
      with self.subTest(speed=speed):
        self.setUp()
        for tick in range(40):
          self.assertFalse(self.step(tick, target=speed, speed=speed))
        for tick in range(40, 70):
          self.assertFalse(self.step(tick, target=speed - .1, speed=speed))
        self.assertTrue(self.step(70, target=speed - .1, speed=speed))

  def test_live_threshold_change_restarts_pending_but_does_not_revoke_active_cancel(self):
    for tick in range(20):
      self.assertFalse(self.step(tick))
    for tick in range(20, 50):
      self.assertFalse(self.step(tick, speed=40))
    self.assertTrue(self.step(50, speed=40))
    self.assertTrue(self.step(51, target=50, speed=10))
    self.assertFalse(self.step(52, target=50, speed=10, enabled=False))

  def test_invalid_configuration_retains_original_thirty_threshold(self):
    for value in (None, 0, -1, 9, 61, float('nan'), float('inf'), 'invalid'):
      with self.subTest(value=value):
        self.assertEqual(porter_cancel_speed_kph(value), 30)

  def test_continuous_confirmation_latches_until_oem_off_then_rearms(self):
    for tick in range(30):
      self.assertFalse(self.step(tick))
    self.assertTrue(self.step(30))
    self.assertTrue(self.step(31, 50))
    self.assertFalse(self.step(32, enabled=False))
    for tick in range(33, 63):
      self.assertFalse(self.step(tick))
    self.assertTrue(self.step(63))

  def test_disabled_and_thirty_encoding_never_cancel(self):
    for tick in range(100):
      self.assertFalse(self.step(tick, eligible=False))
    for tick in range(100, 200):
      self.assertFalse(self.step(tick, target=8.333333015441895 * 3.6))

  def test_target_recovery_invalid_and_observation_gap_restart_confirmation(self):
    for tick in range(20):
      self.step(tick)
    self.assertFalse(self.step(20, 30))
    for tick in range(21, 51):
      self.assertFalse(self.step(tick))
    self.assertFalse(self.step(61))
    for tick in range(62, 92):
      self.assertFalse(self.step(tick))
    self.assertTrue(self.step(92))
    self.assertFalse(self.step(93, eligible=False))
    self.assertFalse(self.step(94, target=float('nan')))


class TestPorterCancelPublish(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    root = Path(__file__).resolve().parents[5]
    tree = ast.parse((root / 'openpilot/selfdrive/controls/controlsd.py').read_text())
    fn = next(n for c in tree.body if isinstance(c, ast.ClassDef) and c.name == 'Controls'
              for n in c.body if isinstance(n, ast.FunctionDef) and n.name == 'update_porter_cancel')
    env = dict(porter_auto_set_speed_valid=porter_auto_set_speed_valid, porter_gap_time_s=porter_gap_time_s,
               porter_lead_reaction_s=porter_lead_reaction_s,
               PorterLowSpeedCancel=PorterLowSpeedCancel, porter_cancel_target=porter_cancel_target,
               porter_cancel_speed_kph=porter_cancel_speed_kph,
               DT_CTRL=.01, CV=NS(MS_TO_KPH=3.6), math=math, cloudlog=NS(info=lambda *args: None))
    exec(compile(ast.Module(body=[fn], type_ignores=[]), 'actual_porter_cancel_adapter', 'exec'), env)
    cls.function = staticmethod(env['update_porter_cancel'])

  def setUp(self):
    class SM(dict):
      frame = 0

      def all_checks(self, services):
        return all(service not in self.invalid for service in services)
    self.sm = SM(longitudinalPlan=NS(tFollow=0), radarState=NS(leadOne=NS(status=False, dRel=0, vRel=0)),
                 selfdriveState=NS(personality=NS(raw=1)))
    self.sm.invalid = set()
    self.values = dict(PorterAutoCancelBelow30=False, SpeedFromPCM=0)
    self.obj = NS(CP=NS(brand='hyundai', carFingerprint='HYUNDAI_PORTER_II_EV',
                       pcmCruise=True, openpilotLongitudinalControl=False),
                  params=NS(get_bool=lambda k: self.values.get(k, False), get_int=lambda k: self.values.get(k, 0)),
                  sm=self.sm, porter_low_speed_cancel=PorterLowSpeedCancel())
    self.cs = NS(canValid=True, accFaulted=False, vCruiseCluster=50, vEgo=10,
                 cruiseState=NS(enabled=True))
    self.cc = NS(enabled=True, cruiseControl=NS(cancel=False, resume=True))

  def run_frames(self, planner=20, nav=None, start=0):
    for tick in range(start, start + 40):
      self.sm.frame = tick
      self.function(self.obj, self.cs, self.cc, planner, nav)

  def test_off_leaves_existing_controls_and_cancellation_unchanged(self):
    self.run_frames(planner=0)
    self.assertFalse(self.cc.cruiseControl.cancel)
    self.assertTrue(self.cc.cruiseControl.resume)
    self.cc.cruiseControl.cancel = True
    self.run_frames()
    self.assertTrue(self.cc.cruiseControl.cancel)

  def test_on_changes_only_cancel_resume_and_can_be_disabled_live(self):
    self.values['PorterAutoCancelBelow30'] = True
    self.run_frames()
    self.assertTrue(self.cc.cruiseControl.cancel)
    self.assertFalse(self.cc.cruiseControl.resume)
    self.values['PorterAutoCancelBelow30'] = False
    self.cc.cruiseControl.cancel, self.cc.cruiseControl.resume = False, True
    self.run_frames(start=40)
    self.assertFalse(self.cc.cruiseControl.cancel)
    self.assertTrue(self.cc.cruiseControl.resume)

  def test_stale_plan_and_other_vehicles_or_modes_do_not_trigger(self):
    self.values['PorterAutoCancelBelow30'] = True
    self.sm.invalid.add('longitudinalPlan')
    self.run_frames(planner=0)
    self.assertFalse(self.cc.cruiseControl.cancel)
    self.sm.invalid.clear()
    self.obj.CP.carFingerprint = 'OTHER'
    self.run_frames(start=40)
    self.assertFalse(self.cc.cruiseControl.cancel)
    self.obj.CP.carFingerprint = 'HYUNDAI_PORTER_II_EV'
    self.values['SpeedFromPCM'] = 1
    self.run_frames(start=80)
    self.assertFalse(self.cc.cruiseControl.cancel)

  def test_low_vehicle_speed_alone_is_not_cancellation(self):
    self.values['PorterAutoCancelBelow30'] = True
    self.cs.vEgo = 2
    self.run_frames(planner=50)
    self.assertFalse(self.cc.cruiseControl.cancel)

  def test_close_lead_uses_dashboard_units_at_the_cancel_boundary(self):
    for ratio, lead_kph, threshold, expected in (
        (.9, 28, 30, False), (.9, 25, 30, True),
        (1.1, 32, 30, True), (1., 30, 30, False),
        (.9, 36, 40, False), (.9, 35, 40, True)):
      with self.subTest(ratio=ratio, lead_kph=lead_kph, threshold=threshold):
        self.setUp()
        self.values.update(PorterAutoCancelBelow30=True, PorterAutoCancelSpeed=threshold)
        self.cs.vEgo, self.cs.vCluRatio = lead_kph / 3.6, ratio
        self.sm['radarState'].leadOne = NS(status=True, dRel=10., vRel=0.)
        self.run_frames(planner=60)
        self.assertEqual(self.cc.cruiseControl.cancel, expected)

  def test_bad_scaling_cannot_turn_a_higher_current_plan_into_a_stop(self):
    for ratio in (float('inf'), float('nan'), 0., .49, 1.51):
      with self.subTest(ratio=ratio):
        self.setUp()
        self.values.update(PorterAutoCancelBelow30=True)
        self.cs.vCluRatio = ratio
        self.sm['longitudinalPlan'].vTargetNow = 35 / 3.6
        self.run_frames(planner=20)
        self.assertFalse(self.cc.cruiseControl.cancel)
        self.sm['radarState'].leadOne = NS(status=True, dRel=10., vRel=0.)
        self.cs.vEgo = 25 / 3.6
        self.run_frames(planner=20, start=40)
        self.assertTrue(self.cc.cruiseControl.cancel)

  def test_standby_candidate_uses_the_same_lead_units_without_changing_speed_floor(self):
    for ratio, lead_kph, expected in ((.9, 28., True), (.9, 25., False), (1.1, 32., False)):
      with self.subTest(ratio=ratio, lead_kph=lead_kph):
        self.setUp()
        self.values.update(PorterAutoSetMain=True)
        self.obj.CP.safetyConfigs = [NS(safetyParam=15489)]
        self.cs.cruiseState.enabled, self.cs.cruiseState.available = False, True
        self.cs.vEgo, self.cs.vCluRatio = 40 / 3.6, ratio
        self.cs.vEgoCluster = 40 / ratio / 3.6
        self.cs.wheelSpeeds = NS(fl=40 / 3.6, rr=40 / 3.6)
        self.cc.enabled = self.cc.cruiseControl.resume = False
        self.sm['radarState'].leadOne = NS(status=True, dRel=10., vRel=(lead_kph - 40) / 3.6)
        self.run_frames(planner=60)
        self.assertEqual(self.cc.cruiseControl.resume, expected)

    # Even an otherwise eligible forecast does not admit a sub-30 release.
    self.setUp()
    self.values.update(PorterAutoSetMain=True)
    self.obj.CP.safetyConfigs = [NS(safetyParam=15489)]
    self.cs.cruiseState.enabled, self.cs.cruiseState.available = False, True
    self.cs.vEgo, self.cs.vEgoCluster = 29 / 3.6, 32 / 3.6
    self.cs.wheelSpeeds = NS(fl=29 / 3.6, rr=29 / 3.6)
    self.cc.enabled = self.cc.cruiseControl.resume = False
    self.run_frames(planner=60)
    self.assertFalse(self.cc.cruiseControl.resume)

  def test_live_setting_controls_current_plan_confirmation(self):
    self.values.update(PorterAutoCancelBelow30=True, PorterAutoCancelSpeed=25)
    self.sm['longitudinalPlan'].vTargetNow = 27 / 3.6
    self.run_frames(planner=20)
    self.assertFalse(self.cc.cruiseControl.cancel)
    self.values['PorterAutoCancelSpeed'] = 40
    self.sm['longitudinalPlan'].vTargetNow = 45 / 3.6
    self.run_frames(planner=35, start=40)
    self.assertFalse(self.cc.cruiseControl.cancel)
    self.sm['longitudinalPlan'].vTargetNow = 39 / 3.6
    self.run_frames(planner=35, start=80)
    self.assertTrue(self.cc.cruiseControl.cancel)

  def test_custom_threshold_applies_to_close_lead_without_canceling_for_distant_lead(self):
    for distance, expected in ((12, True), (100, False)):
      self.setUp()
      self.values.update(PorterAutoCancelBelow30=True, PorterAutoCancelSpeed=40)
      self.cs.vEgo = 40 / 3.6
      self.sm['radarState'].leadOne = NS(status=True, dRel=distance, vRel=-5 / 3.6)
      self.run_frames(planner=50)
      self.assertEqual(self.cc.cruiseControl.cancel, expected)

  def test_auto_set_respects_enabled_cancel_threshold_and_original_thirty_floor(self):
    for enabled, threshold, target, expected in (
      (True, 40, 35, False), (True, 40, 40, True),
      (False, 40, 35, True), (True, 20, 29, False), (True, 20, 30, True)):
      self.setUp()
      self.values.update(PorterAutoSetMain=True, PorterAutoCancelBelow30=enabled, PorterAutoCancelSpeed=threshold)
      self.obj.CP.safetyConfigs = [NS(safetyParam=9217)]
      self.cs.cruiseState.enabled, self.cs.cruiseState.available = False, True
      self.cs.vEgo = 45 / 3.6
      self.cc.cruiseControl.resume = False
      self.run_frames(planner=target)
      self.assertEqual(self.cc.cruiseControl.resume, expected, (enabled, threshold, target))

    self.setUp()
    self.values.update(PorterAutoSetMain=True, PorterAutoCancelBelow30=True, PorterAutoCancelSpeed=40)
    self.obj.CP.safetyConfigs = [NS(safetyParam=9217)]
    self.cs.cruiseState.enabled, self.cs.cruiseState.available = False, True
    self.cs.vEgo = 40 / 3.6
    self.sm['radarState'].leadOne = NS(status=True, dRel=12, vRel=-5 / 3.6)
    self.cc.cruiseControl.resume = False
    self.run_frames(planner=50)
    self.assertFalse(self.cc.cruiseControl.resume)

  def test_applied_planner_gap_drives_cancellation_with_the_speed_path(self):
    for applied, fresh, expected in ((1., True, False), (2., True, True), (2., False, False)):
      self.setUp()
      self.values.update(PorterAutoCancelBelow30=True, TFollowGap1=100, PorterGap1=300)
      self.sm['selfdriveState'].personality.raw = 0
      self.sm['longitudinalPlan'].tFollow = applied
      self.sm['radarState'].leadOne = NS(status=True, dRel=48, vRel=-3)
      self.cs.vEgo = 10
      self.cs.vCruiseCluster = 60
      self.cc.cruiseControl.resume = False
      if not fresh:
        self.sm.invalid.add('longitudinalPlan')
      self.run_frames(planner=60)
      self.assertEqual(self.cc.cruiseControl.cancel, expected)

  def test_dedicated_lookahead_reaches_actual_cancel_adapter_without_raising_stop_targets(self):
    for reaction, planner, expected in ((80,60,True),(60,60,False),(60,0,True)):
      self.setUp()
      self.values.update(PorterAutoCancelBelow30=True,PorterGapUse=True,PorterLeadReactionTime=reaction)
      self.sm['longitudinalPlan'].tFollow = 2.
      self.sm['radarState'].leadOne = NS(status=True,dRel=48,vRel=-3)
      self.cs.vCruiseCluster = 60
      self.cc.cruiseControl.resume = False
      self.run_frames(planner=planner)
      self.assertEqual(self.cc.cruiseControl.cancel,expected)

  def test_auto_set_requires_option_config_target_actual_speed_and_freshness(self):
    self.values['PorterAutoSetMain'] = True
    self.obj.CP.safetyConfigs = [NS(safetyParam=9217)]
    self.cs.cruiseState.enabled = False
    self.cs.cruiseState.available = True
    self.cs.vEgo = 40 / 3.6
    self.cc.cruiseControl.resume = False
    self.run_frames(planner=40)
    self.assertTrue(self.cc.cruiseControl.resume)
    for invalid in ('low_target', 'low_speed', 'stale', 'old_panda', 'off'):
      self.setUp()
      self.values['PorterAutoSetMain'] = invalid != 'off'
      self.obj.CP.safetyConfigs = [NS(safetyParam=1025 if invalid == 'old_panda' else 9217)]
      self.cs.cruiseState.enabled = False
      self.cs.cruiseState.available = True
      self.cs.vEgo = (29 if invalid == 'low_speed' else 40) / 3.6
      self.cc.cruiseControl.resume = False
      if invalid == 'stale':
        self.sm.invalid.add('longitudinalPlan')
      self.run_frames(planner=29 if invalid == 'low_target' else 40)
      self.assertFalse(self.cc.cruiseControl.resume, invalid)

  def test_log544_off_pcm_with_lateral_ready_can_request_set(self):
    self.values.update(PorterAutoSetMain=True, PorterAutoCancelBelow30=True)
    self.obj.CP.safetyConfigs = [NS(safetyParam=9217)]
    self.cs.cruiseState.enabled = False
    self.cs.cruiseState.available = True
    self.cs.vEgo = 32 / 3.6
    self.cc.enabled = False
    self.cc.latActive = True
    self.cc.cruiseControl.resume = False
    self.run_frames(planner=34)
    self.assertTrue(self.cc.cruiseControl.resume)
    self.assertFalse(self.cc.cruiseControl.cancel)
    self.cc.latActive = False
    self.cc.cruiseControl.resume = False
    self.run_frames(planner=34, start=40)
    self.assertTrue(self.cc.cruiseControl.resume)  # candidate; controller still requires fresh pedal

  def test_production_pair_planner_requires_both_wheels_above_minimum(self):
    for profile in (15361,15489):
      self.setUp()
      self.values['PorterAutoSetMain'] = True
      self.obj.CP.safetyConfigs = [NS(safetyParam=profile)]
      self.cs.cruiseState.enabled = False
      self.cs.cruiseState.available = True
      self.cs.vEgo = 29.5/3.6
      self.cs.vEgoCluster = 32/3.6
      self.cs.wheelSpeeds = NS(fl=29.5/3.6, rr=29.5/3.6)
      self.cc.enabled, self.cc.latActive = False, True
      self.cc.cruiseControl.resume = False
      self.run_frames(planner=36)
      self.assertFalse(self.cc.cruiseControl.resume)
      self.cs.vEgo = 32/3.6
      self.cs.vEgoCluster = 34/3.6
      self.cs.wheelSpeeds = NS(fl=32/3.6, rr=32/3.6)
      self.run_frames(planner=36, start=40)
      self.assertTrue(self.cc.cruiseControl.resume)

  def test_cluster_profile_accepts_dashboard30_with_plausible_wheels_only(self):
    self.values['PorterAutoSetMain'] = True
    self.obj.CP.safetyConfigs = [NS(safetyParam=60417)]
    self.cs.cruiseState.enabled = False
    self.cs.cruiseState.available = True
    self.cs.vEgo = 29.5/3.6
    self.cs.vEgoCluster = 31.5/3.6
    self.cs.wheelSpeeds = NS(fl=29.5/3.6, rr=29.5/3.6)
    self.cc.enabled, self.cc.latActive = False, True
    self.cc.cruiseControl.resume = False
    self.run_frames(planner=31.5)
    self.assertTrue(self.cc.cruiseControl.resume)
    self.cc.cruiseControl.resume = False
    self.run_frames(planner=29, start=40)
    self.assertFalse(self.cc.cruiseControl.resume)  # target floor is unchanged
    self.cs.vEgoCluster = 29.875/3.6
    self.run_frames(planner=31.5, start=80)
    self.assertFalse(self.cc.cruiseControl.resume)

  def test_log553_request_remains_valid_across_high_speed_dashboard_lag(self):
    self.values['PorterAutoSetMain'] = True
    self.obj.CP.safetyConfigs = [NS(safetyParam=60417)]
    self.cs.cruiseState.enabled, self.cs.cruiseState.available = False, True
    self.cs.vEgo = 54/3.6
    self.cs.vEgoCluster = 58.25/3.6
    self.cs.wheelSpeeds = NS(fl=54.125/3.6, rr=54.15625/3.6)
    self.cc.enabled, self.cc.latActive = False, True
    for tick in range(20):
      self.sm.frame = tick
      self.cc.cruiseControl.resume = False
      self.cs.wheelSpeeds.rr = (53.15625 if tick % 2 else 54.15625)/3.6
      self.function(self.obj, self.cs, self.cc, 58, None)
      self.assertTrue(self.cc.cruiseControl.resume)


class TestSeparatedCancelTiming(unittest.TestCase):
  def test_forecast_only_low_target_does_not_cancel_at_a_high_current_plan_speed(self):
    args = (29.2, 55, 200, 8.53, 0, 0, 2)
    self.assertEqual(porter_cancel_target(*args), 29.2)  # Still blocks automatic SET.
    self.assertEqual(porter_cancel_target(*args, planner_now=35.1), 35.1)
    self.assertEqual(porter_cancel_target(*args, planner_now=29.9), 29.9)

  def test_stop_zero_and_independent_low_targets_are_not_postponed(self):
    for planner, selected, navigation, distance, relative, visible, expected in (
      (0, 55, 200, 0, 0, False, 0),
      (29, 25, 200, 0, 0, False, 25),
      (29, 55, 20, 0, 0, False, 20),
      (29, 55, 200, 12, -9, True, 3.6),
    ):
      with self.subTest(expected=expected):
        self.assertAlmostEqual(porter_cancel_target(
          planner, selected, navigation, 10, distance, relative, 2,
          lead_visible=visible, planner_now=40), expected)

  def test_invalid_current_plan_does_not_turn_a_forecast_into_current_demand(self):
    for current in (float('nan'), float('inf'), -1, 251):
      self.assertEqual(porter_cancel_target(29, 55, 200, 10, 0, 0, 2, planner_now=current), 55)


class TestSeparatedCancelPublish(TestPorterCancelPublish):
  def test_recorded_early_cancel_conditions_wait_for_current_plan(self):
    self.values['PorterAutoCancelBelow30'] = True
    self.cs.vCluRatio = .9
    self.sm['longitudinalPlan'].vTargetNow = 35 * .9 / 3.6
    self.run_frames(planner=29.2)
    self.assertFalse(self.cc.cruiseControl.cancel)
    self.sm['longitudinalPlan'].vTargetNow = 29.5 * .9 / 3.6
    self.run_frames(planner=28, start=40)
    self.assertTrue(self.cc.cruiseControl.cancel)

  def test_delaying_cancel_does_not_allow_auto_set_into_a_low_forecast(self):
    self.values.update(PorterAutoCancelBelow30=True, PorterAutoSetMain=True)
    self.cs.cruiseState.enabled = False
    self.cs.cruiseState.available = True
    self.cc.cruiseControl.resume = False
    self.sm['longitudinalPlan'].vTargetNow = 11
    self.run_frames(planner=29)
    self.assertFalse(self.cc.cruiseControl.resume)
