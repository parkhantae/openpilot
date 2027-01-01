//! Porter II EV conventional cruise. Only bounded OEM buttons, never gas or brake actuation.
//! Driver intent, timing and limits follow c3-pht-porter ef165cf8.
pub mod buttons;
pub mod lead;
pub mod main_set;
pub mod pedal;

pub const CAR: &str = "HYUNDAI_PORTER_II_EV";
pub const MIN_KPH: f64 = 30.;
pub const MAX_KPH: f64 = 160.;
pub const PEDAL_HOLD_S: f64 = 1.;
// ClassicCgwBlinker owns 1024 in optimized. Classic Porter uses a separate
// marker; the separate CAN-FD hook continues to interpret 32768 as Kick.
pub const PROFILE: u16 = 32769;
pub const AUTO_SET_PROFILE: u16 = 47233;
pub const SAMPLE_MAX_S: f64 = 0.008;
pub const PRESS_INTERVAL_S: f64 = 0.015;

pub fn speed_valid(cluster: f64, left: f64, right: f64) -> bool {
    [cluster, left, right]
        .into_iter()
        .all(|v| v.is_finite() && (MIN_KPH - 1e-5..=MAX_KPH + 1e-5).contains(&v))
}

pub fn timely(age: f64) -> bool {
    age.is_finite() && (0. ..=SAMPLE_MAX_S + 1e-9).contains(&age)
}

