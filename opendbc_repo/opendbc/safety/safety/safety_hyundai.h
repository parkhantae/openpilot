#pragma once

#include "safety_declarations.h"
#include "safety_hyundai_common.h"
#include "safety_hyundai_porter_pair.h"
#include "safety_pedal_interceptor.h"

#define HYUNDAI_LIMITS(steer, rate_up, rate_down) { \
  .max_steer = (steer), \
  .max_rate_up = (rate_up), \
  .max_rate_down = (rate_down), \
  .max_rt_delta = 112, \
  .max_rt_interval = 250000, \
  .driver_torque_allowance = 50, \
  .driver_torque_multiplier = 2, \
  .type = TorqueDriverLimited, \
   /* the EPS faults when the steering angle is above a certain threshold for too long. to prevent this, */ \
   /* we allow setting CF_Lkas_ActToi bit to 0 while maintaining the requested torque value for two consecutive frames */ \
  .min_valid_request_frames = 89, \
  .max_invalid_request_frames = 2, \
  .min_valid_request_rt_interval = 810000,  /* 810ms; a ~10% buffer on cutting every 90 frames */ \
  .has_steer_req_tolerance = true, \
}

extern const LongitudinalLimits HYUNDAI_LONG_LIMITS;
const LongitudinalLimits HYUNDAI_LONG_LIMITS = {
  .max_accel = 250,   // 1/100 m/s2
  .min_accel = -400,  // 1/100 m/s2
};

static const CanMsg HYUNDAI_TX_MSGS[] = {
  {0x340, 0, 8}, // LKAS11 Bus 0
  {0x4F1, 0, 4}, // CLU11 Bus 0
  {0x485, 0, 8}, // LFAHDA_MFC Bus 0
  {593, 2, 8},                              // MDPS12, Bus 2
  {1056, 0, 8},                             // SCC11, Bus 0
  {1057, 0, 8},                             // SCC12, Bus 0
  {1290, 0, 8},                             // SCC13, Bus 0
  {905, 0, 8},                              // SCC14, Bus 0
  {909, 0, 8},                              // FCA11 Bus 0
  {1155, 0, 8},                             // FCA12 Bus 0
  {1186, 0, 8},                             // FRT_RADAR11, Bus 0
  {1265, 2, 4},               // CLU11, Bus 0, 2
  {0x7D0, 0, 8}, // radar UDS TX addr Bus 0 (for radar disable)   // 2000
  {0x7b1, 0, 8},
};

#define HYUNDAI_COMMON_RX_CHECKS(legacy)                                                                                                                  \
  {.msg = {{0x260, 0, 8, .max_counter = 3U, .frequency = 100U},                                                                                           \
           {0x371, 0, 8, .ignore_checksum = true, .ignore_counter = true, .frequency = 100U},                                                             \
           {0x91,  0, 8, .ignore_checksum = true, .ignore_counter = true, .frequency = 100U}}},                                                           \
  {.msg = {{0x386, 0, 8, .ignore_checksum = (legacy), .ignore_counter = (legacy), .max_counter = (legacy) ? 0U : 15U, .frequency = 100U}, { 0 }, { 0 }}}, \
  {.msg = {{0x394, 0, 8, .ignore_checksum = (legacy), .ignore_counter = (legacy), .max_counter = (legacy) ? 0U : 7U, .frequency = 100U}, { 0 }, { 0 }}},  \

#define HYUNDAI_SCC12_ADDR_CHECK(scc_bus)                                               \
  {.msg = {{0x421, (scc_bus), 8, .max_counter = 15U, .frequency = 50U}, { 0 }, { 0 }}}, \

static bool hyundai_clu11_cruise_buttons = false;
static bool hyundai_legacy = false;
static bool hyundai_cruise_buttons_alt = false;
static bool hyundai_porter_cc = false;
// Optional driver-authorized SET: never enabled by the old 1025 configuration.
static bool hyundai_porter_main_set = false;
static bool hyundai_porter_set_pair = false;
static bool hyundai_porter_single_long = false;
static bool hyundai_porter_main = false;
static bool hyundai_porter_main_known = false;
// New profile only: one fresh pedal cycle can grant a bounded startup trial
// without claiming knowledge of MAIN. Only stock engagement confirms MAIN.
static bool hyundai_porter_startup_gas = false;
static bool hyundai_porter_startup_grant = false;
static bool hyundai_porter_startup_released = false;
static bool hyundai_porter_startup_valid = false;
static uint32_t hyundai_porter_startup_ts = 0U;
static uint32_t hyundai_porter_startup_grant_ts = 0U;
static bool hyundai_porter_main_prev = false;
static bool hyundai_porter_main_armed = false;
static bool hyundai_porter_speed_ok = false;
static bool hyundai_porter_limiter = false;
static bool hyundai_porter_rearm_gas = false;
static bool hyundai_porter_rearm_manual = false;
static bool hyundai_porter_raw_gas_prev = false;
static uint32_t hyundai_porter_rearm_ts = 0U;
static bool hyundai_porter_set_active = false;
static bool hyundai_porter_set_seen = false;
static uint32_t hyundai_porter_set_start = 0U;
static uint32_t hyundai_porter_set_wait = 0U;
static uint32_t hyundai_porter_clu_ts = 0U;
static uint32_t hyundai_porter_main_ts = 0U;
static uint32_t hyundai_porter_set_rx_ts = 0U;
static int hyundai_porter_clu_counter = 0;
static int hyundai_porter_set_frames = 0;
static int hyundai_porter_set_attempts = 0;
static bool hyundai_porter_drive = false;
static bool hyundai_porter_hold = false;
static bool hyundai_porter_park = false;
static bool hyundai_porter_fault = false;
static bool hyundai_porter_enable_button_seen = false;
static uint32_t hyundai_porter_enable_button_ts = 0U;
static bool hyundai_porter_cluster_set = false;
static bool hyundai_porter_cluster_metric = false;
static uint32_t hyundai_porter_cluster_eighth_kph = 0U;
static uint32_t hyundai_porter_front_left_speed = 0U;
static uint32_t hyundai_porter_rear_right_speed = 0U;

static bool hyundai_porter_set_speed_valid(void) {
  uint32_t fl = hyundai_porter_front_left_speed;
  uint32_t rr = hyundai_porter_rear_right_speed;
  if (!hyundai_porter_cluster_set) {
    return fl >= 960U && rr >= 960U && fl <= 5120U && rr <= 5120U;
  }
  // Cluster units are 1/8km/h; wheel units are 1/32km/h. Require dashboard
  // 30..160km/h and both wheels 25..160km/h. Dashboard agreement qualifies
  // only the added 25..<30 range; both wheels >=30 retain the original gate.
  uint32_t cluster = hyundai_porter_cluster_eighth_kph * 4U;
  uint32_t fl_difference = cluster >= fl ? cluster - fl : fl - cluster;
  uint32_t rr_difference = cluster >= rr ? cluster - rr : rr - cluster;
  return hyundai_porter_cluster_metric && cluster >= 960U && cluster <= 5120U &&
         fl >= 800U && rr >= 800U && fl <= 5120U && rr <= 5120U &&
         ((fl >= 960U && rr >= 960U) || (fl_difference <= 160U && rr_difference <= 160U));
}

