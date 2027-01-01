//! Porter bindings for the native car interface. No Python controller is launched.
use super::{
    controller_settings::Settings,
    parser_inputs::Channel,
    state::State,
    wire::{get, CanWriter, Values},
    Error,
};
use openpilot_can::Frame;
use openpilot_cereal::car_capnp::{car_control, car_state};
use openpilot_control_policy::porter::{self as policy, buttons, main_set, pedal};

#[derive(Default)]
pub struct Porter {
    pub main: main_set::MainSet,
    pub buttons: buttons::Buttons,
    pub cancel: buttons::Cancel,
    pub pedal: pedal::Set,
    logged: (u64, u64, u64, u64, u64, u64, bool, bool, bool),
}

/// Native CAN envelopes use BOOTTIME; never subtract them from MONOTONIC.
pub fn dispatch_ns(_fallback: u64) -> u64 {
    #[cfg(feature = "native")]
    {
        let t = rustix::time::clock_gettime(rustix::time::ClockId::Boottime);
        t.tv_sec as u64 * 1_000_000_000 + t.tv_nsec as u64
    }
    #[cfg(not(feature = "native"))]
    {
        _fallback
    }
}

pub fn update_state(
    state: &mut State,
    mut ret: car_state::Builder<'_>,
    now: u64,
) -> Result<(), Error> {
    let mut cruise = ret.reborrow().get_cruise_state()?;
    cruise.set_non_adaptive(true);
    cruise.set_enabled(false);
    cruise.set_available(false);
    cruise.set_speed(0.);
    drop(cruise);
    let fresh = state.metric
        && ret.reborrow_as_reader().get_can_valid()
        && [
            ("E_EMS11", 8, 100_000_000),
            ("TCS13", 8, 100_000_000),
            ("ELECT_GEAR", 8, 100_000_000),
            ("TCS15", 4, 300_000_000),
        ]
        .into_iter()
        .all(|(name, size, age)| {
            state
                .inputs
                .message_fresh(Channel::Pt, name, size, now, age)
        });
    if !fresh {
        ret.set_acc_faulted(true);
        return Ok(());
    }
    let pt = &state.inputs.pt;
    let brake =
        pt.signal("TCS13", "DriverOverride")? == 2. || pt.signal("TCS13", "DriverBraking")? == 1.;
    let hold = pt.signal("TCS15", "AVH_LAMP")? == 2.;
    let park = pt.signal("TCS13", "PBRAKE_ACT")? != 0.;
    ret.set_brake_pressed(brake);
    ret.set_brake_hold_active(hold);
    ret.set_parking_brake(park);
    ret.set_brake_lights(pt.signal("TCS13", "BrakeLight")? != 0. || brake);
    let target = pt.signal("E_EMS11", "Cruise_Limit_Target")?;
    let fault = pt.signal("TCS13", "ACCEnable")? != 0.
        || !target.is_finite()
        || !(target == 0. || (30. ..=160.).contains(&target));
    ret.set_acc_faulted(fault);
    if fault {
        return Ok(());
    }
    let active = target > 0. && !(brake || hold || park);
    if active {
        state.main_enabled = true;
    }
    let mut cruise = ret.reborrow().get_cruise_state()?;
    cruise.set_available(state.main_enabled || active);
    cruise.set_enabled(active);
    cruise.set_speed(if active { (target / 3.6) as f32 } else { 0. });
    Ok(())
}