pub fn continuous(previous: Option<f64>, now: f64) -> bool {
    now.is_finite() && previous.is_none_or(|last| (0. ..=0.1 + 1e-9).contains(&(now - last)))
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Phase {
    #[default]
    Idle,
    Armed,
    Press,
    Release,
    Wait,
}

#[derive(Default)]
pub struct Stats {
    pub requests: u64,
    pub acks: u64,
    pub timeouts: u64,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn porter_cancel_respects_press_spacing_when_oem_frames_arrive_early() {
        let mut cancel = buttons::Cancel::default();
        let mut positive = Vec::new();
        for tick in 0..6 {
            if cancel.update(tick as f64 * 0.01, Some(tick + 1), true, true, true, false) == Some(4)
            {
                positive.push(tick);
            }
        }
        assert_eq!(positive, vec![0, 2, 4]);
    }

    fn main_input(tick: u64) -> main_set::Input {
        main_set::Input {
            now: tick as f64 * 0.01,
            key: Some(tick / 2 + 1),
            age: if tick % 2 == 0 { 0.002 } else { 0.012 },
            main_pressed: tick < 2,
            manual: 0,
            blocked: false,
            request: true,
            stock: false,
            configured: true,
            gas: (20..120).contains(&tick),
            release_eligible: true,
        }
    }
    #[test]
    fn porter_one_driver_release_is_one_bounded_press() {
        let mut set = main_set::MainSet::default();
        let mut sent = Vec::new();
        for tick in 0..500 {
            if let Some(b) = set.update(&main_input(tick)) {
                sent.push((tick, b));
            }
        }
        assert_eq!(
            sent,
            vec![
                (120, 2),
                (122, 2),
                (124, 2),
                (126, 2),
                (128, 2),
                (130, 2),
                (132, 0)
            ]
        );
        assert_eq!(set.stats.requests, 1);
        assert_eq!(set.stats.timeouts, 1);
    }
    #[test]
    fn porter_no_main_short_taps_and_invalid_release_do_not_start() {
        for variant in 0..5 {
            let mut set = main_set::MainSet::default();
            for tick in 0..180 {
                let mut i = main_input(tick);
                match variant {
                    0 => i.main_pressed = false,
                    1 => i.gas = (20..60).contains(&tick),
                    2 => i.configured = false,
                    3 if tick >= 120 => i.release_eligible = false,
                    4 if tick >= 120 => i.request = false,
                    _ => {}
                }
                assert!(set.update(&i).is_none(), "variant {variant} tick {tick}");
            }
        }
    }
    #[test]
    fn porter_new_pedal_and_driver_button_interrupt_the_press() {
        for change in 0..4 {
            let mut set = main_set::MainSet::default();
            for tick in 0..123 {
                let mut i = main_input(tick);
                if tick >= 122 {
                    match change {
                        0 => i.gas = true,
                        1 => i.manual = 4,
                        2 => i.blocked = true,
                        _ => i.stock = true,
                    }
                }
                let button = set.update(&i);
                if tick >= 122 {
                    assert_ne!(button, Some(2));
                }
            }
        }
    }
    #[test]
    fn porter_late_frame_cannot_spend_an_old_release() {
        let mut set = main_set::MainSet::default();
        for tick in 0..180 {
            let mut i = main_input(tick);
            if (120..140).contains(&tick) {
                i.age = 0.02;
            }
            assert!(set.update(&i).is_none());
        }
    }
    #[test]
    fn porter_option_off_preserves_main_and_requires_new_intent() {
        let mut set = main_set::MainSet::default();
        for tick in 0..180 {
            let mut i = main_input(tick);
            i.configured = !(10..110).contains(&tick);
            assert!(set.update(&i).is_none());
        }
        assert!(set.main && set.known);
    }
    #[test]
    fn porter_wheels_independently_enforce_the_ecu_speed_floor() {
        assert!(speed_valid(40., 38., 38.));
        for bad in [29.9, 160.1, f64::NAN, f64::INFINITY] {
            assert!(!speed_valid(40., bad, 40.));
            assert!(!speed_valid(bad, 40., 40.));
        }
    }
    #[test]
    fn porter_speed_requests_have_releases_and_exhaust_the_budget() {
        let mut buttons = buttons::Buttons::default();
        let mut last = None;
        let mut presses = 0;
        for tick in 0..800 {
            let now = tick as f64 * 0.01;
            let input = buttons::Input {
                now,
                key: Some(tick / 2 + 1),
                target: 49.,
                current: 50.,
                enabled: true,
                stock: true,
                blocked: false,
                manual: false,
                press_s: 0.08,
                gap_s: 0.3,
                retry_limit: 2,
                accel_ready: false,
                decel_recovery: false,
            };
            if let Some(button) = buttons.update(&input) {
                if button != 0 {
                    if let Some(t) = last {
                        assert!(now - t >= 0.015 - 1e-9);
                    }
                    last = Some(now);
                    presses += 1;
                }
            }
        }
        assert!(presses <= 9);
        assert_eq!(buttons.stats.requests, 3);
        assert!(buttons.exhausted && buttons.unavailable());
    }
    #[test]
    fn porter_driver_has_priority_over_a_speed_request() {
        let mut buttons = buttons::Buttons::default();
        let mut i = buttons::Input {
            now: 0.,
            key: Some(1),
            target: 70.,
            current: 50.,
            enabled: true,
            stock: true,
            blocked: false,
            manual: false,
            press_s: 0.08,
            gap_s: 0.3,
            retry_limit: 2,
            accel_ready: false,
            decel_recovery: false,
        };
        assert_eq!(buttons.update(&i), Some(1));
        i.now = 0.02;
        i.key = Some(2);
        i.manual = true;
        assert_eq!(buttons.update(&i), None);
        assert!(!buttons.busy());
    }
    #[test]
    fn porter_future_low_target_does_not_cancel_without_confirmation() {
        let mut cancel = lead::LowSpeedCancel::default();
        for tick in 0..30 {
            assert!(!cancel.update(tick as f64 * 0.01, Some(29.), true, true, 30.));
        }
        assert!(cancel.update(0.3, Some(29.), true, true, 30.));
        assert!(cancel.update(0.31, Some(60.), true, true, 30.));
        assert!(!cancel.update(0.32, Some(29.), true, false, 30.));
    }
    #[test]
    fn porter_gap_parameters_remain_separate() {
        assert_eq!(lead::gap_time(1, true, 60, None), 0.6);
        assert_eq!(lead::gap_time(4, true, 0, None), 2.);
        assert_eq!(lead::gap_time(1, false, 0, None), 1.1);
        assert_eq!(lead::gap_time(1, true, 60, Some(1.4)), 1.4);
        assert_eq!(lead::cancel_speed(0), 30.);
        assert_eq!(lead::cancel_speed(25), 25.);
    }
    #[test]
    fn porter_close_lead_vetoes_active_pedal_speed_capture() {
        assert!(!pedal::safe(
            60., 80., 15., 10., -5., true, false, 1.3, 8., 0.3, 1.
        ));
        assert!(pedal::safe(
            60., 80., 15., 0., 0., false, false, 1.3, 8., 0.3, 1.
        ));
        assert!(!pedal::safe(
            60., 80., 15., 0., 0., false, true, 1.3, 8., 0.3, 1.
        ));
    }
    #[test]
    fn porter_first_confirmed_oem_speed_initializes_once() {
        let mut sync = pedal::SpeedSync::default();
        let mut found = Vec::new();
        for tick in 0..160 {
            let stock = tick >= 124;
            if let Some(speed) = sync.update(
                tick as f64 * 0.01,
                (20..120).contains(&tick),
                stock,
                true,
                (120..125).contains(&tick),
                50.,
                if tick < 130 { 50. } else { 49. },
            ) {
                found.push(speed);
            }
        }
        assert_eq!(found, vec![50.]);
    }
}