static const uint32_t HYUNDAI_PORTER_ENABLE_BUTTON_TIMEOUT = 1000000U;

static bool hyundai_porter_inputs_valid(void) {
  uint32_t now = microsecond_timer_get();
  bool valid = current_safety_config.rx_checks_len == 6;
  for (int i = 0; i < current_safety_config.rx_checks_len; i++) {
    const RxCheck *check = &current_safety_config.rx_checks[i];
    uint32_t max_age = check->msg[0].addr == 0x507 ? 300000U : 100000U;
    const RxStatus *st = &check->status;
    valid = valid && st->msg_seen && st->valid_checksum && st->valid_quality_flag &&
            !st->lagging && st->wrong_counters < 5 && get_ts_elapsed(now, st->last_timestamp) <= max_age;
  }
  return valid;
}
static bool hyundai_pedal_interceptor = false;
static bool hyundai_pedal_interceptor_healthy = false;
static uint32_t hyundai_pedal_interceptor_last_rx = 0U;
static RxCheck *hyundai_pedal_interceptor_rx = NULL;
static RxCheck *hyundai_pedal_interceptor_cruise_rx = NULL;
static bool hyundai_pedal_interceptor_cruise_blocked = true;

// Ray EV only: x2 command increment from raw neutral, target cap 0.70.
// Input/driver thresholds and track-correlation tolerance are unchanged.
static const PedalInterceptorLimits HYUNDAI_RAY_PEDAL_INTERCEPTOR_LIMITS = {
  .min_track1 = 264U, .max_track1 = 795U, .min_track2 = 497U, .max_track2 = 1572U,
  .track2_ratio = 2, .track2_tolerance = 40,
  .driver_threshold1 = 272U, .driver_threshold2 = 513U,
};

static uint8_t hyundai_get_counter(const CANPacket_t *to_push) {
  int addr = GET_ADDR(to_push);

  uint8_t cnt = 0;
  if (addr == 0x260) {
    cnt = (GET_BYTE(to_push, 7) >> 4) & 0x3U;
  } else if (addr == 0x386) {
    cnt = ((GET_BYTE(to_push, 3) >> 6) << 2) | (GET_BYTE(to_push, 1) >> 6);
  } else if (addr == 0x394) {
    cnt = (GET_BYTE(to_push, 1) >> 5) & 0x7U;
  } else if (addr == 0x421) {
    cnt = GET_BYTE(to_push, 7) & 0xFU;
  } else if (addr == 0x4F1) {
    cnt = (GET_BYTE(to_push, 3) >> 4) & 0xFU;
  } else if (hyundai_pedal_interceptor && (addr == 0x201)) {
    cnt = GET_BYTE(to_push, 4) & 0xFU;
  } else {
  }
  return cnt;
}

static uint32_t hyundai_get_checksum(const CANPacket_t *to_push) {
  int addr = GET_ADDR(to_push);

  uint8_t chksum = 0;
  if (addr == 0x260) {
    chksum = GET_BYTE(to_push, 7) & 0xFU;
  } else if (addr == 0x386) {
    chksum = ((GET_BYTE(to_push, 7) >> 6) << 2) | (GET_BYTE(to_push, 5) >> 6);
  } else if (addr == 0x394) {
    chksum = GET_BYTE(to_push, 6) & 0xFU;
  } else if (addr == 0x421) {
    chksum = GET_BYTE(to_push, 7) >> 4;
  } else if (hyundai_pedal_interceptor && (addr == 0x201)) {
    chksum = GET_BYTE(to_push, 5);
  } else {
  }
  return chksum;
}

static uint32_t hyundai_compute_checksum(const CANPacket_t *to_push) {
  if (hyundai_pedal_interceptor && (GET_ADDR(to_push) == 0x201)) {
    return pedal_interceptor_checksum(to_push);
  }
  int addr = GET_ADDR(to_push);

  uint8_t chksum = 0;
  if (addr == 0x386) {
    // count the bits
    for (int i = 0; i < 8; i++) {
      uint8_t b = GET_BYTE(to_push, i);
      for (int j = 0; j < 8; j++) {
        uint8_t bit = 0;
        // exclude checksum and counter
        if (((i != 1) || (j < 6)) && ((i != 3) || (j < 6)) && ((i != 5) || (j < 6)) && ((i != 7) || (j < 6))) {
          bit = (b >> (uint8_t)j) & 1U;
        }
        chksum += bit;
      }
    }
    chksum = (chksum ^ 9U) & 15U;
  } else {
    // sum of nibbles
    for (int i = 0; i < 8; i++) {
      if ((addr == 0x394) && (i == 7)) {
        continue; // exclude
      }
      uint8_t b = GET_BYTE(to_push, i);
      if (((addr == 0x260) && (i == 7)) || ((addr == 0x394) && (i == 6)) || ((addr == 0x421) && (i == 7))) {
        b &= (addr == 0x421) ? 0x0FU : 0xF0U; // remove checksum
      }
      chksum += (b % 16U) + (b / 16U);
    }
    chksum = (16U - (chksum %  16U)) % 16U;
  }

  return chksum;
}

