use super::{continuous, timely, Phase, Stats, MAX_KPH, MIN_KPH, PEDAL_HOLD_S, PRESS_INTERVAL_S};

#[derive(Default)]
pub struct SpeedSync {
    last: Option<f64>,
    gas: bool,
    stock: bool,
    pressed: Option<f64>,
    pending: Option<f64>,
    requested: bool,
}
impl SpeedSync {
    pub fn update(
        &mut self,
        now: f64,
        gas: bool,
        stock: bool,
        valid: bool,
        resume: bool,
        dashboard: f64,
        set_speed: f64,
    ) -> Option<f64> {
        let rising = stock && !self.stock;
        let press = gas && !self.gas;
        let release = !gas && self.gas;
        self.stock = stock;
        self.gas = gas;
        let clock = continuous(self.last, now);
        self.last = now.is_finite().then_some(now);
        if !valid || !clock {
            self.pressed = None;
            self.pending = None;
            return None;
        }
        if gas {
            self.pending = None;
            if !stock && press {
                self.pressed = Some(now);
            } else if stock {
                self.pressed = None;
            }
            return None;
        }
        if release {
            if self.pressed.is_some_and(|t| now - t >= PEDAL_HOLD_S - 1e-9)
                && (!stock || rising)
                && (MIN_KPH..=MAX_KPH).contains(&dashboard)
            {
                self.pending = Some(now);
                self.requested = false;
            }
            self.pressed = None;
        }
        if let Some(start) = self.pending {
            let age = now - start;
            if age <= 0.1 + 1e-9 && resume {
                self.requested = true;
            }
            if !(0. ..=0.5 + 1e-9).contains(&age)
                || (!self.requested && age > 0.1 + 1e-9)
                || (self.requested && !stock && !resume)
            {
                self.pending = None;
            } else if rising && self.requested {
                self.pending = None;
                return (set_speed.is_finite() && (MIN_KPH..=MAX_KPH).contains(&set_speed))
                    .then_some(set_speed);
            }
        }
        None
    }
}

#[derive(Default)]
pub struct Capture {
    last: Option<f64>,
    previous_gas: Option<bool>,
    gas_since: Option<f64>,
    pub speed: f64,
    pub stamp: u64,
    pub until: f64,
}
impl Capture {
    pub fn clear(&mut self) {
        self.speed = 0.;
        self.stamp = 0;
        self.until = 0.;
    }
    pub fn observe(&mut self, now: f64, gas: bool, eligible: bool) -> bool {
        let clock = continuous(self.last, now);
        self.last = Some(now);
        let mut cue = false;
        if !clock || !eligible {
            self.gas_since = None;
            self.clear();
        } else if gas {
            self.clear();
            if self.previous_gas == Some(false) {
                self.gas_since = Some(now);
            }
        } else if self.previous_gas == Some(true) {
            cue = self
                .gas_since
                .is_some_and(|t| now - t >= PEDAL_HOLD_S - 1e-9);
            self.gas_since = None;
        }
        self.previous_gas = Some(gas);
        cue
    }
}

pub fn safe(
    speed: f64,
    target: f64,
    ego: f64,
    distance: f64,
    relative: f64,
    visible: bool,
    held: bool,
    gap: f64,
    reaction: f64,
    spacing: f64,
    ratio: f64,
) -> bool {
    if ![speed, target, ego, gap, reaction, spacing, ratio]
        .into_iter()
        .all(f64::is_finite)
        || !(MIN_KPH..=MAX_KPH).contains(&speed)
        || speed > target + 1e-5
        || ego < 0.
        || !(0.3..=30.).contains(&gap)
        || !(4. ..=8.).contains(&reaction)
        || spacing < 0.3
        || !(0.5..=1.5).contains(&ratio)
    {
        return false;
    }
    if !visible {
        return !held;
    }
    if !distance.is_finite() || !relative.is_finite() || distance <= 0. {
        return false;
    }
    let lead = (ego + relative).max(0.) * 3.6 / ratio;
    let steps = ((speed - MIN_KPH.max(lead)).max(0.) - 1e-9).ceil().max(0.);
    let approach = reaction + steps * spacing;
    let margin = distance - super::lead::desired_distance(ego, gap);
    margin + relative.min(0.) * approach >= 0.
        && speed <= MIN_KPH.max(lead + margin / approach * 3.6 / ratio) + 1e-5
}

