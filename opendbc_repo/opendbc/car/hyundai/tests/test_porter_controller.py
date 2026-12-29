import ast
import math
from pathlib import Path
from types import SimpleNamespace as NS
import unittest


class TestPorterButtonGate(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    tree = ast.parse((Path(__file__).resolve().parents[1] / "carcontroller.py").read_text(encoding="utf-8"))
    function = next(n for c in tree.body if isinstance(c, ast.ClassDef) and c.name == "CarController"
                    for n in c.body if isinstance(n, ast.FunctionDef) and n.name == "make_spam_button")
    env = {"np": NS(isfinite=math.isfinite), "CAR": NS(HYUNDAI_PORTER_II_EV="porter"),
           "Buttons": NS(NONE=0, RES_ACCEL=1, SET_DECEL=2),
           "structs": NS(CarState=NS(GearShifter=NS(drive="drive"))),
           "CV": NS(MS_TO_KPH=3.6, MS_TO_MPH=2.2369362920544)}
    exec(compile(ast.Module(body=[function], type_ignores=[]), "actual_make_spam_button", "exec"), env)
    cls.function = staticmethod(env["make_spam_button"])

  def setUp(self):
    self.controller = NS(CP=NS(carFingerprint="porter"), frame=100, last_button_frame=0,
                         activateCruise=0, button_spamming_count=0, button_wait=12,
                         button_spam1=8, button_spam2=30, speed_from_pcm=0, prev_clu_speed=50)
    self.cc = NS(enabled=True, cruiseControl=NS(cancel=False, resume=False),
                 hudControl=NS(setSpeed=51/3.6, leadVisible=True))
    self.cs = NS(is_metric=True, cruise_buttons=[0], main_buttons=[0],
                 out=NS(cruiseState=NS(enabled=True, speed=50/3.6), canValid=True,
                        accFaulted=False, gasPressed=False, standstill=False,
                        gearShifter="drive", brakePressed=False, brakeHoldActive=False,
                        parkingBrake=False, vEgo=50/3.6, activateCruise=1))

  def test_existing_speed_adjustment_is_connected(self):
    self.assertEqual(self.function(self.controller, self.cc, self.cs), 1)
    self.setUp()
    self.cc.hudControl.setSpeed = 49/3.6
    self.assertEqual(self.function(self.controller, self.cc, self.cs), 2)

  def test_disabled_stock_cruise_and_auto_activation_blocked(self):
    self.cs.out.cruiseState.enabled = False
    self.assertEqual(self.function(self.controller, self.cc, self.cs), 0)
    self.setUp()
    self.cc.enabled = False
    self.assertEqual(self.function(self.controller, self.cc, self.cs), 0)

  def test_each_pedal_state_fault_and_gear_blocks(self):
    for field, value in (("canValid", False), ("accFaulted", True), ("gasPressed", True),
                         ("standstill", True), ("gearShifter", "reverse"), ("brakePressed", True),
                         ("brakeHoldActive", True), ("parkingBrake", True)):
      self.setUp()
      setattr(self.cs.out, field, value)
      self.assertEqual(self.function(self.controller, self.cc, self.cs), 0, field)

  def test_cancel_resume_and_manual_buttons_take_priority(self):
    for field in ("cancel", "resume"):
      self.setUp()
      setattr(self.cc.cruiseControl, field, True)
      self.assertEqual(self.function(self.controller, self.cc, self.cs), 0)
    for field in ("cruise_buttons", "main_buttons"):
      self.setUp()
      setattr(self.cs, field, [1])
      self.assertEqual(self.function(self.controller, self.cc, self.cs), 0)

  def test_invalid_target_and_other_car_scope(self):
    self.cc.hudControl.setSpeed = float("nan")
    self.assertEqual(self.function(self.controller, self.cc, self.cs), 0)
    self.setUp()
    self.controller.CP.carFingerprint = "other"
    self.assertEqual(self.function(self.controller, self.cc, self.cs), 1)


class TestPorterMessagePath(unittest.TestCase):
  def test_parameter_refresh_floors_porter_interval_only(self):
    from opendbc.car.hyundai.porter import porter_steer_request_frames

    tree = ast.parse((Path(__file__).resolve().parents[1] / "carcontroller.py").read_text(encoding="utf-8"))
    update = next(n for c in tree.body if isinstance(c, ast.ClassDef) and c.name == "CarController"
                  for n in c.body if isinstance(n, ast.FunctionDef) and n.name == "update")
    refresh = next(n for n in update.body if isinstance(n, ast.If) and ast.unparse(n.test) == "self.frame % 50 == 0")
    # Execute the actual periodic MaxAngleFrames read and its scoped guard.
    code = compile(ast.Module(body=refresh.body[:3], type_ignores=[]), "actual_angle_parameter_refresh", "exec")
    for vehicle, configured, expected in (("porter", 87, 89), ("porter", 89, 89),
                                          ("porter", 100, 100), ("other", 87, 87)):
      controller = NS(CP=NS(carFingerprint=vehicle))
      env = {"self": controller, "CS": NS(), "Params": lambda configured=configured: NS(get_int=lambda key: configured),
             "CAR": NS(HYUNDAI_PORTER_II_EV="porter"), "porter_steer_request_frames": porter_steer_request_frames}
      exec(code, env)
      self.assertEqual(controller.max_angle_frames, expected)

  @classmethod
  def setUpClass(cls):
    directory = Path(__file__).resolve().parents[1]
    from opendbc.car.hyundai.porter_pedal_set import pedal_set_profile_ready
    import importlib.util
    spec = importlib.util.spec_from_file_location("porter_message", directory / "porter.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cls.buttons_class = module.PorterCruiseButtons
    tree = ast.parse((directory / "carcontroller.py").read_text(encoding="utf-8"))
    function = next(n for c in tree.body if isinstance(c, ast.ClassDef) and c.name == "CarController"
                    for n in c.body if isinstance(n, ast.FunctionDef) and n.name == "create_button_messages")
    for arg in function.args.args:
      arg.annotation = None
    function.returns = None
    env = {"porter_auto_set_speed_valid": module.porter_auto_set_speed_valid, "pedal_set_profile_ready": pedal_set_profile_ready,
           "CAR": NS(HYUNDAI_PORTER_II_EV="porter"), "Buttons": NS(NONE=0), "DT_CTRL": .01,
           "CV": NS(MS_TO_KPH=3.6), "structs": NS(CarState=NS(GearShifter=NS(drive="drive"))),
           "hyundaican": NS(create_clu11_button=lambda packer, frame, clu, button, cp: button),
           "cloudlog": NS(info=lambda *args: None), "porter_can_clock_nanos": lambda now: now}
    exec(compile(ast.Module(body=[function], type_ignores=[]), "actual_create_button_messages", "exec"), env)
    cls.function = staticmethod(env["create_button_messages"])

  def setUp(self):
    from opendbc.car.hyundai.porter_main_set import PorterMainSet
    from opendbc.car.hyundai.porter_cancel import PorterCancelButtons
    from opendbc.car.hyundai.porter_pedal_set import PorterPedalSet
    self.controller = NS(porter_cancel_buttons=PorterCancelButtons(), porter_main_set=PorterMainSet(), porter_pedal_set=PorterPedalSet(),
                         porter_main_params=NS(get_bool=lambda key: False), CP=NS(carFingerprint="porter", safetyConfigs=[]), frame=0, packer=None,
                         porter_buttons=self.buttons_class(), speed_from_pcm=0,
                         button_spam1=8, button_spam2=30, button_spam3=2)
    self.cc = NS(enabled=True, cruiseControl=NS(cancel=False, resume=False),
                 hudControl=NS(setSpeed=55/3.6))
    self.cs = NS(is_metric=True, cruise_buttons=[0], main_buttons=[0],
                 clu11={"CF_Clu_AliveCnt1": 0, "CF_Clu_CruiseSwMain": 0},
                 cp=NS(ts_nanos={"CLU11": {"counter": 1_000_000_000}}, _last_update_nanos=1_000_000_000),
                 out=NS(vEgo=50/3.6, vEgoCluster=52/3.6, cruiseState=NS(enabled=True, available=True, speed=50/3.6), canValid=True,
                        accFaulted=False, gasPressed=False, standstill=False,
                        gearShifter="drive", brakePressed=False, brakeHoldActive=False, parkingBrake=False))

  def tick(self, frame):
    self.controller.frame = frame
    self.cs.cp._last_update_nanos = 1_000_000_000 + frame * 10_000_000
    self.cs.cp.ts_nanos["CLU11"]["counter"] = self.cs.cp._last_update_nanos
    return self.function(self.controller, self.cc, self.cs, True)

  def test_active_pedal_capture_replaces_res_steps_then_confirmed_stock_ends_press(self):
    for profile in (1025, 15489):
      self.setUp()
      self.controller.CP.safetyConfigs = [NS(safetyParam=profile)]
      self.controller.porter_buttons.recovery_used = True
      self.cs.out.gasPressed = True
      self.assertEqual(self.tick(0), [])
      self.cs.out.gasPressed = False
      self.cc.hudControl.porterPedalSetSpeed = 58
      self.cc.hudControl.porterPedalSetTime = 1_100_000_000
      self.cc.hudControl.setSpeed = 58 / 3.6
      self.cc.hudControl.porterAccelReady = True
      self.assertEqual(self.tick(10), [2])
      self.assertEqual(self.tick(12), [2])
      self.cs.out.cruiseState.speed = 58 / 3.6
      self.cc.hudControl.porterPedalSetSpeed = self.cc.hudControl.porterPedalSetTime = 0
      self.assertEqual(self.tick(14), [0])
      self.assertEqual(self.tick(16), [])
      self.assertEqual(self.controller.porter_pedal_set.acks, 1)
      self.assertTrue(self.controller.porter_buttons.recovery_used)

  def test_cancel_takes_priority_over_new_active_capture_and_cue_does_not_replay(self):
    self.controller.CP.safetyConfigs = [NS(safetyParam=15489)]
    self.cc.hudControl.porterPedalSetSpeed = 58
    self.cc.hudControl.porterPedalSetTime = 1_000_000_000
    self.cc.cruiseControl.cancel = True
    outputs = self.tick(0)
    self.assertNotIn(2, outputs)
    self.cc.cruiseControl.cancel = False
    self.tick(2)
    self.assertEqual(self.controller.porter_pedal_set.requests, 0)

  def test_rapid_pair_continues_after_stock_on_without_normal_button_overlap(self):
    from opendbc.car.hyundai.porter_main_set import PorterMainSet
    for cancel in (False, True):
      self.setUp()
      self.controller.porter_main_set = PorterMainSet(two_press=True)
      self.controller.porter_main_params = NS(get_bool=lambda key:True)
      self.controller.CP.safetyConfigs = [NS(safetyParam=15361)]
      self.cs.out.wheelSpeeds = NS(fl=50/3.6, rr=50/3.6)
      outputs = []
      for frame in range(180):
        stock = frame >= 103
        gas = 20 <= frame < 100
        self.controller.frame = frame
        self.cs.cp._last_update_nanos = 1_000_000_000 + frame * 10_000_000
        self.cs.cp.ts_nanos['CLU11']['counter'] = 1_000_000_000 + (frame // 2) * 20_000_000
        self.cs.clu11['CF_Clu_AliveCnt1'] = frame // 2 % 16
        self.cs.clu11['CF_Clu_CruiseSwMain'] = int(frame < 2)
        self.cs.main_buttons = [int(frame < 2)]
        self.cs.out.gasPressed = gas
        self.cs.out.cruiseState.enabled = stock
        self.cs.out.cruiseState.speed = 50/3.6 if stock else 0
        self.cc.enabled = stock
        self.cc.cruiseControl.resume = not stock and not gas
        self.cc.cruiseControl.cancel = cancel and frame >= 108
        for button in self.function(self.controller, self.cc, self.cs, True):
          outputs.append((frame, button))
      if cancel:
        self.assertEqual([t for t,b in outputs if b==2], [100,102,104])
        self.assertTrue(any(b==4 for _,b in outputs))
      else:
        self.assertEqual([(t,b) for t,b in outputs if t<150],
                         [(100,2),(102,2),(104,2),(106,0),(114,2),(116,2),(118,2),(120,0)])
        self.assertTrue(any(b==1 for t,b in outputs if t>=150))

  def test_unanswered_auto_set_pair_uses_fresh_packer_slot_on_next_pedal(self):
    from opendbc.car.hyundai.porter_main_set import PorterMainSet
    self.controller.porter_main_set = PorterMainSet(two_press=True)
    self.controller.porter_main_params = NS(get_bool=lambda key:True)
    self.controller.CP.safetyConfigs = [NS(safetyParam=15361)]
    self.cs.out.cruiseState.enabled = False
    self.cs.out.cruiseState.speed = 0
    self.cs.out.wheelSpeeds = NS(fl=50/3.6, rr=50/3.6)
    self.cc.enabled = False
    outputs = []
    for frame in range(900):
      gas = 20 <= frame < 100 or 760 <= frame < 800
      self.controller.frame = frame
      self.cs.cp._last_update_nanos = 1_000_000_000 + frame * 10_000_000
      self.cs.cp.ts_nanos['CLU11']['counter'] = 1_000_000_000 + (frame // 2) * 20_000_000
      self.cs.clu11['CF_Clu_AliveCnt1'] = frame // 2 % 16
      self.cs.clu11['CF_Clu_CruiseSwMain'] = int(frame < 2)
      self.cs.main_buttons = [int(frame < 2)]
      self.cs.out.gasPressed = gas
      self.cc.cruiseControl.resume = not gas
      for button in self.function(self.controller, self.cc, self.cs, True):
        outputs.append((frame,button))

    self.assertEqual(outputs[:8], [(100,2),(102,2),(104,2),(106,0),
                                   (114,2),(116,2),(118,2),(120,0)])
    self.assertEqual(outputs[-8:], [(800,2),(802,2),(804,2),(806,0),
                                    (814,2),(816,2),(818,2),(820,0)])

  def test_auto_set_uses_actual_clu_age_without_losing_main_or_extending_pedal_cue(self):
    from opendbc.car.hyundai.porter_main_set import PorterMainSet
    for late_until, expected in ((100, [102, 104, 106, 116, 118, 120]), (112, [])):
      with self.subTest(late_until=late_until):
        self.setUp()
        self.controller.porter_main_set = PorterMainSet(two_press=True)
        self.controller.porter_main_params = NS(get_bool=lambda key:True)
        self.controller.CP.safetyConfigs = [NS(safetyParam=15361)]
        self.cs.out.cruiseState.enabled = False
        self.cs.out.cruiseState.speed = 0
        self.cs.out.wheelSpeeds = NS(fl=50/3.6, rr=50/3.6)
        self.cc.enabled = False
        outputs = []
        for tick in range(180):
          gas = 20 <= tick < 100
          self.controller.frame = tick
          # Include an old MAIN sample: MAIN observations still synchronize.
          poll_ms = 12 if tick == 0 or 100 <= tick <= late_until else 4
          self.cs.cp._last_update_nanos = 1_000_000_000 + tick * 10_000_000 + poll_ms * 1_000_000
          self.cs.cp.ts_nanos['CLU11']['counter'] = 1_000_000_000 + (tick // 2) * 20_000_000
          self.cs.clu11['CF_Clu_AliveCnt1'] = tick // 2 % 16
          self.cs.clu11['CF_Clu_CruiseSwMain'] = int(tick < 2)
          self.cs.main_buttons = [int(tick < 2)]
          self.cs.out.gasPressed = gas
          self.cc.cruiseControl.resume = not gas
          for button in self.function(self.controller, self.cc, self.cs, True):
            if button == 2:
              outputs.append(tick)
        self.assertEqual(outputs, expected)
        self.assertTrue(self.controller.porter_main_set.main_known)
        self.assertTrue(self.controller.porter_main_set.main)
        self.assertGreater(self.controller.porter_main_set.late_samples, 0)

  def test_delayed_retry_slot_reaches_packer_once_per_stock_sample(self):
    self.controller.porter_buttons.retry_sample_delay = .01
    outputs = []
    for tick in range(12):
      self.controller.frame = tick
      self.cs.cp._last_update_nanos = 1_000_000_000 + tick * 10_000_000
      self.cs.cp.ts_nanos["CLU11"]["counter"] = 1_000_000_000 + (tick // 2) * 20_000_000
      self.cs.clu11["CF_Clu_AliveCnt1"] = tick // 2
      messages = self.function(self.controller, self.cc, self.cs, True)
      if messages:
        outputs.append((tick, messages))
    self.assertEqual(outputs, [(1, [1]), (3, [1]), (5, [1]), (7, [0]), (9, [0])])

  def test_clearance_flag_reaches_actual_button_sender_and_defaults_to_confirmation(self):
    for ready,expected in ((False,[]),(True,[1])):
      self.setUp()
      self.cc.hudControl.setSpeed=40/3.6
      self.assertEqual(self.tick(0),[2])
      self.cs.out.cruiseState.speed=49/3.6
      self.assertEqual(self.tick(2),[0])
      self.assertEqual(self.tick(4),[0])
      self.cc.hudControl.setSpeed=55/3.6
      if ready:
        self.cc.hudControl.porterAccelReady=True
      for frame in range(5,30):
        self.assertEqual(self.tick(frame),[])
      self.assertEqual(self.tick(30),expected)

  def test_clearance_flag_schema_defaults_and_round_trip(self):
    from opendbc.car import structs
    message=structs.CarControl.new_message()
    self.assertFalse(message.hudControl.porterAccelReady)
    message.hudControl.porterAccelReady=True
    message.hudControl.setSpeed=68.3/3.6
    with structs.CarControl.from_bytes(message.to_bytes()) as restored:
      self.assertTrue(restored.hudControl.porterAccelReady)
      self.assertAlmostEqual(restored.hudControl.setSpeed*3.6,68.3,places=4)

  def test_learned_slot_survives_manual_and_disabled_message_path(self):
    self.controller.porter_buttons.retry_sample_delay = .01

    def tick(frame):
      self.controller.frame = frame
      self.cs.cp._last_update_nanos = 1_000_000_000 + frame * 10_000_000
      self.cs.cp.ts_nanos["CLU11"]["counter"] = 1_000_000_000 + (frame // 2) * 20_000_000
      self.cs.clu11["CF_Clu_AliveCnt1"] = (frame // 2) % 16
      return self.function(self.controller, self.cc, self.cs, True)

    self.assertEqual(tick(0), [])
    self.assertEqual(tick(1), [1])
    self.cs.out.cruiseState.speed = 51 / 3.6
    for frame in range(2, 6):
      tick(frame)
    self.cs.cruise_buttons = [2]
    self.assertEqual(tick(6), [])
    self.assertEqual(self.controller.porter_buttons.retry_sample_delay, .01)
    self.cs.cruise_buttons = [0]
    self.cc.enabled = False
    self.cs.out.cruiseState.enabled = False
    for frame in range(7, 20):
      self.assertEqual(tick(frame), [])
    self.assertEqual(self.controller.porter_buttons.requests, 1)
    self.assertEqual(self.controller.porter_buttons.retry_sample_delay, .01)
    self.cc.enabled = True
    self.cs.out.cruiseState.enabled = True
    self.assertEqual(tick(50), [])
    self.assertEqual(tick(51), [1])

  def test_explicit_zero_release_reaches_packer(self):
    self.assertEqual(self.tick(0), [1])
    self.assertEqual(self.tick(12), [0])
    self.assertEqual(self.tick(14), [0])
    self.assertEqual(self.tick(16), [])
    self.assertEqual(self.controller.porter_button_status[0], "waiting_ack")

  def test_brake_releases_pending_press(self):
    self.tick(0)
    self.cs.out.brakePressed = True
    self.assertEqual(self.tick(2), [0])
    self.assertEqual(self.tick(4), [])

  def test_brake_between_stock_frames_preserves_release_to_packer(self):
    self.assertEqual(self.tick(0), [1])
    self.controller.frame = 1
    self.cs.cp._last_update_nanos += 10_000_000
    self.cs.out.brakePressed = True
    self.assertEqual(self.function(self.controller, self.cc, self.cs, True), [])
    self.cs.out.brakePressed = False
    self.assertEqual(self.tick(4), [0])
    self.assertEqual(self.tick(6), [])
    self.assertEqual(self.controller.porter_buttons.requests, 1)

  def test_rx_gap_releases_before_restarting_buttons(self):
    self.assertEqual(self.tick(0), [1])
    self.controller.frame = 12
    self.cs.cp._last_update_nanos += 120_000_000
    self.assertEqual(self.function(self.controller, self.cc, self.cs, True), [])
    self.assertEqual(self.tick(14), [0])
    self.assertEqual(self.tick(16), [])
    self.assertEqual(self.controller.porter_buttons.requests, 1)

  def test_opposite_oem_speed_on_duplicate_sample_releases_and_keeps_fault(self):
    # Recorded timing: SET- at 0/10/40ms, OEM 32->42 at 50ms while CLU11
    # is unchanged. The release was lost before the pending-release fix.
    self.cc.hudControl.setSpeed = 30.81 / 3.6
    self.cs.out.cruiseState.speed = 32 / 3.6
    self.assertEqual(self.tick(0), [2])
    self.assertEqual(self.tick(1), [])  # Bunched 10 ms sample is consumed without SET.
    self.assertEqual(self.tick(4), [2])
    self.controller.frame = 5
    self.cs.cp._last_update_nanos += 10_000_000
    self.cs.out.cruiseState.speed = 42 / 3.6
    self.assertEqual(self.function(self.controller, self.cc, self.cs, True), [])
    self.assertEqual(self.controller.porter_buttons.status, "wrong_direction")
    self.assertEqual(self.tick(6), [0])
    self.assertEqual(self.tick(8), [])
    self.assertEqual(self.controller.porter_buttons.status, "fault")
    self.assertTrue(self.controller.porter_buttons.fault)
    self.assertEqual((self.controller.porter_buttons.requests, self.controller.porter_buttons.acks), (1, 0))

  def test_no_template_no_frame_and_pcm_policy(self):
    self.cs.clu11 = None
    self.assertEqual(self.tick(0), [])
    self.setUp()
    self.controller.speed_from_pcm = 1
    self.assertEqual(self.tick(0), [])

  def test_fractional_target_jitter_does_not_reach_packer(self):
    for frame, target in enumerate((50.49, 50.51, 50.7, 49.49, 49.51, 49.2)):
      self.cc.hudControl.setSpeed = target / 3.6
      self.assertEqual(self.tick(frame * 2), [])
    self.assertEqual(self.controller.porter_buttons.requests, 0)
    self.cc.hudControl.setSpeed = 49 / 3.6
    self.assertEqual(self.tick(20), [2])

  def test_main_auto_set_reaches_packer_and_stops_on_brake(self):
    self.cc.enabled = False
    self.cc.latActive = True
    self.controller.porter_main_params.get_bool = lambda key: True
    self.controller.CP.safetyConfigs = [NS(safetyParam=9217)]
    self.cs.out.cruiseState.enabled = False
    self.cs.out.cruiseState.speed = 0
    self.cc.cruiseControl.resume = True
    self.cs.main_buttons = [1]
    self.assertEqual(self.tick(0), [])
    self.cs.main_buttons = [0]
    outputs = []
    for frame in range(1, 60):
      # A fresh pedal release is required even with lateral control active.
      self.cs.out.gasPressed = 20 <= frame < 51
      outputs.extend((frame, value) for value in self.tick(frame))
    self.assertEqual(outputs[:7], [(51, 2), (52, 2), (53, 2), (54, 2), (55, 2), (56, 2), (57, 0)])
    self.cs.out.brakePressed = True
    self.tick(60)
    self.cs.out.brakePressed = False
    for frame in range(61, 200):
      self.assertEqual(self.tick(frame), [])

  def test_cancel_owns_bus_until_off_and_blocks_speed_and_auto_set(self):
    self.cc.cruiseControl.cancel = True
    self.cc.cruiseControl.resume = True
    outputs = []
    for frame in range(160):
      outputs.extend(self.tick(frame))
    self.assertTrue(outputs)
    self.assertTrue(all(b in (0, 4) for b in outputs))
    self.assertGreater(self.controller.porter_cancel_buttons.requests, 1)
    self.cs.out.cruiseState.enabled = False
    self.cc.cruiseControl.cancel = False
    self.cc.cruiseControl.resume = False
    for frame in range(160, 200):
      self.assertTrue(all(b == 0 for b in self.tick(frame)))

  def test_main_standby_gas_release_sets_at_current_speed(self):
    self.controller.porter_main_params.get_bool = lambda key: True
    self.controller.CP.safetyConfigs = [NS(safetyParam=9217)]
    self.cs.out.cruiseState.enabled = False
    self.cc.enabled = False
    self.cc.latActive = True
    self.cc.cruiseControl.resume = True
    self.cs.main_buttons = [1]
    self.cs.out.gasPressed = True
    self.assertEqual(self.tick(0), [])
    self.cs.main_buttons = [0]
    for frame in range(1, 100):
      self.assertEqual(self.tick(frame), [])
    self.cs.out.gasPressed = False
    self.assertEqual(self.tick(100), [2])

  def test_production_pair_rejects_low_wheels_without_queuing_later_set(self):
    from opendbc.car.hyundai.porter_main_set import PorterMainSet
    self.controller.porter_main_set = PorterMainSet(two_press=True)
    self.controller.porter_main_params.get_bool = lambda key: True
    self.controller.CP.safetyConfigs = [NS(safetyParam=15361)]
    self.cs.out.cruiseState.enabled = False
    self.cc.enabled, self.cc.latActive = False, True
    starts = []
    for frame in range(450):
      speed, cluster = (29.5, 32.) if frame < 102 else (32., 34.)
      self.cs.out.vEgo = speed/3.6
      self.cs.out.vEgoCluster = cluster/3.6
      self.cs.out.wheelSpeeds = NS(fl=speed/3.6, rr=speed/3.6)
      self.cs.main_buttons = [int(frame < 2)]
      self.cs.out.gasPressed = 20 <= frame < 100 or 300 <= frame < 400
      self.cc.cruiseControl.resume = not self.cs.out.gasPressed
      before = self.controller.porter_main_set.requests
      self.controller.frame = frame
      self.cs.cp._last_update_nanos = 1_000_000_000 + frame * 10_000_000
      self.cs.cp.ts_nanos['CLU11']['counter'] = 1_000_000_000 + (frame // 2) * 20_000_000
      self.cs.clu11['CF_Clu_AliveCnt1'] = frame // 2 % 16
      self.function(self.controller, self.cc, self.cs, True)
      if before != self.controller.porter_main_set.requests:
        starts.append(frame)
    self.assertEqual(starts, [400, 414])

  def test_log552_dashboard31_wheels29_set_reaches_real_controller_packer(self):
    self.controller.porter_main_params.get_bool = lambda key: True
    self.controller.CP.safetyConfigs = [NS(safetyParam=11265)]
    self.cs.out.cruiseState.enabled = False
    self.cs.out.vEgo = 29/3.6
    self.cs.out.vEgoCluster = 31.5/3.6
    self.cs.out.wheelSpeeds = NS(fl=29/3.6, rr=29/3.6)
    self.cc.enabled, self.cc.latActive = False, True
    self.cc.cruiseControl.resume = True
    self.cs.main_buttons = [1]
    self.cs.out.gasPressed = True
    self.assertEqual(self.tick(0), [])
    self.cs.main_buttons = [0]
    for frame in range(1, 100):
      self.assertEqual(self.tick(frame), [])
    self.cs.out.gasPressed = False
    self.assertEqual(self.tick(100), [2])
    self.cs.out.wheelSpeeds.rr = 20/3.6
    self.assertEqual(self.tick(101), [0])

  def test_log553_complete_set_pulse_survives_dashboard_lag(self):
    self.controller.porter_main_params.get_bool = lambda key: True
    self.controller.CP.safetyConfigs = [NS(safetyParam=11265)]
    self.cs.out.cruiseState.enabled = False
    self.cs.out.vEgo = 54/3.6
    self.cs.out.vEgoCluster = 58.25/3.6
    self.cs.out.wheelSpeeds = NS(fl=54.125/3.6, rr=54.15625/3.6)
    self.cc.enabled, self.cc.latActive = False, True
    self.cc.cruiseControl.resume = True
    self.cs.main_buttons = [1]
    self.cs.out.gasPressed = True
    self.tick(0)
    self.cs.main_buttons = [0]
    for frame in range(1, 100):
      self.tick(frame)
    self.cs.out.gasPressed = False
    output = []
    for frame in range(100, 107):
      if frame == 104:
        self.cs.out.wheelSpeeds.rr = 53.15625/3.6
      output.extend(self.tick(frame))
    self.assertEqual(output, [2]*6+[0])

  def test_inactive_standby_sends_only_for_fresh_pedal_releases(self):
    self.controller.porter_main_params.get_bool = lambda key: True
    self.controller.CP.safetyConfigs = [NS(safetyParam=11265)]
    self.cs.out.cruiseState.enabled = False
    self.cs.out.wheelSpeeds = NS(fl=50/3.6, rr=50/3.6)
    self.cc.enabled, self.cc.latActive = False, False
    self.cc.cruiseControl.resume = True
    self.cs.main_buttons = [1]
    self.tick(0)
    self.cs.main_buttons = [0]
    starts = []
    for frame in range(1, 700):
      self.cs.out.gasPressed = 100 <= frame < 130 or 300 <= frame < 330 or 500 <= frame < 530
      was = self.controller.porter_main_set.pressing
      output = self.tick(frame)
      if 2 in output and not was:
        starts.append(frame)
    self.assertEqual(starts, [130,530])

  def test_production_constructor_and_message_path_use_one_pedal_press(self):
    from opendbc.car.hyundai.porter_main_set import PorterMainSet
    from opendbc.car.hyundai.porter import PORTER_PEDAL_SET_MIN_HOLD_S
    tree = ast.parse((Path(__file__).resolve().parents[1] / "carcontroller.py").read_text())
    assignment = next(n for n in ast.walk(tree) if isinstance(n, ast.Assign) and
                      isinstance(n.targets[0], ast.Attribute) and n.targets[0].attr == 'porter_main_set')
    for profile, engage_at, expected in ((15361,None, [(120,2),(122,2),(124,2),(126,0)]),
                                         (15361,123, [(120,2),(122,2),(124,0)]),
                                         (15489,None, [(120,2),(122,2),(124,2),(126,2),(128,2),(130,2),(132,0)]),
                                         (15489,123, [(120,2),(122,2),(124,0)])):
      with self.subTest(engage_at=engage_at):
        self.setUp()
        self.controller.CP.safetyConfigs = [NS(safetyParam=profile)]
        exec(compile(ast.Module(body=[assignment], type_ignores=[]), 'actual_main_set_constructor', 'exec'),
             dict(self=self.controller, CP=self.controller.CP, PorterMainSet=PorterMainSet,
                  PORTER_PEDAL_SET_MIN_HOLD_S=PORTER_PEDAL_SET_MIN_HOLD_S))
        self.controller.porter_main_params = NS(get_bool=lambda key: True)
        self.cs.out.wheelSpeeds = NS(fl=50/3.6, rr=50/3.6)
        self.cc.hudControl.setSpeed = 50/3.6
        outputs = []
        for frame in range(180):
          stock = engage_at is not None and frame >= engage_at
          gas = 20 <= frame < 120
          self.controller.frame = frame
          self.cs.cp._last_update_nanos = 1_000_000_000 + frame * 10_000_000
          self.cs.cp.ts_nanos['CLU11']['counter'] = 1_000_000_000 + (frame // 2) * 20_000_000
          self.cs.clu11['CF_Clu_AliveCnt1'] = frame // 2 % 16
          self.cs.clu11['CF_Clu_CruiseSwMain'] = int(frame < 2)
          self.cs.main_buttons = [int(frame < 2)]
          self.cs.out.gasPressed = gas
          self.cs.out.cruiseState.enabled = stock
          self.cs.out.cruiseState.speed = 50/3.6 if stock else 0
          self.cc.enabled = stock
          self.cc.cruiseControl.resume = not stock and not gas
          outputs.extend((frame,b) for b in self.function(self.controller,self.cc,self.cs,True))
        self.assertEqual(outputs, expected)
        self.assertEqual(self.controller.porter_main_set.requests, 1)
        self.assertEqual(self.controller.porter_main_set.pair_remaining, 0)

  def test_option_off_or_non_set_profile_does_not_transmit_on_pedal_release(self):
    for option, profile in ((False,1025),(True,1025),(False,15361)):
      with self.subTest(option=option,profile=profile):
        self.setUp()
        self.controller.porter_main_params = NS(get_bool=lambda key,value=option: value)
        self.controller.CP.safetyConfigs = [NS(safetyParam=profile)]
        self.cs.out.cruiseState.enabled = False
        self.cs.out.wheelSpeeds = NS(fl=50/3.6,rr=50/3.6)
        self.cc.enabled = False
        self.cc.cruiseControl.resume = True
        outputs = []
        for frame in range(180):
          self.cs.out.gasPressed = 20 <= frame < 100
          self.cs.main_buttons = [int(frame < 2)]
          outputs.extend(self.tick(frame))
        self.assertEqual(outputs, [])
        self.assertEqual(self.controller.porter_main_config_status[:2], (option,profile != 1025))

  def test_dispatch_age_rejects_stale_batches_without_queueing_old_pedal_release(self):
    from opendbc.car.hyundai.porter_main_set import PorterMainSet
    for mode, expected in (
      ('timely', [(100,2),(102,2),(104,2),(106,0)]),
      ('late', []),
      ('late_after_start', [(100,2),(106,0)]),
      ('recover_in_window', [(102,2),(104,2),(106,2),(108,0)]),
      ('recover_after_window', []),
      ('future_timestamp', []),
    ):
      with self.subTest(mode=mode):
        self.setUp()
        self.controller.CP.safetyConfigs = [NS(safetyParam=15361)]
        self.controller.porter_main_set = PorterMainSet(two_press=True,single_press=True)
        self.controller.porter_main_params = NS(get_bool=lambda key: True)
        self.cs.out.wheelSpeeds = NS(fl=50/3.6,rr=50/3.6)
        self.cs.out.cruiseState.enabled = False
        self.cc.enabled = False
        outputs = []
        for frame in range(180):
          self.controller.frame = frame
          current = 1_000_000_000 + frame * 10_000_000
          self.cs.cp._last_update_nanos = current
          timestamp = 1_000_000_000 + (frame // 2) * 20_000_000
          self.cs.cp.ts_nanos['CLU11']['counter'] = timestamp
          self.cs.clu11['CF_Clu_AliveCnt1'] = frame // 2 % 16
          self.cs.clu11['CF_Clu_CruiseSwMain'] = int(frame < 2)
          self.cs.main_buttons = [int(frame < 2)]
          gas = 20 <= frame < 100
          self.cs.out.gasPressed = gas
          self.cc.cruiseControl.resume = not gas
          timely = (mode == 'timely' or mode == 'late_after_start' and frame <= 100 or
                    mode == 'recover_in_window' and frame >= 102 or
                    mode == 'recover_after_window' and frame >= 112)
          sample_now = current + (4_000_000 if timely else 12_000_000)
          if mode == 'future_timestamp':
            sample_now = timestamp - 1
          outputs.extend((frame,b) for b in self.function(self.controller,self.cc,self.cs,True,
                                                         apply_now_nanos=sample_now))
        self.assertEqual(outputs, expected)


if __name__ == "__main__":
  unittest.main()


def test_classic_porter_startup_bit_never_enables_canfd_kick():
  from opendbc.car.hyundai.values import HyundaiSafetyFlags

  for profile in (58369, 60417):
    cp = NS(carFingerprint='HYUNDAI_PORTER_II_EV', safetyConfigs=[NS(safetyParam=profile)])
    assert profile & HyundaiSafetyFlags.CANFD_BLINKER_KICK
    assert not HyundaiSafetyFlags.kick_enabled(cp)
  cp = NS(carFingerprint='HYUNDAI_IONIQ_5_PE', safetyConfigs=[NS(safetyParam=HyundaiSafetyFlags.CANFD_BLINKER_KICK)])
  assert HyundaiSafetyFlags.kick_enabled(cp)