static void hyundai_rx_hook(const CANPacket_t *to_push) {
  int bus = GET_BUS(to_push);
  int addr = GET_ADDR(to_push);

  if (hyundai_porter_cc && bus == 0) {
    uint32_t now = microsecond_timer_get();
    if (hyundai_porter_main_set && addr == 0x4F1) {
      hyundai_porter_cluster_metric = !GET_BIT(to_push, 17U);
      hyundai_porter_cluster_eighth_kph = ((GET_BYTES(to_push, 1, 2) & 0x1FFU) * 4U) +
                                         ((GET_BYTE(to_push, 0) >> 6U) & 3U);
      hyundai_porter_speed_ok = hyundai_porter_set_speed_valid();
    }
    if (addr == 0x372) {
      hyundai_porter_drive = ((GET_BYTE(to_push, 2) & 0xfU) == 5U);
    }
    if (addr == 0x507) {
      hyundai_porter_hold = ((GET_BYTE(to_push, 3) >> 5) & 7U) == 2U;
    }
    if (addr == 0x394) {
      hyundai_porter_park = GET_BIT(to_push, 53U);
      hyundai_porter_fault = ((GET_BYTE(to_push, 5) >> 3U) & 3U) != 0U;
    }
    if (addr == 0x371) {
      if (hyundai_porter_main_set) hyundai_porter_limiter = GET_BIT(to_push, 13U);
      if (hyundai_porter_main_set) {
        bool raw_gas = (((GET_BYTE(to_push, 4) & 0x7FU) << 1) | GET_BYTE(to_push, 3) >> 7) != 0U;
        bool rearm_ready = hyundai_porter_main && (hyundai_porter_main_known || hyundai_porter_startup_gas) &&
                           !hyundai_porter_rearm_manual && !cruise_engaged_prev &&
                           hyundai_porter_inputs_valid() && hyundai_porter_drive && !hyundai_porter_hold &&
                           !hyundai_porter_park && !hyundai_porter_fault && !brake_pressed && !hyundai_porter_limiter;
        if (hyundai_porter_set_pair) {
          if (!cruise_engaged_prev) {
            hyundai_porter_pair_pedal(now, raw_gas, rearm_ready && hyundai_porter_main_known, hyundai_porter_speed_ok,
                                      hyundai_porter_single_long, get_ts_elapsed(now, hyundai_porter_main_ts));
          } else if (raw_gas) {
            hyundai_porter_pair_cancel();
          }
        }
        if (!rearm_ready) {
          hyundai_porter_rearm_gas = false;
          hyundai_porter_startup_grant = hyundai_porter_startup_released = hyundai_porter_startup_valid = false;
        } else if (!hyundai_porter_main_known) {
          if (!hyundai_porter_startup_valid) {
            hyundai_porter_startup_valid = true;
            hyundai_porter_startup_ts = now;
          }
          if (!raw_gas) hyundai_porter_startup_released = true;
        }
        if (rearm_ready && !hyundai_porter_main_armed) {
          if (raw_gas && !hyundai_porter_raw_gas_prev && (hyundai_porter_main_known || hyundai_porter_startup_released)) {
            hyundai_porter_rearm_gas = true;
            hyundai_porter_rearm_ts = now;
          } else if (!raw_gas && hyundai_porter_raw_gas_prev) {
            if (hyundai_porter_rearm_gas && hyundai_porter_speed_ok && get_ts_elapsed(now, hyundai_porter_rearm_ts) >= 100000U) {
              if (hyundai_porter_main_known) {
                hyundai_porter_main_armed = true;
              } else if (get_ts_elapsed(now, hyundai_porter_startup_ts) >= 500000U) {
                hyundai_porter_startup_grant = true;
                hyundai_porter_startup_grant_ts = now;
              }
            }
            hyundai_porter_rearm_gas = false;
          }
        }
        if (raw_gas) hyundai_porter_startup_grant = false;
        hyundai_porter_raw_gas_prev = raw_gas;
      }
      int target = (GET_BYTES(to_push, 2, 2) >> 7) & 0xffU;
      bool engaged = target >= 30 && target <= 160;
      if (hyundai_porter_main_set && engaged) {
        if (hyundai_porter_set_pair) {
          hyundai_porter_pair.grant = false;
          hyundai_porter_pair.pedal = false;
        }
        hyundai_porter_startup_grant = false;
        hyundai_porter_set_active = false;
        // Synchronize parity once on actual engagement; never rearm on feedback.
        if (!cruise_engaged_prev && !hyundai_porter_main_prev && hyundai_porter_inputs_valid() &&
            hyundai_porter_drive && !hyundai_porter_hold && !hyundai_porter_park &&
            !hyundai_porter_fault && !brake_pressed) {
          hyundai_porter_main = true;
          hyundai_porter_main_known = true;
          // Valid stock ON ends consecutive failures without shortening the
          // already-reserved retry window or restoring revoked permission.
          hyundai_porter_set_attempts = 0;
        }
      }
      bool recent_enable_button = hyundai_porter_enable_button_seen &&
                                  get_ts_elapsed(now, hyundai_porter_enable_button_ts) <= HYUNDAI_PORTER_ENABLE_BUTTON_TIMEOUT;
      if (engaged && !cruise_engaged_prev &&
          (recent_enable_button || hyundai_last_button_interaction < HYUNDAI_PREV_BUTTON_SAMPLES) &&
          hyundai_porter_inputs_valid() && hyundai_porter_drive && !hyundai_porter_hold &&
          !hyundai_porter_park && !hyundai_porter_fault && !brake_pressed) {
        controls_allowed = true;
      }
      if (!engaged) {
        controls_allowed = false;
        if (hyundai_porter_enable_button_seen &&
            get_ts_elapsed(now, hyundai_porter_enable_button_ts) > HYUNDAI_PORTER_ENABLE_BUTTON_TIMEOUT) {
          hyundai_porter_enable_button_seen = false;
        }
      }
      cruise_engaged_prev = engaged;
    }
    if (addr == 0x4f1) {
      int button = GET_BYTE(to_push, 0) & 7U;
      bool main_button = GET_BIT(to_push, 3U);
      if (button == HYUNDAI_BTN_RESUME || button == HYUNDAI_BTN_SET) {
        hyundai_porter_enable_button_seen = true;
        hyundai_porter_enable_button_ts = now;
        if (cruise_engaged_prev && hyundai_porter_inputs_valid() && hyundai_porter_drive &&
            !hyundai_porter_hold && !hyundai_porter_park && !hyundai_porter_fault && !brake_pressed) {
          controls_allowed = true;
        }
      }
      if (hyundai_porter_main_set) {
        if (main_button || button != HYUNDAI_BTN_NONE) {
          hyundai_porter_startup_grant = hyundai_porter_startup_released = hyundai_porter_startup_valid = false;
        }
        hyundai_porter_rearm_manual = main_button || button != HYUNDAI_BTN_NONE;
        hyundai_porter_clu_ts = now;
        hyundai_porter_clu_counter = GET_BYTE(to_push, 3) >> 4;
        if (main_button && !hyundai_porter_main_prev) {
          hyundai_porter_rearm_gas = false;
          hyundai_porter_set_active = false;
          hyundai_porter_main_known = true;
          hyundai_porter_main = !hyundai_porter_main;
          hyundai_porter_main_armed = hyundai_porter_main;
          hyundai_porter_main_ts = now;
        }
        hyundai_porter_main_prev = main_button;
        if (button == HYUNDAI_BTN_CANCEL) {
          hyundai_porter_main_armed = false;
          hyundai_porter_rearm_gas = false;
          hyundai_porter_set_active = false;
        }
      }
      if (button == HYUNDAI_BTN_CANCEL || main_button) {
        controls_allowed = false;
        hyundai_porter_enable_button_seen = false;
      }
    }
    if (!hyundai_porter_drive || hyundai_porter_hold || hyundai_porter_park || hyundai_porter_fault || !hyundai_porter_inputs_valid()) {
      hyundai_porter_startup_grant = hyundai_porter_startup_released = hyundai_porter_startup_valid = false;
      controls_allowed = false;
    }
    if (hyundai_porter_set_pair && (!hyundai_porter_main || !hyundai_porter_main_known ||
        hyundai_porter_rearm_manual || brake_pressed || !hyundai_porter_drive || hyundai_porter_hold ||
        hyundai_porter_park || hyundai_porter_fault || hyundai_porter_limiter || !hyundai_porter_inputs_valid())) {
      hyundai_porter_pair_cancel();
    }
  }

  // SCC12 is on bus 2 for camera-based SCC cars, bus 0 on all others
  if ((addr == 0x421) && !hyundai_porter_cc) {
    if (((bus == 0) && !hyundai_camera_scc) || ((bus == 2) && hyundai_camera_scc)) {
      // 2 bits: 13-14
      int cruise_engaged = (GET_BYTES(to_push, 0, 4) >> 13) & 0x3U;
      hyundai_common_cruise_state_check(cruise_engaged);
    }
  }

  if (bus == 0) {
    if (hyundai_pedal_interceptor && (addr == 0x592) && (GET_LEN(to_push) == 8)) {
      hyundai_pedal_interceptor_cruise_blocked = GET_BIT(to_push, 34U) || GET_BIT(to_push, 35U);
    }
    if (addr == 0x251) {
      int torque_driver_new = (GET_BYTES(to_push, 0, 2) & 0x7ffU) - 1024U;
      // update array of samples
      update_sample(&torque_driver, torque_driver_new);
    }

    // ACC steering wheel buttons
    // CN7 has an unrelated 0x3EF. Keep Casper EV's alternate source independent of CLU11.
    if ((addr == 0x3EF) && (GET_LEN(to_push) == 8) && !hyundai_clu11_cruise_buttons) {
      hyundai_cruise_buttons_alt = true;
      int cruise_button = (GET_BYTE(to_push, 7) >> 4) & 0x07U;
      bool main_button = GET_BIT(to_push, 58U);
      hyundai_common_cruise_buttons_check(cruise_button, main_button);
    } else if ((addr == 0x4F1) && (GET_LEN(to_push) == 4) && !hyundai_cruise_buttons_alt) {
      int cruise_button = GET_BYTE(to_push, 0) & 0x7U;
      bool main_button = GET_BIT(to_push, 3U);
      hyundai_common_cruise_buttons_check(cruise_button, main_button);
    }

    // gas press, different for EV, hybrid, and ICE models
    if (hyundai_pedal_interceptor) {
      if ((addr == 0x201) && (GET_LEN(to_push) == 6)) {
        const PedalInterceptorLimits limits = HYUNDAI_RAY_PEDAL_INTERCEPTOR_LIMITS;
        gas_pressed = (pedal_interceptor_track(to_push, 0) > limits.driver_threshold1) ||
                      (pedal_interceptor_track(to_push, 2) > limits.driver_threshold2);
        hyundai_pedal_interceptor_healthy = (GET_BYTE(to_push, 4) >> 4) == 0U;
        hyundai_pedal_interceptor_last_rx = microsecond_timer_get();
      }
    } else if ((addr == 0x371) && hyundai_ev_gas_signal) {
      gas_pressed = (((GET_BYTE(to_push, 4) & 0x7FU) << 1) | GET_BYTE(to_push, 3) >> 7) != 0U;
    } else if ((addr == 0x371) && hyundai_hybrid_gas_signal) {
      gas_pressed = GET_BYTE(to_push, 7) != 0U;
    } else if ((addr == 0x91) && hyundai_fcev_gas_signal) {
      gas_pressed = GET_BYTE(to_push, 6) != 0U;
    } else if ((addr == 0x260) && !hyundai_ev_gas_signal && !hyundai_hybrid_gas_signal) {
      gas_pressed = (GET_BYTE(to_push, 7) >> 6) != 0U;
    } else {
    }

    // sample wheel speed, averaging opposite corners
    if (addr == 0x386) {
      uint32_t front_left_speed = GET_BYTES(to_push, 0, 2) & 0x3FFFU;
      uint32_t rear_right_speed = GET_BYTES(to_push, 6, 2) & 0x3FFFU;
      vehicle_moving = (front_left_speed > HYUNDAI_STANDSTILL_THRSLD) || (rear_right_speed > HYUNDAI_STANDSTILL_THRSLD);
      if (hyundai_porter_main_set) {
        hyundai_porter_front_left_speed = front_left_speed;
        hyundai_porter_rear_right_speed = rear_right_speed;
        hyundai_porter_speed_ok = hyundai_porter_set_speed_valid();
      }
    }

    if (addr == 0x394) {
      brake_pressed = ((GET_BYTE(to_push, 5) >> 5U) & 0x3U) == 0x2U;
      if (hyundai_porter_cc) brake_pressed = brake_pressed || GET_BIT(to_push, 55U);
    }

    bool stock_ecu_detected = (addr == 0x340);

    // If openpilot is controlling longitudinal we need to ensure the radar is turned off
    // Enforce by checking we don't see SCC12
    if (hyundai_longitudinal && (addr == 0x421)) {
      stock_ecu_detected = true;
    }
    if (hyundai_porter_main_set && (brake_pressed || hyundai_porter_hold || hyundai_porter_park ||
                                   hyundai_porter_fault || !hyundai_porter_inputs_valid())) {
      hyundai_porter_startup_grant = hyundai_porter_startup_released = hyundai_porter_startup_valid = false;
      hyundai_porter_main_armed = false;
      hyundai_porter_rearm_gas = false;
      hyundai_porter_set_active = false;
    }
    generic_rx_checks(stock_ecu_detected);
  }
}