impl Porter {
    pub fn diagnostic(&mut self) -> Option<String> {
        let state = (
            self.main.stats.requests,
            self.main.stats.acks,
            self.main.stats.timeouts,
            self.buttons.stats.requests,
            self.buttons.stats.acks,
            self.buttons.stats.timeouts,
            self.main.known,
            self.main.main,
            self.buttons.unavailable(),
        );
        if state == self.logged {
            return None;
        }
        self.logged = state;
        Some(format!("porter_native main_known={} main={} set_status={} set_requests={} set_acks={} set_timeouts={} button_status={} button_requests={} button_acks={} button_timeouts={} unavailable={}",
            self.main.known, self.main.main, self.main.status, state.0, state.1, state.2,
            self.buttons.status, state.3, state.4, state.5, state.8))
    }
    pub fn messages(
        &mut self,
        writer: &mut CanWriter,
        state: &State,
        cc: car_control::Reader<'_>,
        settings: &Settings,
        clu: &Values,
        monotonic_ns: u64,
    ) -> Result<Vec<Frame>, Error> {
        let now_ns = dispatch_ns(state.inputs.pt.last_update);
        let now = now_ns as f64 * 1e-9;
        let cs = state.out.get_root_as_reader::<car_state::Reader<'_>>()?;
        let cruise = cs.get_cruise_state()?;
        let control = cc.get_cruise_control()?;
        let hud = cc.get_hud_control()?;
        let stamp = state.inputs.stamp(Channel::Pt, "CLU11");
        let fresh = state
            .inputs
            .message_fresh(Channel::Pt, "CLU11", 4, now_ns, 100_000_000);
        let key = fresh.then_some(stamp);
        let age = if fresh {
            (now_ns - stamp) as f64 * 1e-9
        } else {
            f64::INFINITY
        };
        let manual_button = state.cruise_buttons.back().copied().unwrap_or(0);
        let main_button = state.main_buttons.back().copied().unwrap_or(0) != 0
            || get(clu, "CF_Clu_CruiseSwMain")? != 0.;
        let manual = manual_button != 0 || main_button;
        let valid = state.metric && cs.get_can_valid() && !cs.get_can_timeout();
        let pedal_block =
            cs.get_brake_pressed() || cs.get_brake_hold_active() || cs.get_parking_brake();
        let blocked = !valid
            || cs.get_acc_faulted()
            || cs.get_gas_pressed()
            || pedal_block
            || cs.get_standstill()
            || cs.get_gear_shifter()? != car_state::GearShifter::Drive
            || control.get_resume()
            || settings.speed_from_pcm == 1;
        let cancel = self.cancel.update(
            now,
            key,
            control.get_cancel(),
            cruise.get_enabled(),
            fresh && valid,
            manual,
        );
        let cancel_busy = self.cancel.busy() || cancel.is_some();
        let main_busy = self.main.busy();
        let capture = self.pedal.update(&pedal::Input {
            now: monotonic_ns as f64 * 1e-9,
            stamp: hud.get_porter_pedal_set_time(),
            speed: f64::from(hud.get_porter_pedal_set_speed()),
            current: f64::from(cruise.get_speed()) * 3.6,
            key,
            enabled: cc.get_enabled() && cruise.get_enabled() && settings.speed_from_pcm == 0,
            blocked: blocked
                || cancel_busy
                || main_busy
                || control.get_cancel()
                || self.buttons.busy(),
            manual,
            gas: cs.get_gas_pressed(),
            age,
        });
        let capture_busy = self.pedal.busy() || capture.is_some();
        let speed_button = self.buttons.update(&buttons::Input {
            now,
            key,
            target: f64::from(hud.get_set_speed()) * 3.6,
            current: f64::from(cruise.get_speed()) * 3.6,
            enabled: cc.get_enabled() && cruise.get_enabled() && !cancel_busy && !main_busy,
            stock: cruise.get_enabled(),
            blocked: blocked || cancel_busy || main_busy || capture_busy,
            manual,
            press_s: f64::from(settings.spam[0]) * 0.01,
            gap_s: f64::from(settings.spam[1]) * 0.01,
            retry_limit: settings.spam[2],
            accel_ready: hud.get_porter_accel_ready(),
            decel_recovery: settings.speed_from_pcm == 0
                && state.settings.get_bool("PorterDecelRetry")?
                && hud.get_porter_recovery_allowed(),
        });
        let wheel = cs.get_wheel_speeds()?;
        let release_eligible = cruise.get_available()
            && state.metric
            && cs.get_gear_shifter()? == car_state::GearShifter::Drive
            && policy::speed_valid(
                f64::from(cs.get_v_ego_cluster()) * 3.6,
                f64::from(wheel.get_fl()) * 3.6,
                f64::from(wheel.get_rr()) * 3.6,
            );
        let configured = state.config.porter_profile == policy::AUTO_SET_PROFILE
            && state.settings.get_bool("PorterAutoSetMain")?;
        let set = self.main.update(&main_set::Input {
            now,
            key,
            age,
            main_pressed: main_button,
            manual: manual_button,
            blocked: !fresh
                || !valid
                || cs.get_acc_faulted()
                || pedal_block
                || settings.speed_from_pcm != 0,
            request: control.get_resume()
                && !control.get_cancel()
                && !cancel_busy
                && !cs.get_gas_pressed()
                && release_eligible,
            stock: cruise.get_enabled(),
            configured,
            gas: cs.get_gas_pressed(),
            release_eligible,
        });
        let button = if cancel_busy {
            cancel
        } else if capture_busy {
            capture
        } else {
            speed_button.or(set)
        };
        let Some(button) = button else {
            return Ok(Vec::new());
        };
        let mut data = clu.clone();
        let counter = ((get(&data, "CF_Clu_AliveCnt1")? as u8).wrapping_add(1)) & 15;
        data.insert("CF_Clu_CruiseSwState".into(), f64::from(button));
        data.insert("CF_Clu_AliveCnt1".into(), f64::from(counter));
        // The parity covers both switch fields and the new OEM-relative counter.
        let main = u32::from(get(&data, "CF_Clu_CruiseSwMain")? != 0.);
        let switch =
            u32::from(button) | (main << 3) | ((get(&data, "CF_Clu_SldMainSW")? as u32 & 1) << 4);
        data.insert(
            "CF_Clu_ParityBit1".into(),
            f64::from((switch.count_ones() + u32::from(counter).count_ones()) & 1),
        );
        Ok(vec![writer.frame("CLU11", 0, &data, None)?])
    }
}

