"""Exercise the production C hook; never connects to a vehicle."""
import unittest

from hyundai_porter2_testlib import data, init, lib, packet, seed


class TestPorter2Safety(unittest.TestCase):
  def prime(self, main=True, pedal=True, profile=47233, offset=21000):
    init(profile)
    self.offset, self.tick = offset, 120
    self.raw = dict(speed=40, gas=False, main=False, target=0)
    for tick in range(121):
      lib.set_timer((offset + tick * 10000) & 0xFFFFFFFF)
      if tick % 2 == 0:
        seed(counter=tick // 2, speed=40, main=main and tick == 0, gas=pedal and 20 <= tick < 120)

  def advance(self, tick, **changes):
    for current in range(self.tick + 1, tick + 1):
      if current == tick:
        self.raw.update(changes)
      lib.set_timer((self.offset + current * 10000) & 0xFFFFFFFF)
      if current % 2 == 0:
        seed(counter=current // 2, **self.raw)
    self.tick = tick

  def tx(self, tick, button=2, **changes):
    self.advance(tick, **changes)
    return lib.safety_tx_hook(packet(0x4F1, data(0x4F1, button=button, counter=tick // 2 + 1)))

  def test_dedicated_profiles_are_valid_and_cannot_mix_with_other_flags(self):
    for profile in (32769, 47233):
      init(profile)
      for flag in (2, 4, 8, 16, 32, 64, 256, 512, 1024, 16384):
        lib.set_safety_hooks(8, profile | flag)
        lib.init_tests()
        self.assertFalse(lib.safety_config_valid(), (profile, flag))

  def test_standby_permission_does_not_exist_in_the_normal_porter_profile(self):
    self.prime(profile=32769)
    self.assertFalse(self.tx(120))

  def test_single_press_has_six_frame_limit_and_no_second_press(self):
    for offset in (21000, (1 << 32) - 1_100_000):
      self.prime(offset=offset)
      for tick in range(120, 132, 2):
        self.assertTrue(self.tx(tick), (offset, tick))
        self.assertFalse(lib.get_controls_allowed())
      self.assertFalse(self.tx(132))
      self.assertTrue(self.tx(134, button=0))
      self.assertFalse(self.tx(142))
      self.assertFalse(self.tx(450))

  def test_elapsed_limit_does_not_depend_on_frame_count(self):
    self.prime()
    self.assertTrue(self.tx(120))
    self.assertFalse(self.tx(132))

  def test_physical_main_and_new_pedal_cycle_are_both_required(self):
    for main, pedal in ((False, True), (True, False)):
      self.prime(main=main, pedal=pedal)
      self.assertFalse(self.tx(120))

  def test_driver_overrides_abort_the_press(self):
    for change in ({'brake': True}, {'gas': True}, {'main': True}, {'button': 4},
                   {'drive': False}, {'hold': True}, {'park': True}):
      self.prime()
      self.assertTrue(self.tx(120))
      self.advance(122, **change)
      self.assertFalse(self.tx(124), change)

  def test_all_three_speeds_enforce_the_ecu_floor(self):
    for change in ({'cluster_speed': 29.9}, {'speed_fl': 29.9}, {'speed_rr': 29.9},
                   {'cluster_metric': False}):
      self.prime()
      self.advance(122, **change)
      self.assertFalse(self.tx(122), change)

  def test_bad_parity_wrong_counter_and_reused_sample_are_rejected(self):
    self.prime()
    self.assertTrue(self.tx(120))
    self.assertFalse(lib.safety_tx_hook(packet(0x4F1, data(0x4F1, button=2, counter=61))))
    self.advance(122)
    self.assertFalse(lib.safety_tx_hook(packet(0x4F1, data(0x4F1, button=2, counter=63))))
    self.assertTrue(self.tx(122))
    self.advance(124)
    invalid = bytearray(data(0x4F1, button=2, counter=63))
    invalid[0] ^= 32
    self.assertFalse(lib.safety_tx_hook(packet(0x4F1, invalid)))

  def test_stale_sample_does_not_allow_late_set(self):
    self.prime()
    # Panda keeps the source's 100 ms input age limit; Rust separately
    # enforces the stricter 8 ms dispatch window before sending a SET.
    lib.set_timer(self.offset + 131 * 10000)
    self.assertFalse(lib.safety_tx_hook(packet(0x4F1, data(0x4F1, button=2, counter=61))))

  def test_ordinary_set_res_require_stock_cruise_and_no_brake(self):
    for button in (1, 2):
      self.prime(profile=32769)
      self.assertFalse(self.tx(120, button=button))
      self.advance(122, button=2, target=40)
      self.advance(124, button=0)
      self.assertTrue(lib.get_controls_allowed())
      for tick in (124, 126, 128):
        self.assertTrue(self.tx(tick, button=button))
      self.assertTrue(self.tx(130, button=0))
      self.advance(132, brake=True)
      self.assertFalse(self.tx(132, button=button))

  def test_no_direct_longitudinal_actuation_or_radar_disable(self):
    self.prime()
    for address, size in ((0x420, 8), (0x421, 8), (0x389, 8), (0x200, 6), (0x7D0, 8)):
      for bus in (0, 1, 2):
        self.assertFalse(lib.safety_tx_hook(packet(address, bytes(size), bus)), (address, bus))

  def test_cancel_is_allowed_after_stock_engagement_and_brake(self):
    self.prime()
    self.advance(122, button=2, target=40)
    self.advance(124, button=0, brake=True)
    self.assertTrue(self.tx(124, button=4))
    self.assertFalse(self.tx(126, button=1))

  def test_classic_cgw_flag_is_not_a_porter_permission(self):
    self.assertEqual(lib.set_safety_hooks(8, 1025), 0)
    lib.init_tests()
    lib.set_timer(1000)
    seed()
    # The regular CGW profile still requires SCC12. All zeroes encode an
    # inactive cruise state with counter zero and a valid nibble checksum.
    self.assertFalse(lib.safety_config_valid())
    self.assertTrue(lib.safety_rx_hook(packet(0x421, bytes(8))))
    self.assertTrue(lib.safety_config_valid())
    self.assertFalse(lib.get_controls_allowed())
    self.assertFalse(lib.safety_tx_hook(packet(0x4F1, data(0x4F1, button=2, counter=1))))