uint32_t last_ts_lkas11_from_op = 0;
uint32_t last_ts_scc12_from_op = 0;
uint32_t last_ts_scc13_from_op = 0;
uint32_t last_ts_mdps12_from_op = 0;
uint32_t last_ts_fca11_from_op = 0;
uint32_t last_ts_fca12_from_op = 0;
uint32_t last_ts_lfahda_mfc_from_op = 0;

static bool hyundai_tx_hook(const CANPacket_t *to_send) {
  const TorqueSteeringLimits HYUNDAI_STEERING_LIMITS = HYUNDAI_LIMITS(512, 10, 10);
  const TorqueSteeringLimits HYUNDAI_STEERING_LIMITS_ALT = HYUNDAI_LIMITS(512, 10, 10);
  const TorqueSteeringLimits HYUNDAI_STEERING_LIMITS_ALT_2 = HYUNDAI_LIMITS(170, 2, 3);

  bool tx = true;
  int addr = GET_ADDR(to_send);
  if (hyundai_porter_cc && !hyundai_porter_inputs_valid()) controls_allowed = false;
  if (hyundai_porter_main_set && (brake_pressed || hyundai_porter_hold || hyundai_porter_park ||
                                 hyundai_porter_fault || !hyundai_porter_inputs_valid())) {
    hyundai_porter_startup_grant = hyundai_porter_startup_released = hyundai_porter_startup_valid = false;
    hyundai_porter_main_armed = false;
    hyundai_porter_rearm_gas = false;
    hyundai_porter_set_active = false;
    if (hyundai_porter_set_pair) hyundai_porter_pair_cancel();
  }

  if (hyundai_pedal_interceptor) {
    // Reject before the existing SCC hook can change controls_allowed, even
    // when the outer TX allowlist would also reject the packet.
    if ((addr != 0x340) && (addr != 0x4F1) && (addr != 0x485) && (addr != 0x200)) {
      return false;
    }
    if (addr == 0x200) {
      if ((GET_BUS(to_send) != 0) || (GET_LEN(to_send) != 6)) {
        return false;
      }
      const bool enabled = GET_BIT(to_send, 39U);
      const bool sensor_valid = hyundai_pedal_interceptor_healthy && (hyundai_pedal_interceptor_rx != NULL) &&
        hyundai_pedal_interceptor_rx->status.msg_seen && hyundai_pedal_interceptor_rx->status.valid_checksum &&
        (hyundai_pedal_interceptor_rx->status.wrong_counters < MAX_WRONG_COUNTERS) &&
        (get_ts_elapsed(microsecond_timer_get(), hyundai_pedal_interceptor_last_rx) <= 200000U);
      // LABEL11 is 10 Hz; retain Carrot's existing ten-missed-message/1 s policy.
      const bool cruise_valid = !hyundai_pedal_interceptor_cruise_blocked && (hyundai_pedal_interceptor_cruise_rx != NULL) &&
        hyundai_pedal_interceptor_cruise_rx->status.msg_seen &&
        (get_ts_elapsed(microsecond_timer_get(), hyundai_pedal_interceptor_cruise_rx->status.last_timestamp) <= 1000000U);
      return !pedal_interceptor_command_checks(to_send, HYUNDAI_RAY_PEDAL_INTERCEPTOR_LIMITS) &&
             (!enabled || (sensor_valid && cruise_valid && get_longitudinal_allowed() && !brake_pressed_prev));
    }
  }

  // FCA11: Block any potential actuation
  if (false && addr == 0x38D) {
    int CR_VSM_DecCmd = GET_BYTE(to_send, 1);
    bool FCA_CmdAct = GET_BIT(to_send, 20U);
    bool CF_VSM_DecCmdAct = GET_BIT(to_send, 31U);

    if ((CR_VSM_DecCmd != 0) || FCA_CmdAct || CF_VSM_DecCmdAct) {
      tx = false;
    }
  }

  // ACCEL: safety check
  if (addr == 0x421) {
    int cruise_engaged = (GET_BYTES(to_send, 0, 4) >> 13) & 0x3U;
    if (cruise_engaged) {
      if(!controls_allowed) print("auto engage controls_allowed....\n");
      controls_allowed = true;
    }
    int desired_accel_raw = (((GET_BYTE(to_send, 4) & 0x7U) << 8) | GET_BYTE(to_send, 3)) - 1023U;
    int desired_accel_val = ((GET_BYTE(to_send, 5) << 3) | (GET_BYTE(to_send, 4) >> 5)) - 1023U;

    //int aeb_decel_cmd = GET_BYTE(to_send, 2);
    //bool aeb_req = GET_BIT(to_send, 54U);

    bool violation = false;

    violation |= longitudinal_accel_checks(desired_accel_raw, HYUNDAI_LONG_LIMITS);
    violation |= longitudinal_accel_checks(desired_accel_val, HYUNDAI_LONG_LIMITS);
    //violation |= (aeb_decel_cmd != 0);
    //violation |= aeb_req;

    if (violation) {
      tx = false;
    }
  }

  // LKA STEER: safety check
  if (addr == 0x340) {
    int desired_torque = ((GET_BYTES(to_send, 0, 4) >> 16) & 0x7ffU) - 1024U;
    bool steer_req = GET_BIT(to_send, 27U);

    const TorqueSteeringLimits limits = hyundai_alt_limits_2 ? HYUNDAI_STEERING_LIMITS_ALT_2 :
                                        hyundai_alt_limits ? HYUNDAI_STEERING_LIMITS_ALT : HYUNDAI_STEERING_LIMITS;

    if (steer_torque_cmd_checks(desired_torque, steer_req, limits)) {
      if (hyundai_porter_cc) tx = false;
    }
  }

  // UDS: Only tester present ("\x02\x3E\x80\x00\x00\x00\x00\x00") allowed on diagnostics address
  if (addr == 0x7D0) {
    if ((GET_BYTES(to_send, 0, 4) != 0x00803E02U) || (GET_BYTES(to_send, 4, 4) != 0x0U)) {
      tx = false;
    }
  }

  if (hyundai_porter_cc && addr == 0x4f1) {
    int button = GET_BYTE(to_send, 0) & 7U;
    // Porter CLU11 parity covers the switch bits and alive-counter nibble.
    // Copying OEM parity after changing either produces an invalid packet.
    uint32_t parity_bits = (GET_BYTE(to_send, 0) & 0x1FU) ^ (GET_BYTE(to_send, 3) >> 4U);
    bool expected_parity = false;
    for (int i = 0; i < 5; i++) {
      expected_parity ^= ((parity_bits >> i) & 1U) != 0U;
    }
    bool parity_valid = GET_BIT(to_send, 5U) == expected_parity;
    if (!parity_valid) return false;
    bool step = button == HYUNDAI_BTN_RESUME || button == HYUNDAI_BTN_SET;
    bool permitted = controls_allowed && cruise_engaged_prev && hyundai_porter_inputs_valid() &&
                     hyundai_porter_drive && !hyundai_porter_hold && !hyundai_porter_park &&
                     !hyundai_porter_fault && !brake_pressed && !gas_pressed;
    bool main_set = false;
    if (hyundai_porter_set_pair) {
      uint32_t now = microsecond_timer_get();
      int counter = GET_BYTE(to_send, 3) >> 4;
      bool fresh = hyundai_porter_clu_ts != hyundai_porter_set_rx_ts &&
                   counter == ((hyundai_porter_clu_counter + 1) & 15);
      bool allowed = (!cruise_engaged_prev || controls_allowed) && hyundai_porter_main && hyundai_porter_main_known &&
                     hyundai_porter_main_armed && hyundai_porter_speed_ok && !hyundai_porter_limiter &&
                     hyundai_porter_inputs_valid() && hyundai_porter_drive && !hyundai_porter_hold &&
                     !hyundai_porter_park && !hyundai_porter_fault && !brake_pressed && !gas_pressed &&
                     !GET_BIT(to_send, 3U) && !GET_BIT(to_send, 4U);
      if (!GET_BIT(to_send, 3U)) {
        main_set = hyundai_porter_pair_tx(now, button, fresh, allowed,
                                        get_ts_elapsed(now, hyundai_porter_main_ts) >= 500000U, !cruise_engaged_prev,
                                        hyundai_porter_single_long);
      }
      if (main_set && button == HYUNDAI_BTN_SET) {
        hyundai_porter_set_rx_ts = hyundai_porter_clu_ts;
        hyundai_porter_enable_button_seen = true;
        hyundai_porter_enable_button_ts = now;
      }
      permitted = permitted && hyundai_porter_pair_normal_steps(now);
    }
    if (!hyundai_porter_set_pair && hyundai_porter_main_set && button == HYUNDAI_BTN_NONE) {
      hyundai_porter_set_active = false;
      hyundai_porter_startup_grant = false;
    }
    if (!hyundai_porter_set_pair && hyundai_porter_main_set && !cruise_engaged_prev && button == HYUNDAI_BTN_SET &&
        hyundai_porter_main && ((hyundai_porter_main_known && hyundai_porter_main_armed) || hyundai_porter_startup_grant) &&
        hyundai_porter_speed_ok && !hyundai_porter_limiter &&
        hyundai_porter_inputs_valid() && hyundai_porter_drive && !hyundai_porter_hold &&
        !hyundai_porter_park && !hyundai_porter_fault && !brake_pressed && !gas_pressed &&
        !GET_BIT(to_send, 3U) && !GET_BIT(to_send, 4U)) {
      uint32_t now = microsecond_timer_get();
      int counter = GET_BYTE(to_send, 3) >> 4;
      bool fresh_sample = hyundai_porter_clu_ts != hyundai_porter_set_rx_ts &&
                          counter == ((hyundai_porter_clu_counter + 1) & 15);
      bool main_confirmed = hyundai_porter_main_known ? get_ts_elapsed(now, hyundai_porter_main_ts) >= 500000U :
                            (hyundai_porter_startup_valid && get_ts_elapsed(now, hyundai_porter_startup_ts) >= 500000U);
      bool retry_ready = !hyundai_porter_set_seen ||
                         get_ts_elapsed(now, hyundai_porter_set_start) >= hyundai_porter_set_wait;
      bool grant_ready = !hyundai_porter_startup_grant || get_ts_elapsed(now, hyundai_porter_startup_grant_ts) <= 100000U;
      if (!hyundai_porter_set_active && fresh_sample && main_confirmed && retry_ready && grant_ready) {
        hyundai_porter_set_active = true;
        hyundai_porter_set_seen = true;
        hyundai_porter_set_start = now;
        hyundai_porter_set_frames = 0;
        hyundai_porter_set_attempts += 1;
        hyundai_porter_set_wait = hyundai_porter_set_attempts >= 3 ? 3000000U : 1000000U;
        if (hyundai_porter_set_attempts >= 3) hyundai_porter_set_attempts = 0;
      }
      if (hyundai_porter_set_active && fresh_sample && hyundai_porter_set_frames < 6 &&
          get_ts_elapsed(now, hyundai_porter_set_start) < 120000U) {
        main_set = true;
        hyundai_porter_set_frames += 1;
        if (hyundai_porter_set_frames >= 6) hyundai_porter_startup_grant = false;
        hyundai_porter_set_rx_ts = hyundai_porter_clu_ts;
        // Only actual stock engagement may enable controls after this pulse.
        hyundai_porter_enable_button_seen = true;
        hyundai_porter_enable_button_ts = now;
      } else {
        hyundai_porter_startup_grant = false;
      }
    }
    return !GET_BIT(to_send, 3U) && (button == HYUNDAI_BTN_NONE || main_set || (step && permitted) ||
           (button == HYUNDAI_BTN_CANCEL && cruise_engaged_prev));
  }

  // BUTTONS: used for resume spamming and cruise cancellation
  if ((addr == 0x4F1) && !hyundai_longitudinal) {
    int button = GET_BYTE(to_send, 0) & 0x7U;

    bool allowed_resume = (button == 1);// && controls_allowed;
    bool allowed_set_decel = (button == 2) && controls_allowed;
    bool allowed_cancel = (button == 4) && cruise_engaged_prev;
    bool allowed_gap_dist = (button == 3) && controls_allowed;
    if (!(allowed_resume || allowed_set_decel || allowed_cancel || allowed_gap_dist)) {
      tx = false;
    }
  }
  uint32_t now = microsecond_timer_get();
  if(addr == 832)
    last_ts_lkas11_from_op = (tx == 0 ? 0 : now);
  else if(addr == 1057)
    last_ts_scc12_from_op = (tx == 0 ? 0 : now);
  else if(addr == 593)
    last_ts_mdps12_from_op = (tx == 0 ? 0 : now);
  else if (addr == 909)
    last_ts_fca11_from_op = (tx == 0 ? 0 : now);
  else if (addr == 1155)
    last_ts_fca12_from_op = (tx == 0 ? 0 : now);
  else if(addr == 1290)
    last_ts_scc13_from_op = (tx == 0 ? 0 : now);
  else if(addr == 0x485)
    last_ts_lfahda_mfc_from_op = (tx == 0 ? 0 : now);

  return tx;
}

