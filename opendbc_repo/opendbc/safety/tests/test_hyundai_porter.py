import unittest
from hyundai_porter_testlib import lib, packet, data, rx, seed, init, engage


class TestNativePorter(unittest.TestCase):
    # Match the production Porter allowlist for cross-profile TX checks.
    TX_MSGS = [[0x340, 0], [0x4F1, 0], [0x485, 0]]

    def test_opt_in_fourth_deceleration_request_passes_unchanged_native_limits(self):
        from opendbc.car.hyundai.porter import PorterCruiseButtons

        init(15489)
        lib.set_timer(2000)
        seed(counter=1, target=58, speed=58, button=2)
        self.assertTrue(lib.get_controls_allowed())
        pulse = PorterCruiseButtons()
        positive = []
        for tick in range(1200):
            lib.set_timer(3000 + tick * 10000)
            counter = tick // 2 + 2
            if tick % 2 == 0:
                seed(counter=counter, target=58, speed=58)
            button = pulse.update(tick * .01, 47, 58, counter, enabled=True,
                                  stock_enabled=True, decel_recovery=True,
                                  retry_limit=2, press_seconds=.06, gap_seconds=.25)
            if button is not None:
                self.assertTrue(lib.safety_tx_hook(packet(
                    0x4f1, data(0x4f1, button=button, counter=counter + 1, speed=58))))
                if button:
                    positive.append(button)
        self.assertEqual(pulse.requests, 4)
        self.assertEqual(positive, [2] * 12)
        self.assertTrue(pulse.retry_exhausted)

    def test_driver_release_matches_native_envelope_across_both_directions(self):
        from types import SimpleNamespace as NS
        from opendbc.car.hyundai.porter_steering import apply_porter_steer_torque_limits

        for sign in (-1, 1):
            for magnitude in (10, 100, 250, 339, 409):
                for driver in (51, 100, 130, 144, 180, 207, 300, 500):
                    for down in (1, 4, 5, 10):
                        with self.subTest(sign=sign, last=magnitude, driver=driver, down=down):
                            init(15361)
                            last = sign * magnitude
                            lib.set_desired_torque_last(last)
                            lib.set_rt_torque_last(last)
                            lib.set_torque_driver(-sign * driver, -sign * driver)
                            limits = NS(STEER_MAX=409, STEER_DELTA_UP=3, STEER_DELTA_DOWN=down,
                                        STEER_DRIVER_ALLOWANCE=50, STEER_DRIVER_FACTOR=1, STEER_DRIVER_MULTIPLIER=2)
                            torque = apply_porter_steer_torque_limits(sign * 409, last, -sign * driver, limits)
                            payload = ((1024 + torque) << 16 | (1 << 27)).to_bytes(8, 'little')
                            self.assertTrue(lib.safety_tx_hook(packet(0x340, payload)), torque)

    def test_driver_override_and_return_pass_native_limits_with_slow_release_settings(self):
        from types import SimpleNamespace as NS
        from opendbc.car.hyundai.porter_steering import apply_porter_steer_torque_limits

        for sign in (-1, 1):
            for down in (1, 4, 5, 7, 10, 20):
                with self.subTest(sign=sign, down=down):
                    init(15361)
                    last = sign * 339
                    lib.set_desired_torque_last(last)
                    lib.set_rt_torque_last(last)
                    samples = [-sign * v for v in (144, 177, 186, 191, 203, 207)]
                    limits = NS(STEER_MAX=409, STEER_DELTA_UP=3, STEER_DELTA_DOWN=down,
                                STEER_DRIVER_ALLOWANCE=50, STEER_DRIVER_FACTOR=1, STEER_DRIVER_MULTIPLIER=2)
                    for tick, driver in enumerate([207, 215, 300, 400, 500] + [500] * 45 + [0] * 180):
                        lib.set_timer(2000 + tick * 10000)
                        seed(counter=tick + 1)
                        driver *= -sign
                        samples = samples[1:] + [driver]
                        lib.set_torque_driver(min(samples), max(samples))
                        torque = apply_porter_steer_torque_limits(sign * 409, last, driver, limits)
                        payload = ((1024 + torque) << 16 | (1 << 27)).to_bytes(8, 'little')
                        self.assertTrue(lib.safety_tx_hook(packet(0x340, payload)), (tick, driver, torque))
                        last = torque
                    self.assertEqual(last, sign * 409)

    def test_actual_controller_yields_without_starting_a_native_rejection_chain(self):
        import ast
        from pathlib import Path
        from types import SimpleNamespace as NS
        from opendbc.car import apply_driver_steer_torque_limits
        from opendbc.car.hyundai.porter_steering import apply_porter_steer_torque_limits

        path = Path(__file__).parents[2] / 'car/hyundai/carcontroller.py'
        tree = ast.parse(path.read_text())
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'CarController')
        update = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'update')
        start = next(i for i, n in enumerate(update.body) if isinstance(n, ast.Assign) and
                     any(isinstance(t, ast.Name) and t.id == 'new_torque' for t in n.targets))
        end = next(i for i in range(start, len(update.body)) if isinstance(update.body[i], ast.Assign) and
                   'self.angle_limit_counter' in ast.unparse(update.body[i].targets))
        code = compile(ast.Module(body=update.body[start:end], type_ignores=[]), str(path), 'exec')
        for sign in (-1, 1):
            with self.subTest(sign=sign):
                init(15361)
                lib.set_desired_torque_last(sign * 339)
                lib.set_rt_torque_last(sign * 339)
                lib.set_torque_driver(144, 207) if sign < 0 else lib.set_torque_driver(-207, -144)
                limits = NS(STEER_MAX=409, STEER_DELTA_UP=3, STEER_DELTA_DOWN=5,
                            STEER_DRIVER_ALLOWANCE=50, STEER_DRIVER_FACTOR=1, STEER_DRIVER_MULTIPLIER=2)
                env = {
                    'self': NS(CP=NS(carFingerprint='porter'), params=limits, apply_torque_last=sign * 339),
                    'actuators': NS(torque=sign), 'CS': NS(out=NS(steeringTorque=-sign * 207)),
                    'CAR': NS(HYUNDAI_PORTER_II_EV='porter'),
                    'apply_driver_steer_torque_limits': apply_driver_steer_torque_limits,
                    'apply_porter_steer_torque_limits': apply_porter_steer_torque_limits,
                }
                exec(code, env)
                torque = env['apply_torque']
                payload = ((1024 + torque) << 16 | (1 << 27)).to_bytes(8, 'little')
                self.assertTrue(lib.safety_tx_hook(packet(0x340, payload)), torque)
                self.assertEqual(torque, sign * 329)
                env['self'].CP.carFingerprint = 'other'
                exec(code, env)
                self.assertEqual(env['apply_torque'], sign * 334)

    def test_pedal_profile_cannot_replace_porter_stock_gas_after_reinitialization(self):
        for param in (1025, 9217, 11265, 15361, 25601, 58369, 60417):
            with self.subTest(param=param):
                self.assertEqual(lib.set_safety_hooks(8, 0x6005), 0)
                lib.init_tests()
                init(param)
                self.assertTrue(rx(0x371, gas=True))
                self.assertTrue(lib.get_gas_pressed_prev())
                self.assertTrue(rx(0x371, gas=False))
                self.assertFalse(lib.get_gas_pressed_prev())
                self.assertFalse(lib.safety_tx_hook(packet(0x200, bytes(6))))

    def test_porter_large_angle_request_cuts_respect_native_safety(self):
        from opendbc.car import common_fault_avoidance
        from opendbc.car.hyundai.porter import porter_steer_request_frames

        for configured in (0, 87, 89, 100):
            with self.subTest(configured=configured):
                engage()
                counter = 0
                cuts = 0
                for frame in range(500):
                    lib.set_timer(13000 + frame * 10000)
                    seed(counter=frame + 3, target=31)
                    counter, request = common_fault_avoidance(frame >= 100, True, counter,
                                                              porter_steer_request_frames(configured), 2)
                    torque = min(100, (frame + 1) * 3)
                    payload = ((1024 + torque) << 16 | (int(request) << 27)).to_bytes(8, 'little')
                    self.assertTrue(lib.safety_tx_hook(packet(0x340, payload)), (configured, frame))
                    cuts += not request
                self.assertGreaterEqual(cuts, 4)

    def test_fresh_stock_cruise_allows_speed_buttons(self):
        engage()
        for button in (1, 2):
            self.assertTrue(lib.safety_tx_hook(packet(0x4f1, data(0x4f1, button=button))))

    def test_both_button_retry_slots_pass_native_safety_with_fresh_inputs(self):
        from opendbc.car.hyundai.porter import PorterCruiseButtons

        for delay in (0, .01):
            for target, expected_button in ((55, 1), (45, 2)):
                with self.subTest(delay=delay, target=target):
                    engage()
                    pulse = PorterCruiseButtons()
                    pulse.retry_sample_delay = delay
                    outputs = []
                    for tick in range(16):
                        lib.set_timer(13000 + tick * 10000)
                        counter = tick // 2 + 3
                        if tick % 2 == 0:
                            seed(target=50, counter=counter)
                        button = pulse.update(tick * .01, target, 50, counter,
                                              enabled=True)
                        if button is not None:
                            outputs.append((tick, button))
                            self.assertTrue(lib.safety_tx_hook(packet(
                                0x4f1, data(0x4f1, button=button, counter=counter + 1))))
                    offset = 1 if delay else 0
                    self.assertEqual(outputs, [(offset, expected_button),
                                               (offset + 2, expected_button),
                                               (offset + 4, expected_button),
                                               (offset + 6, 0), (offset + 8, 0)])

    def test_below_stock_floor_does_not_enable_controls(self):
        init()
        seed(button=2, target=5)
        self.assertFalse(lib.get_controls_allowed())
        for button in (1, 2):
            self.assertFalse(lib.safety_tx_hook(packet(0x4f1, data(0x4f1, button=button))))

    def test_recovered_target_can_send_res_while_vehicle_remains_above_stock_speed(self):
        from opendbc.car.hyundai.porter import PorterCruiseButtons, PorterLeadTracker
        init(60417)
        lib.set_timer(2000)
        seed(counter=1, button=2, speed=63.6, cluster_speed=68.25)
        lib.set_timer(4000)
        seed(counter=2, target=64, speed=63.6, cluster_speed=68.25)
        self.assertTrue(lib.get_controls_allowed())
        pulse, lead = PorterCruiseButtons(), PorterLeadTracker()
        emitted = []
        for tick in range(50):
            lib.set_timer(21000 + tick * 10000)
            counter = tick // 2 + 3
            stock = 64 if tick < 2 or tick >= 32 else 63
            if tick % 2 == 0:
                seed(counter=counter, target=stock, speed=63.6, cluster_speed=68.25)
            target = 60 if tick < 6 else stock
            if tick >= 30:
                target = lead.update(tick*.01, 68.3, stock, 63.6/3.6, 44.22, -.082, 3,
                                     gap_time_s=2., reaction_s=6.)
            button = pulse.update(tick*.01, target, stock, counter, enabled=True,
                                  acceleration_ready=lead.recovery_ready)
            if button is not None:
                self.assertTrue(lib.safety_tx_hook(packet(0x4f1, data(0x4f1, button=button, counter=counter+1))),
                                (tick, button))
                emitted.append((tick, button))
        self.assertEqual(next(t for t,b in emitted if b == 1), 30)
        self.assertEqual(emitted[:3], [(0,2),(2,0),(4,0)])
        self.assertEqual(pulse.acks, 2)

    def test_no_engagement_or_resume_from_transmit(self):
        init()
        for button in (1, 2):
            self.assertFalse(lib.safety_tx_hook(packet(0x4f1, data(0x4f1, button=button))))
        self.assertFalse(lib.get_controls_allowed())

    def test_explicit_release_does_not_require_engagement(self):
        init()
        self.assertTrue(lib.safety_tx_hook(packet(0x4f1, data(0x4f1, button=0))))
        main = bytearray(data(0x4f1, button=0));main[0] |= 8
        self.assertFalse(lib.safety_tx_hook(packet(0x4f1, main)))

    def test_positive_target_without_recent_button_cannot_enable(self):
        init()
        for i in range(12):
            seed(counter=i+1)
        seed(counter=13, target=50)
        self.assertFalse(lib.get_controls_allowed())

    def test_delayed_target_within_one_second_of_physical_set_enables(self):
        init()
        lib.set_timer(2000)
        seed(counter=1, button=2)
        for i in range(20):
            lib.set_timer(22000 + i * 20000)
            seed(counter=i + 2)
        self.assertFalse(lib.get_controls_allowed())
        lib.set_timer(500000)
        seed(counter=6, target=31)
        self.assertTrue(lib.get_controls_allowed())

    def test_physical_set_rearms_buttons_when_cruise_is_already_active(self):
        init()
        lib.set_timer(2000)
        seed(counter=1, target=50)
        self.assertFalse(lib.get_controls_allowed())
        lib.set_timer(3000)
        seed(counter=2, target=50, button=2)
        self.assertTrue(lib.get_controls_allowed())
        self.assertTrue(lib.safety_tx_hook(packet(0x4f1, data(0x4f1, button=1))))

    def test_brake_parking_hold_and_gear_block(self):
        for address, changes in ((0x394, {'brake':True}), (0x394, {'park':True}),
                                 (0x507, {'hold':True}), (0x372, {'drive':False})):
            engage()
            self.assertTrue(rx(address, counter=3, **changes))
            for button in (1, 2):
                self.assertFalse(lib.safety_tx_hook(packet(0x4f1, data(0x4f1, button=button))))

    def test_gas_blocks_buttons_even_if_steering_allowed(self):
        engage()
        lib.set_alternative_experience(1)
        rx(0x371, target=31, gas=True)
        self.assertFalse(lib.safety_tx_hook(packet(0x4f1, data(0x4f1, button=1))))

    def test_age_limit_blocks_buttons_before_one_second_tick(self):
        engage()
        lib.set_timer(104001)
        self.assertFalse(lib.safety_tx_hook(packet(0x4f1, data(0x4f1, button=1))))

    def test_crc_corruption_blocks(self):
        for addr in (0x394, 0x386):
            engage()
            payload=bytearray(data(addr, counter=3));payload[0]^=1
            self.assertFalse(lib.safety_rx_hook(packet(addr,payload)))
            self.assertFalse(lib.safety_tx_hook(packet(0x4f1,data(0x4f1,button=2))))

    def test_zero_invalid_target_and_manual_cancel(self):
        for value in (0, 1, 4, 161, 255):
            engage();rx(0x371,target=value)
            self.assertFalse(lib.get_controls_allowed())
        engage();rx(0x4f1,button=4,counter=3)
        self.assertFalse(lib.get_controls_allowed())

    def test_no_acceleration_diagnostic_wrong_bus_or_main(self):
        engage()
        for addr in (0x420,0x421,0x50a,0x389,0x38d,0x7d0):
            self.assertFalse(lib.safety_tx_hook(packet(addr,bytes(8))))
        self.assertFalse(lib.safety_tx_hook(packet(0x4f1,data(0x4f1,button=1),bus=2)))
        main=bytearray(data(0x4f1,button=1));main[0]|=8
        self.assertFalse(lib.safety_tx_hook(packet(0x4f1,main)))

    def test_missing_packet_never_allows(self):
        for missing in (0x371,0x394,0x386,0x4f1,0x372,0x507):
            lib.set_safety_hooks(8,1025);lib.init_tests();lib.set_timer(1000)
            for addr in (0x386,0x394,0x4f1,0x372,0x507,0x371):
                if addr!=missing:rx(addr,button=2,target=31)
            self.assertFalse(lib.safety_config_valid())
            self.assertFalse(lib.safety_tx_hook(packet(0x4f1,data(0x4f1,button=1))))

    def test_conflicting_modes_fail_closed(self):
        from opendbc.car.hyundai.values import HyundaiSafetyFlags

        for param in (1024, 1025 | 2, 1025 | 4, 1025 | 8, 1025 | 2048, 1025 | HyundaiSafetyFlags.CLU11_CRUISE_BUTTONS):
            lib.set_safety_hooks(8,param);lib.init_tests()
            self.assertFalse(lib.safety_tx_hook(packet(0x4f1,data(0x4f1,button=1))))

    def test_frozen_counter_blocks(self):
        engage()
        for _ in range(6):
            rx(0x394, counter=2)
        self.assertFalse(lib.safety_tx_hook(packet(0x4f1,data(0x4f1,button=2))))

    def test_steering_limits_are_enforced_for_porter(self):
        engage()
        excessive = ((1024+1000) << 16 | (1 << 27)).to_bytes(8,'little')
        self.assertFalse(lib.safety_tx_hook(packet(0x340,excessive)))

    def test_brake_release_does_not_auto_reenable(self):
        engage()
        rx(0x394, brake=True, counter=3)
        rx(0x394, brake=False, counter=4)
        rx(0x371, target=31)
        self.assertFalse(lib.get_controls_allowed())
        self.assertFalse(lib.safety_tx_hook(packet(0x4f1,data(0x4f1,button=1))))

    def test_other_hyundai_mode_still_expects_scc(self):
        lib.set_safety_hooks(8,1)
        lib.init_tests()
        lib.set_timer(1000)
        seed(button=2,target=50)
        self.assertFalse(lib.safety_config_valid())
        self.assertFalse(lib.get_controls_allowed())


if __name__=='__main__':unittest.main()
