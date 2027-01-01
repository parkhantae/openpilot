//! Native Porter target/driver-cue binding; all actuation stays in card and Panda.
use crate::{config::Config, controller::Command, inputs::Inputs, parameters::Parameters, Error};
use openpilot_cereal::car_capnp::car_control;
use openpilot_control_policy::porter::{self as policy, lead, pedal};

#[derive(Default)]
pub struct Feedback {
    pub stock: f64,
    pub available: bool,
    pub faulted: bool,
    pub dashboard: f64,
    pub left: f64,
    pub right: f64,
    pub manual: bool,
    pub stamp: u64,
    pub healthy: bool,
    pub radar_stamp: u64,
    pub follow: f64,
}
#[derive(Default)]
pub struct Porter {
    pub lead: lead::Tracker,
    cancel: lead::LowSpeedCancel,
    capture: pedal::Capture,
}

fn rising(i: &Inputs) -> bool {
    let plan = &i.longitudinal;
    let mut previous = plan.speed;
    !plan.stop
        && !plan.speeds.is_empty()
        && plan.acceleration.is_finite()
        && plan.acceleration > 0.
        && plan.speed.is_finite()
        && plan.speed >= 0.
        && matches!(plan.x_state, 0 | 1 | 2)
        && matches!(plan.traffic_state, 0 | 2)
        && plan.speeds.iter().all(|v| {
            let valid = v.is_finite() && *v >= previous - 1e-5;
            previous = *v;
            valid
        })
}
fn minimum_target(values: impl IntoIterator<Item = Option<f64>>) -> Option<f64> {
    values
        .into_iter()
        .flatten()
        .filter(|v| v.is_finite() && (0. ..=250.).contains(v))
        .reduce(f64::min)
}