static int hyundai_fwd_hook(CANPacket_t* to_send) {
  const int bus_num = GET_BUS(to_send);
  const int addr = GET_ADDR(to_send);


  int bus_fwd = -1;

  uint32_t now = microsecond_timer_get();

  // forward cam to ccan and viceversa, except lkas cmd
  if (bus_num == 0) {
    bus_fwd = 2;

    if(addr == 593) {
      if(now - last_ts_mdps12_from_op < 200000) {
        bus_fwd = -1;
      }
    }
  }

  if (bus_num == 2) {
    bool is_lkas_msg = addr == 832;
    bool is_lfahda_msg = addr == 1157;
    bool is_scc_msg = addr == 1056 || addr == 1057 || addr == 905;
    bool is_scc13_msg = addr == 1290;
    bool is_fca11_msg = addr == 909;
    bool is_fca12_msg = addr == 1155;

    bool block_msg = is_lkas_msg || is_lfahda_msg || is_scc_msg || is_scc13_msg || is_fca11_msg || is_fca12_msg;
    if (!block_msg) {
      bus_fwd = 0;
    }
    else {
      if(is_lkas_msg) {
        if(now - last_ts_lkas11_from_op >= 200000) {
          bus_fwd = 0;
        }
      }
      else if(is_lfahda_msg) {
        if (now - last_ts_lfahda_mfc_from_op >= 200000)
          bus_fwd = 0;
      }
      else if (is_scc_msg) {
        if (now - last_ts_scc12_from_op >= 400000)
          bus_fwd = 0;
      }
      else if (is_scc13_msg) {
        if (now - last_ts_scc13_from_op >= 800000)
          bus_fwd = 0;
      }
      else if (is_fca11_msg) {
        if (now - last_ts_fca11_from_op >= 400000)
          bus_fwd = 0;
      }
      else if (is_fca12_msg) {
        if (now - last_ts_fca12_from_op >= 400000)
          bus_fwd = 0;
      }
    }
  }

  return bus_fwd;
}