#[cfg(test)]
mod tests {
    use super::super::{
        config::CarConfig,
        parameters::{parameters, ParamsInput},
        state::CanSetup,
    };
    use super::*;
    use openpilot_cereal::car_capnp::car_params;
    use openpilot_params::Params;
    use std::path::Path;

    #[test]
    fn porter_parameter_profile_is_independent_of_camera_and_radar_preferences() {
        for configured in [false, true] {
            let temp = tempfile::tempdir().unwrap();
            let p = Params::open(temp.path(), "d").unwrap();
            p.put("HyundaiCameraSCC", b"2").unwrap();
            p.put("EnableRadarTracks", b"3").unwrap();
            p.put_bool("PorterAutoSetMain", configured).unwrap();
            p.put_bool("ClassicCgwBlinker", true).unwrap();
            let message = parameters(ParamsInput {
                candidate: policy::CAR,
                fingerprints: &[],
                firmware: &[],
                alpha_long: true,
                is_release: false,
                settings: &p,
            })
            .unwrap();
            let cp = message.get_root_as_reader::<car_params::Reader>().unwrap();
            assert!(
                !cp.get_openpilot_longitudinal_control() && !cp.get_alpha_longitudinal_available()
            );
            assert!(cp.get_pcm_cruise() && cp.get_radar_unavailable());
            let configs = cp.get_safety_configs().unwrap();
            assert_eq!(configs.len(), 1);
            assert_eq!(
                configs.get(0).get_safety_param(),
                if configured {
                    policy::AUTO_SET_PROFILE
                } else {
                    policy::PROFILE
                }
            );
            assert_eq!(configs.get(0).get_safety_param() & 1024, 0);
        }
    }
    #[test]
    fn porter_native_packet_preserves_template_and_advances_counter_and_parity() {
        let temp = tempfile::tempdir().unwrap();
        let p = Params::open(temp.path(), "d").unwrap();
        p.put("SpeedFromPCM", b"0").unwrap();
        p.put("AutoEngage", b"2").unwrap();
        let message = parameters(ParamsInput {
            candidate: policy::CAR,
            fingerprints: &[],
            firmware: &[],
            alpha_long: false,
            is_release: false,
            settings: &p,
        })
        .unwrap();
        let bytes = capnp::serialize::write_message_to_words(&message);
        let config = CarConfig::decode(&bytes, &p).unwrap();
        let path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../../opendbc_repo/opendbc/dbc/hyundai_kia_generic.dbc");
        let mut state = State::new(
            config,
            p,
            CanSetup {
                path: &path,
                fingerprints: &[],
                now_ns: 1_000_000_000,
            },
        )
        .unwrap();
        assert!(!state.main_enabled); // AutoEngage=2 is not evidence of physical MAIN.
        let mut writer = CanWriter::from_dbc(std::sync::Arc::clone(&state.inputs.pt.dbc));
        let values: Values = [
            ("CF_Clu_CruiseSwState", 0.),
            ("CF_Clu_CruiseSwMain", 0.),
            ("CF_Clu_AliveCnt1", 7.),
            ("CF_Clu_ParityBit1", 1.),
            ("CF_Clu_SPEED_UNIT", 0.),
            ("CF_Clu_Vanz", 50.),
            ("CF_Clu_SldMainSW", 0.),
        ]
        .into_iter()
        .map(|(key, value)| (key.into(), value))
        .collect();
        let frame = writer.frame("CLU11", 0, &values, None).unwrap();
        state
            .inputs
            .pt
            .update(&[openpilot_can::Packet {
                mono_time: 1_000_000_000,
                frames: vec![frame],
            }])
            .unwrap();
        let clu = state.inputs.values(Channel::Pt, "CLU11").unwrap();
        // This component fixture supplies carState directly rather than
        // running State::update, which normally imports the cluster units.
        assert_eq!(get(&clu, "CF_Clu_SPEED_UNIT").unwrap(), 0.);
        state.metric = true;
        {
            let mut cs = state.out.get_root::<car_state::Builder>().unwrap();
            cs.set_can_valid(true);
            cs.set_gear_shifter(car_state::GearShifter::Drive);
            let mut cruise = cs.reborrow().init_cruise_state();
            cruise.set_available(true);
            cruise.set_enabled(true);
            cruise.set_speed((50. / 3.6) as f32);
        }
        let mut cc_message = capnp::message::Builder::new_default();
        {
            let mut cc = cc_message.init_root::<car_control::Builder>();
            cc.set_enabled(true);
            cc.init_hud_control().set_set_speed((49. / 3.6) as f32);
        }
        let cc = cc_message
            .get_root_as_reader::<car_control::Reader>()
            .unwrap();
        let settings = Settings::new(state.limits, &state.settings).unwrap();
        let mut porter = Porter::default();
        let frames = porter
            .messages(&mut writer, &state, cc, &settings, &clu, 1_000_000_000)
            .unwrap();
        assert_eq!(frames.len(), 1);
        let out = &frames[0];
        assert_eq!((out.address, out.bus, out.data.len()), (0x4f1, 0, 4));
        assert_eq!(out.data[0] & 7, 2);
        assert_eq!(out.data[3] >> 4, 8);
        assert_eq!(
            (out.data[0] >> 5) & 1,
            (((out.data[0] & 31).count_ones() + 8_u8.count_ones()) & 1) as u8
        );
        assert!(porter
            .messages(&mut writer, &state, cc, &settings, &clu, 1_000_000_000)
            .unwrap()
            .is_empty());
    }
}