#[derive(Default)]
pub struct Set {
    pub phase: Phase,
    pub pending_release: bool,
    pub stats: Stats,
    pub status: &'static str,
    seen: u64,
    stamp: u64,
    key: Option<u64>,
    last_tx: Option<f64>,
    last: Option<f64>,
    started: f64,
    quiet_until: f64,
    baseline: f64,
    speed: f64,
    frames: u8,
}
pub struct Input {
    pub now: f64,
    pub stamp: u64,
    pub speed: f64,
    pub current: f64,
    pub key: Option<u64>,
    pub enabled: bool,
    pub blocked: bool,
    pub manual: bool,
    pub gas: bool,
    pub age: f64,
}
impl Set {
    pub fn busy(&self) -> bool {
        self.phase != Phase::Idle || self.pending_release
    }
    fn abort(&mut self, reason: &'static str) {
        self.pending_release |= self.phase == Phase::Press;
        self.phase = Phase::Idle;
        self.status = reason;
    }
    pub fn update(&mut self, i: &Input) -> Option<u8> {
        let fresh = i.key.is_some() && i.key != self.key;
        if fresh {
            self.key = i.key;
        }
        let new = i.stamp > 0 && i.stamp != self.seen;
        if new {
            self.seen = i.stamp;
        }
        let valid = continuous(self.last, i.now)
            && i.enabled
            && !i.blocked
            && !i.manual
            && !i.gas
            && [i.speed, i.current, i.age].into_iter().all(f64::is_finite)
            && (MIN_KPH - 1e-5..=MAX_KPH + 1e-5).contains(&i.current);
        self.last = Some(i.now);
        if !valid {
            self.abort("interrupted");
        } else if self.phase != Phase::Idle {
            if i.current >= self.speed - 0.5 {
                self.stats.acks += u64::from(self.phase != Phase::Armed);
                self.abort("acknowledged");
            } else if i.current < self.baseline - 0.5 {
                self.abort("wrong_direction");
            } else if self.phase == Phase::Armed && i.now - self.stamp as f64 * 1e-9 > 0.1 {
                self.abort("expired");
            } else if self.phase != Phase::Armed && i.now - self.started > 0.5 {
                self.stats.timeouts += 1;
                self.abort("no_response");
            } else if i.stamp != self.stamp || i.speed != self.speed {
                self.abort("withdrawn");
            }
        }
        if self.pending_release {
            if fresh && !i.manual {
                self.pending_release = false;
                self.last_tx = Some(i.now);
                self.quiet_until = self.quiet_until.max(i.now + 3.);
                return Some(0);
            }
            return None;
        }
        if !valid {
            return None;
        }
        if self.phase == Phase::Idle && new {
            let stamp = i.stamp as f64 * 1e-9;
            if !(MIN_KPH..=MAX_KPH).contains(&i.speed)
                || i.speed < i.current + 1. - 1e-5
                || !(0. ..=0.1).contains(&(i.now - stamp))
                || stamp < self.quiet_until
            {
                self.status = "ineligible";
                return None;
            }
            self.stamp = i.stamp;
            self.speed = i.speed;
            self.baseline = i.current;
            self.phase = Phase::Armed;
        }
        if self.phase == Phase::Armed {
            if !fresh || !timely(i.age) {
                return None;
            }
            self.started = i.now;
            self.frames = 0;
            self.phase = Phase::Press;
            self.stats.requests += 1;
            self.quiet_until = i.now + 3.;
        }
        if self.phase == Phase::Press {
            if i.now - self.started >= 0.06 || self.frames >= 3 {
                self.phase = Phase::Wait;
                if fresh {
                    self.last_tx = Some(i.now);
                    self.quiet_until = self.quiet_until.max(i.now + 3.);
                    return Some(0);
                }
                self.pending_release = true;
            } else if fresh
                && timely(i.age)
                && self.last_tx.is_none_or(|t| i.now - t >= PRESS_INTERVAL_S)
            {
                self.frames += 1;
                self.last_tx = Some(i.now);
                self.status = "press";
                return Some(2);
            }
        }
        None
    }
}