static void hyundai_init_cruise_buttons(uint16_t param) {
  // Classic Hyundai hook only. Bit 1024 is reserved for Porter profiles.
  const uint16_t HYUNDAI_PARAM_CLU11_CRUISE_BUTTONS = 16U;
  hyundai_clu11_cruise_buttons = GET_FLAG(param, HYUNDAI_PARAM_CLU11_CRUISE_BUTTONS);
  hyundai_cruise_buttons_alt = false;
  cruise_main_prev = 0;
}

/* case
  - legacy(on/off) + camera_scc(allways longitudinal on) + longitudinal(scc off)
*/
static safety_config hyundai_init_carrot(bool legacy_car) {
    static const CanMsg HYUNDAI_LONG_TX_MSGS[] = {
      {0x340, 0, 8}, // LKAS11 Bus 0
      {0x4F1, 0, 4}, // CLU11 Bus 0
      {0x485, 0, 8}, // LFAHDA_MFC Bus 0
      {0x420, 0, 8}, // SCC11 Bus 0
      {0x421, 0, 8}, // SCC12 Bus 0
      {0x50A, 0, 8}, // SCC13 Bus 0
      {0x389, 0, 8}, // SCC14 Bus 0
      {0x4A2, 0, 2}, // FRT_RADAR11 Bus 0
      {0x38D, 0, 8}, // FCA11 Bus 0
      {0x483, 0, 8}, // FCA12 Bus 0
      {0x7D0, 0, 8}, // radar UDS TX addr Bus 0 (for radar disable)
    };

    static const CanMsg HYUNDAI_CAMERA_SCC_TX_MSGS[] = {
      {0x340, 0, 8}, // LKAS11 Bus 0
      {0x4F1, 2, 4}, // CLU11 Bus 2
      {0x485, 0, 8}, // LFAHDA_MFC Bus 0
      {593, 2, 8},                              // MDPS12, Bus 2
      {1056, 0, 8},                             // SCC11, Bus 0
      {1057, 0, 8},                             // SCC12, Bus 0
      {1290, 0, 8},                             // SCC13, Bus 0
      {905, 0, 8},                              // SCC14, Bus 0
      {909, 0, 8},                              // FCA11 Bus 0
      {1155, 0, 8},                             // FCA12 Bus 0
      {1186, 0, 8},                             // FRT_RADAR11, Bus 0
      {0x4F1, 0, 4}, // CLU11 Bus 0
    };

    safety_config ret;
    if (hyundai_camera_scc) {
        static RxCheck hyundai_cam_scc_rx_checks[] = {
          HYUNDAI_COMMON_RX_CHECKS(false)
          HYUNDAI_SCC12_ADDR_CHECK(2)
        };
        static RxCheck hyundai_cam_scc_rx_checks_legacy[] = {
          HYUNDAI_COMMON_RX_CHECKS(true)
          HYUNDAI_SCC12_ADDR_CHECK(2)
        };
        if(legacy_car) ret = BUILD_SAFETY_CFG(hyundai_cam_scc_rx_checks_legacy, HYUNDAI_CAMERA_SCC_TX_MSGS);
        else ret = BUILD_SAFETY_CFG(hyundai_cam_scc_rx_checks, HYUNDAI_CAMERA_SCC_TX_MSGS);
    }
    else if (hyundai_longitudinal) {
        static RxCheck hyundai_long_rx_checks[] = {
          HYUNDAI_COMMON_RX_CHECKS(false)
          // Use CLU11 (buttons) to manage controls allowed instead of SCC cruise state
          {.msg = {{0x4F1, 0, 4, .ignore_checksum = true, .max_counter = 15U, .frequency = 50U}, { 0 }, { 0 }}
},
        };
        static RxCheck hyundai_long_rx_checks_legacy[] = {
          HYUNDAI_COMMON_RX_CHECKS(true)
          // Use CLU11 (buttons) to manage controls allowed instead of SCC cruise state
          {.msg = {{0x4F1, 0, 4, .ignore_checksum = true, .max_counter = 15U, .frequency = 50U}, { 0 }, { 0 }}
},
        };

        if(legacy_car) ret = BUILD_SAFETY_CFG(hyundai_long_rx_checks_legacy, HYUNDAI_LONG_TX_MSGS);
        else ret = BUILD_SAFETY_CFG(hyundai_long_rx_checks, HYUNDAI_LONG_TX_MSGS);
    }
    else {
        static RxCheck hyundai_rx_checks[] = {
           HYUNDAI_COMMON_RX_CHECKS(false)
           HYUNDAI_SCC12_ADDR_CHECK(0)
        };
        static RxCheck hyundai_rx_checks_legacy[] = {
           HYUNDAI_COMMON_RX_CHECKS(true)
           //HYUNDAI_SCC12_ADDR_CHECK(0)
        };

        if(legacy_car) ret = BUILD_SAFETY_CFG(hyundai_rx_checks_legacy, HYUNDAI_TX_MSGS);
        else ret = BUILD_SAFETY_CFG(hyundai_rx_checks, HYUNDAI_TX_MSGS);
    }
    return ret;
}