impl Porter {
    pub fn write(
        &mut self,
        config: &Config,
        i: &Inputs,
        command: &Command,
        params: &mut impl Parameters,
        mut cc: car_control::Builder<'_>,
        desired: f64,
    ) -> Result<(), Error> {
        if config.passive
            || config.fingerprint != policy::CAR
            || !config.pcm_cruise
            || config.openpilot_long
        {
            return Ok(());
        }
        let cs = &i.car;
        let f = &i.porter;
        let mode = params.integer("SpeedFromPCM")?;
        let dedicated = params.boolean("PorterGapUse")?;
        let level = (usize::from(i.selfdrive.personality) + 1).clamp(1, 4);
        let key = if dedicated {
            ["PorterGap1", "PorterGap2", "PorterGap3", "PorterGap4"][level - 1]
        } else {
            ["TFollowGap1", "TFollowGap2", "TFollowGap3", "TFollowGap4"][level - 1]
        };
        let gap = lead::gap_time(
            level,
            dedicated,
            params.integer(key)?,
            f.healthy.then_some(f.follow),
        );
        let reaction = lead::reaction(params.integer("PorterLeadReactionTime")?, dedicated);
        let spacing = (f64::from(params.integer("CruiseButtonTest2")?) * 0.01).max(0.3);
        let ratio = cs.cluster_ratio;
        let ratio_valid = ratio.is_finite() && (0.5..=1.5).contains(&ratio);
        let valid = i.car_current && cs.can_valid && !cs.can_timeout && !f.faulted;
        let healthy = valid && f.healthy && ratio_valid;
        let lead_one = &i.radar.lead;
        let plan = i
            .longitudinal
            .speeds
            .last()
            .copied()
            .filter(|v| v.is_finite())
            .map(|v| v * 3.6 / if ratio_valid { ratio } else { 1. });
        let nav = i
            .carrot_fresh
            .then_some(desired)
            .filter(|v| v.is_finite() && *v > 0.);
        self.lead.observe_stock(cs.cruise_enabled, valid);
        {
            let mut hud = cc.reborrow().get_hud_control()?;
            hud.set_porter_recovery_allowed(healthy);
            if mode != 1 && command.enabled && cs.cruise_enabled {
                let existing = f64::from(hud.reborrow_as_reader().get_set_speed()) * 3.6;
                let target = if let Some(nav) = nav {
                    existing.min(nav).max(30.)
                } else {
                    existing
                };
                let target = self.lead.update(&lead::Input {
                    now: i.now,
                    target,
                    stock: f.stock,
                    speed: cs.speed,
                    distance: lead_one.distance,
                    relative: lead_one.relative_speed,
                    visible: lead_one.status,
                    radar: lead_one.radar,
                    sample: f.radar_stamp,
                    gap,
                    reaction,
                    ratio,
                    spacing,
                    recovery: healthy,
                    planner_rising: healthy && rising(i),
                    adaptive: dedicated,
                });
                hud.set_set_speed((target / 3.6) as f32);
                hud.set_porter_accel_ready(self.lead.recovery_ready);
            }
        }
        let cancel_enabled = params.boolean("PorterAutoCancelBelow30")?;
        let threshold = lead::cancel_speed(params.integer("PorterAutoCancelSpeed")?);
        let auto_min = if cancel_enabled {
            threshold.max(30.)
        } else {
            30.
        };
        let auto = config.porter_auto_set && params.boolean("PorterAutoSetMain")?;
        let eligible = mode == 0 && valid && (command.enabled || auto);
        let selected = (cs.cluster.is_finite() && cs.cluster > 0.).then_some(cs.cluster);
        let mut lead_limit = None;
        if healthy
            && lead_one.status
            && [cs.speed, lead_one.distance, lead_one.relative_speed]
                .into_iter()
                .all(f64::is_finite)
            && cs.speed >= 0.
            && lead_one.distance > 0.
        {
            let speed = (cs.speed + lead_one.relative_speed).max(0.) * 3.6 / ratio;
            if lead::target(
                160.,
                cs.speed,
                lead_one.distance,
                lead_one.relative_speed,
                gap,
                reaction,
                ratio,
            ) <= threshold.max(30.)
                && speed < threshold
            {
                lead_limit = Some(speed);
            }
        }
        let forecast =
            minimum_target([healthy.then_some(plan).flatten(), selected, nav, lead_limit]);
        let current_plan = plan.and_then(|predicted| {
            if predicted == 0. {
                Some(0.)
            } else if healthy && i.longitudinal.speed.is_finite() && i.longitudinal.speed >= 0. {
                Some(predicted.max(i.longitudinal.speed * 3.6 / ratio))
            } else {
                None
            }
        });
        let current = minimum_target([current_plan, selected, nav, lead_limit]);
        let cancel = self.cancel.update(
            i.now,
            current,
            eligible && command.enabled && cancel_enabled,
            cs.cruise_enabled,
            threshold,
        );
        let speed_ok = policy::speed_valid(f.dashboard, f.left, f.right);
        let mut cruise = cc.reborrow().get_cruise_control()?;
        if cancel {
            cruise.set_cancel(true);
            cruise.set_resume(false);
        }
        if eligible
            && auto
            && healthy
            && f.available
            && !cs.cruise_enabled
            && forecast.is_some_and(|v| v >= auto_min - 1e-5 && v <= 160.)
            && speed_ok
            && !cruise.reborrow_as_reader().get_cancel()
        {
            cruise.set_resume(true);
        }
        let cancel = cruise.reborrow_as_reader().get_cancel();
        let resume = cruise.reborrow_as_reader().get_resume();
        drop(cruise);
        let capture_ok = healthy
            && mode == 0
            && params.integer("AutoGasSyncSpeed")? > 0
            && !params.boolean("DisengageOnAccelerator")?
            && command.enabled
            && cs.cruise_enabled
            && f.available
            && cs.drive
            && !(cs.brake || cs.brake_hold || cs.parking_brake || f.manual || cancel || resume)
            && speed_ok
            && (30. - 1e-5..=160. + 1e-5).contains(&f.stock);
        let observed = f.stamp as f64 * 1e-9;
        if self.capture.observe(observed, cs.gas, capture_ok) {
            let speed = (f.dashboard + 0.5).floor();
            if (30. ..=160.).contains(&speed) && speed >= f.stock + 1. - 1e-5 {
                self.capture.speed = speed;
                self.capture.stamp = f.stamp;
                self.capture.until = observed + 0.5;
            }
        }
        let mut hud = cc.reborrow().get_hud_control()?;
        hud.set_porter_pedal_set_speed(0.);
        hud.set_porter_pedal_set_time(0);
        if self.capture.stamp > 0 {
            let target = minimum_target([plan, selected, nav]).unwrap_or(0.);
            let safe = rising(i)
                && pedal::safe(
                    self.capture.speed,
                    target,
                    cs.speed,
                    lead_one.distance,
                    lead_one.relative_speed,
                    lead_one.status,
                    self.lead.holding(i.now),
                    gap,
                    reaction,
                    spacing,
                    ratio,
                );
            if !capture_ok
                || observed > self.capture.until
                || !safe
                || (cs.cluster - self.capture.speed).abs() > 0.5
            {
                self.capture.clear();
            } else {
                self.lead.sync_driver_speed(self.capture.speed);
                hud.set_set_speed((self.capture.speed / 3.6) as f32);
                hud.set_porter_accel_ready(true);
                if f.stock >= self.capture.speed - 0.5 {
                    self.capture.clear();
                } else {
                    hud.set_porter_pedal_set_speed(self.capture.speed as f32);
                    hud.set_porter_pedal_set_time(self.capture.stamp);
                }
            }
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use openpilot_cereal::car_capnp::car_params;

    struct Settings;
    impl Parameters for Settings {
        fn integer(&mut self, key: &'static str) -> Result<i32, Error> {
            Ok(match key {
                "PorterAutoCancelSpeed" => 30,
                "CruiseButtonTest2" => 30,
                "TFollowGap1" => 110,
                "PorterLeadReactionTime" => 80,
                _ => 0,
            })
        }
        fn boolean(&mut self, key: &'static str) -> Result<bool, Error> {
            Ok(matches!(
                key,
                "PorterAutoSetMain" | "PorterAutoCancelBelow30"
            ))
        }
        fn float(&mut self, _: &'static str) -> Result<f64, Error> {
            Ok(0.)
        }
        fn string(&mut self, _: &'static str) -> Result<Option<String>, Error> {
            Ok(None)
        }
        fn put_integer(&mut self, _: &'static str, _: i32) -> Result<(), Error> {
            Ok(())
        }
        fn put_boolean(&mut self, _: &'static str, _: bool) -> Result<(), Error> {
            Ok(())
        }
    }
    fn config() -> Config {
        let mut message = capnp::message::Builder::new_default();
        let mut cp = message.init_root::<car_params::Builder>();
        cp.set_car_fingerprint(policy::CAR);
        cp.set_brand("hyundai");
        cp.set_pcm_cruise(true);
        let mut safety = cp.init_safety_configs(1).get(0);
        safety.set_safety_model(car_params::SafetyModel::Hyundai);
        safety.set_safety_param(policy::AUTO_SET_PROFILE);
        Config::decode(&capnp::serialize::write_message_to_words(&message)).unwrap()
    }
    fn input() -> Inputs {
        let mut i = Inputs::default();
        i.car_current = true;
        i.car.can_valid = true;
        i.car.cluster_ratio = 1.;
        i.car.cluster = 50.;
        i.car.drive = true;
        i.car.speed = 50. / 3.6;
        i.porter.healthy = true;
        i.porter.available = true;
        i.porter.dashboard = 50.;
        i.porter.left = 50.;
        i.porter.right = 50.;
        i.porter.follow = 1.1;
        i.longitudinal.speed = 50. / 3.6;
        i.longitudinal.speeds = vec![50. / 3.6];
        i
    }
    fn command(enabled: bool) -> Command {
        Command {
            enabled,
            lateral: false,
            longitudinal: false,
            left: false,
            right: false,
            assistant_id: String::new(),
            accel: 0.,
            target: 0.,
            jerk: 0.,
            curvature: 0.,
            torque: 0.,
            angle: 0.,
            parallax: false,
            log: Default::default(),
            errors: Vec::new(),
        }
    }
    fn flags(
        porter: &mut Porter,
        config: &Config,
        i: &Inputs,
        enabled: bool,
        desired: f64,
    ) -> (bool, bool) {
        let mut message = capnp::message::Builder::new_default();
        let mut cc = message.init_root::<car_control::Builder>();
        cc.reborrow()
            .init_hud_control()
            .set_set_speed((50. / 3.6) as f32);
        porter
            .write(config, i, &command(enabled), &mut Settings, cc, desired)
            .unwrap();
        let cruise = message
            .get_root_as_reader::<car_control::Reader>()
            .unwrap()
            .get_cruise_control()
            .unwrap();
        (cruise.get_cancel(), cruise.get_resume())
    }
    #[test]
    fn porter_standby_request_requires_matching_profile_current_feedback_and_all_speeds() {
        let cfg = config();
        let mut i = input();
        assert_eq!(
            flags(&mut Porter::default(), &cfg, &i, false, 50.),
            (false, true)
        );
        i.porter.left = 29.;
        assert_eq!(
            flags(&mut Porter::default(), &cfg, &i, false, 50.),
            (false, false)
        );
        i.porter.left = 50.;
        i.porter.healthy = false;
        assert_eq!(
            flags(&mut Porter::default(), &cfg, &i, false, 50.),
            (false, false)
        );
        i.porter.healthy = true;
        let mut cfg = cfg;
        cfg.porter_auto_set = false;
        assert_eq!(
            flags(&mut Porter::default(), &cfg, &i, false, 50.),
            (false, false)
        );
        cfg.porter_auto_set = true;
        cfg.fingerprint = "HYUNDAI_IONIQ_5".into();
        assert_eq!(
            flags(&mut Porter::default(), &cfg, &i, false, 50.),
            (false, false)
        );
    }
    #[test]
    fn porter_low_navigation_target_vetoes_standby_set() {
        let mut i = input();
        i.carrot_fresh = true;
        assert_eq!(
            flags(&mut Porter::default(), &config(), &i, false, 25.),
            (false, false)
        );
    }
    #[test]
    fn porter_future_slowdown_does_not_cancel_until_current_target_is_low() {
        let mut i = input();
        i.car.cruise_enabled = true;
        i.porter.stock = 50.;
        i.longitudinal.speeds = vec![20. / 3.6];
        let mut porter = Porter::default();
        let cfg = config();
        for tick in 0..100 {
            i.now = tick as f64 * 0.01;
            assert!(!flags(&mut porter, &cfg, &i, true, 50.).0);
        }
        i.longitudinal.speed = 20. / 3.6;
        for tick in 100..130 {
            i.now = tick as f64 * 0.01;
            assert!(!flags(&mut porter, &cfg, &i, true, 50.).0);
        }
        i.now = 1.3;
        assert!(flags(&mut porter, &cfg, &i, true, 50.).0);
    }
}