static safety_config hyundai_init(uint16_t param) {
  static const CanMsg HYUNDAI_LONG_TX_MSGS[] = {
    {0x340, 0, 8}, // LKAS11 Bus 0
    {0x4F1, 0, 4}, // CLU11 Bus 0
    {0x485, 0, 8}, // LFAHDA_MFC Bus 0
    {0x420, 0, 8}, // SCC11 Bus 0
    {0x421, 0, 8}, // SCC12 Bus 0
    {0x50A, 0, 8}, // SCC13 Bus 0
    {0x389, 0, 8}, // SCC14 Bus 0
    {0x4A2, 0, 2}, // FRT_RADAR11 Bus 0
    {0x38D, 0, 8}, // FCA11 Bus 0
    {0x483, 0, 8}, // FCA12 Bus 0
    {0x7D0, 0, 8}, // radar UDS TX addr Bus 0 (for radar disable)
  };

  static const CanMsg HYUNDAI_CAMERA_SCC_TX_MSGS[] = {
    {0x340, 0, 8}, // LKAS11 Bus 0
    {0x4F1, 2, 4}, // CLU11 Bus 2
    {0x485, 0, 8}, // LFAHDA_MFC Bus 0
  };

  hyundai_common_init(param);
  hyundai_init_cruise_buttons(param);
  // Reset the separate pedal profile before a Porter configuration can return.
  // Its 8192 bit is also Porter MAIN_SET; profile transitions must never make
  // the Porter read an interceptor instead of the stock accelerator signal.
  hyundai_pedal_interceptor = false;
  hyundai_pedal_interceptor_healthy = false;
  hyundai_pedal_interceptor_rx = NULL;
  hyundai_pedal_interceptor_cruise_rx = NULL;
  hyundai_pedal_interceptor_cruise_blocked = true;
  hyundai_pedal_interceptor_last_rx = 0U;
  hyundai_porter_cc = GET_FLAG(param, 1024U);
  hyundai_legacy = false;
  hyundai_porter_main_set = hyundai_porter_cc && GET_FLAG(param, 8192U);
  hyundai_porter_set_pair = hyundai_porter_main_set && GET_FLAG(param, 4096U);
  hyundai_porter_single_long = param == 15489U; // Bit128 is classic-Porter-specific; CAN-FD has a separate hook.
  hyundai_porter_pair = (HyundaiPorterPair){0};
  hyundai_porter_main = hyundai_porter_main_prev = hyundai_porter_main_armed = false;
  hyundai_porter_main = hyundai_porter_main_set && GET_FLAG(param, 16384U);
  hyundai_porter_startup_gas = hyundai_porter_main && GET_FLAG(param, 32768U);
  // Bit2048 is Porter-specific under classic Hyundai; CAN-FD has its own hook.
  hyundai_porter_cluster_set = hyundai_porter_main_set && GET_FLAG(param, 2048U);
  hyundai_porter_cluster_metric = false;
  hyundai_porter_cluster_eighth_kph = hyundai_porter_front_left_speed = hyundai_porter_rear_right_speed = 0U;
  hyundai_porter_startup_grant = hyundai_porter_startup_released = hyundai_porter_startup_valid = false;
  hyundai_porter_startup_ts = 0U;
  hyundai_porter_startup_grant_ts = 0U;
  hyundai_porter_main_known = false;
  hyundai_porter_speed_ok = hyundai_porter_set_active = hyundai_porter_set_seen = false;
  hyundai_porter_set_start = hyundai_porter_set_wait = hyundai_porter_clu_ts = hyundai_porter_set_rx_ts = 0U;
  hyundai_porter_limiter = false;
  hyundai_porter_rearm_gas = hyundai_porter_raw_gas_prev = hyundai_porter_rearm_manual = false;
  hyundai_porter_rearm_ts = 0U;
  hyundai_porter_main_ts = 0U;
  hyundai_porter_clu_counter = hyundai_porter_set_frames = hyundai_porter_set_attempts = 0;
  hyundai_porter_drive = false;
  hyundai_porter_hold = false;
  hyundai_porter_park = false;
  hyundai_porter_fault = false;
  hyundai_porter_enable_button_seen = false;
  hyundai_porter_enable_button_ts = 0U;
  if (hyundai_porter_cc) {
    static const CanMsg porter_tx[] = {{0x340, 0, 8}, {0x4f1, 0, 4}, {0x485, 0, 8}};
    static RxCheck porter_rx[] = {
      {.msg = {{0x371, 0, 8, .ignore_checksum = true, .ignore_counter = true, .frequency = 100U}, {0}, {0}}},
      {.msg = {{0x386, 0, 8, .max_counter = 15U, .frequency = 50U}, {0}, {0}}},
      {.msg = {{0x394, 0, 8, .max_counter = 7U, .frequency = 50U}, {0}, {0}}},
      {.msg = {{0x4f1, 0, 4, .ignore_checksum = true, .max_counter = 15U, .frequency = 50U}, {0}, {0}}},
      {.msg = {{0x372, 0, 8, .ignore_checksum = true, .ignore_counter = true, .frequency = 100U}, {0}, {0}}},
      {.msg = {{0x507, 0, 4, .ignore_checksum = true, .ignore_counter = true, .frequency = 10U}, {0}, {0}}},
    };
    // Never combine conventional cruise with direct longitudinal or camera SCC mode.
    if (param != 1025U && param != 9217U && param != 11265U && param != 15361U && param != 15489U && param != 25601U && param != 58369U && param != 60417U) {
      safety_config invalid = {0};
      return invalid;
    }
    return BUILD_SAFETY_CFG(porter_rx, porter_tx);
  }
  if (GET_FLAG(param, 8192U)) {  // HyundaiSafetyFlags.PEDAL_INTERCEPTOR
    // Respect Carrot's existing LONG/ALLOW_DEBUG policy. The Ray profile is
    // explicit and cannot be selected by ordinary EV/LONG or CAN-FD flags.
    if (!hyundai_longitudinal || (param != (8192U | 16384U | 4U | 1U))) {
      return (safety_config){0};
    }
    static RxCheck hyundai_pedal_interceptor_rx_checks[] = {
      HYUNDAI_COMMON_RX_CHECKS(false)
      {.msg = {{0x4F1, 0, 4, .ignore_checksum = true, .max_counter = 15U, .frequency = 50U}, { 0 }, { 0 }}},
      {.msg = {{0x592, 0, 8, .ignore_checksum = true, .ignore_counter = true, .frequency = 10U}, { 0 }, { 0 }}},
      {.msg = {{0x201, 0, 6, .max_counter = 15U, .frequency = 50U}, { 0 }, { 0 }}},
    };
    static const CanMsg HYUNDAI_PEDAL_INTERCEPTOR_TX_MSGS[] = {
      {0x340, 0, 8}, {0x4F1, 0, 4}, {0x485, 0, 8}, {0x200, 0, 6},
    };
    hyundai_pedal_interceptor = true;
    hyundai_pedal_interceptor_rx = &hyundai_pedal_interceptor_rx_checks[
      sizeof(hyundai_pedal_interceptor_rx_checks) / sizeof(hyundai_pedal_interceptor_rx_checks[0]) - 1U];
    hyundai_pedal_interceptor_cruise_rx = hyundai_pedal_interceptor_rx - 1;
    return BUILD_SAFETY_CFG(hyundai_pedal_interceptor_rx_checks, HYUNDAI_PEDAL_INTERCEPTOR_TX_MSGS);
  }
  return hyundai_init_carrot(hyundai_legacy);

  safety_config ret;
  if (hyundai_longitudinal) {
    static RxCheck hyundai_long_rx_checks[] = {
      HYUNDAI_COMMON_RX_CHECKS(false)
      // Use CLU11 (buttons) to manage controls allowed instead of SCC cruise state
      {.msg = {{0x4F1, 0, 4, .ignore_checksum = true, .max_counter = 15U, .frequency = 50U}, { 0 }, { 0 }}},
    };

    ret = BUILD_SAFETY_CFG(hyundai_long_rx_checks, HYUNDAI_LONG_TX_MSGS);
  } else if (hyundai_camera_scc) {
    static RxCheck hyundai_cam_scc_rx_checks[] = {
      HYUNDAI_COMMON_RX_CHECKS(false)
      HYUNDAI_SCC12_ADDR_CHECK(2)
    };

    ret = BUILD_SAFETY_CFG(hyundai_cam_scc_rx_checks, HYUNDAI_CAMERA_SCC_TX_MSGS);
  } else {
    static RxCheck hyundai_rx_checks[] = {
       HYUNDAI_COMMON_RX_CHECKS(false)
       HYUNDAI_SCC12_ADDR_CHECK(0)
    };

    ret = BUILD_SAFETY_CFG(hyundai_rx_checks, HYUNDAI_TX_MSGS);
  }
  return ret;
}

static safety_config hyundai_legacy_init(uint16_t param) {
  // older hyundai models have less checks due to missing counters and checksums
  static RxCheck hyundai_legacy_rx_checks[] = {
    HYUNDAI_COMMON_RX_CHECKS(true)
    //HYUNDAI_SCC12_ADDR_CHECK(0)
  };

  hyundai_common_init(param);
  hyundai_init_cruise_buttons(param);
  hyundai_porter_cc = false;
  hyundai_legacy = true;
  hyundai_pedal_interceptor = false;
  hyundai_pedal_interceptor_rx = NULL;

  return hyundai_init_carrot(hyundai_legacy);

  hyundai_longitudinal = false;
  hyundai_camera_scc = false;
  return BUILD_SAFETY_CFG(hyundai_legacy_rx_checks, HYUNDAI_TX_MSGS);
}

const safety_hooks hyundai_hooks = {
  .init = hyundai_init,
  .rx = hyundai_rx_hook,
  .tx = hyundai_tx_hook,
  .fwd = hyundai_fwd_hook,
  .get_counter = hyundai_get_counter,
  .get_checksum = hyundai_get_checksum,
  .compute_checksum = hyundai_compute_checksum,
};

const safety_hooks hyundai_legacy_hooks = {
  .init = hyundai_legacy_init,
  .rx = hyundai_rx_hook,
  .tx = hyundai_tx_hook,
  .fwd = hyundai_fwd_hook,
  .get_counter = hyundai_get_counter,
  .get_checksum = hyundai_get_checksum,
  .compute_checksum = hyundai_compute_checksum,
};
