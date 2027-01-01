use super::{continuous, Phase, Stats, MAX_KPH, MIN_KPH, PRESS_INTERVAL_S};

#[derive(Default)]
pub struct Buttons {
    pub phase: Phase,
    pub pending_release: bool,
    pub exhausted: bool,
    pub fault: bool,
    pub decel_only: bool,
    pub recovery_used: bool,
    pub stats: Stats,
    pub status: &'static str,
    pub preferred_delay: f64,
    last_key: Option<u64>,
    sample_key: Option<u64>,
    sample_since: f64,
    slot_since: Option<f64>,
    delay: f64,
    request_delay: f64,
    last_time: Option<f64>,
    last_press: Option<f64>,
    next_request: f64,
    started: f64,
    baseline: f64,
    direction: f64,
    hold: f64,
    slots: u8,
    limit: u8,
    releases: u8,
    acknowledged: bool,
    attempts: u8,
    decel_timeouts: u8,
    confirm_acceleration: bool,
    accel_since: Option<f64>,
    recovery_due: Option<f64>,
    recovery_inflight: bool,
}

pub struct Input {
    pub now: f64,
    pub key: Option<u64>,
    pub target: f64,
    pub current: f64,
    pub enabled: bool,
    pub stock: bool,
    pub blocked: bool,
    pub manual: bool,
    pub press_s: f64,
    pub gap_s: f64,
    pub retry_limit: i32,
    pub accel_ready: bool,
    pub decel_recovery: bool,
}

impl Buttons {
    pub fn unavailable(&self) -> bool {
        self.exhausted || self.fault || self.decel_only
    }
    pub fn busy(&self) -> bool {
        self.phase == Phase::Press || self.pending_release
    }
    fn interrupt(&mut self, fresh: bool) -> Option<u8> {
        self.pending_release |=
            self.phase == Phase::Press || (self.phase == Phase::Release && self.releases == 0);
        self.phase = Phase::Idle;
        if fresh && self.pending_release {
            self.pending_release = false;
            Some(0)
        } else {
            None
        }
    }
    fn discard_recovery(&mut self) {
        self.recovery_due = None;
        if self.recovery_inflight {
            self.exhausted = true;
            self.recovery_inflight = false;
        }
    }
    pub fn update(&mut self, i: &Input) -> Option<u8> {
        if !i.stock {
            self.recovery_used = false;
            self.decel_only = false;
            self.discard_recovery();
        }
        if i.key != self.sample_key {
            self.sample_key = i.key;
            self.sample_since = i.now;
        }
        let mut fresh = i.key.is_some() && i.key != self.last_key;
        let bypass =
            i.manual || i.blocked || !i.enabled || self.pending_release || !i.now.is_finite();
        if self.delay > 0. && !bypass && fresh && i.now - self.sample_since < self.delay - 1e-9 {
            let since = *self.slot_since.get_or_insert(i.now);
            if i.now - since >= 0.1 - 1e-9 {
                self.delay = 0.;
                self.slot_since = None;
            } else {
                fresh = false;
            }
        } else {
            self.slot_since = None;
        }
        if fresh {
            self.last_key = i.key;
        }
        if !i.now.is_finite() || self.last_time.is_some_and(|t| i.now < t) {
            self.discard_recovery();
            self.fault = true;
            self.status = "clock_fault";
            return if i.manual {
                None
            } else {
                self.interrupt(fresh)
            };
        }
        if !continuous(self.last_time, i.now) {
            self.accel_since = None;
            self.discard_recovery();
        }
        self.last_time = Some(i.now);
        if i.manual {
            self.discard_recovery();
            self.decel_only = false;
            self.decel_timeouts = 0;
            self.delay = self.preferred_delay;
            self.confirm_acceleration = false;
            self.accel_since = None;
            self.phase = Phase::Idle;
            self.pending_release = false;
            self.fault = false;
            self.attempts = 0;
            self.exhausted = false;
            self.next_request = i.now + 0.3;
            self.status = "manual";
            return None;
        }
        if !i.enabled {
            self.discard_recovery();
            self.decel_timeouts = 0;
            self.delay = self.preferred_delay;
            self.confirm_acceleration = false;
            self.accel_since = None;
            self.fault = false;
            self.attempts = 0;
            if !self.decel_only {
                self.exhausted = false;
            }
            self.next_request = i.now + 0.3;
            self.status = "inactive";
            return self.interrupt(fresh);
        }
        let valid = [i.target, i.current, i.press_s, i.gap_s]
            .into_iter()
            .all(f64::is_finite)
            && (MIN_KPH..=MAX_KPH).contains(&(i.target + 0.5).floor())
            && (MIN_KPH..=MAX_KPH).contains(&(i.current + 0.5).floor())
            && i.press_s > 0.
            && i.gap_s >= 0.;
        if i.blocked || !valid || i.key.is_none() {
            self.discard_recovery();
            self.accel_since = None;
            self.next_request = i.now + 0.3;
            self.status = if valid { "blocked" } else { "invalid_input" };
            return self.interrupt(fresh);
        }
        let current = (i.current + 0.5).floor();
        let target = (i.target + 0.5).floor();
        let recovery_response =
            self.recovery_inflight && self.direction < 0. && current < self.baseline;
        if !i.decel_recovery || (i.target - current > -1. + 1e-5 && !recovery_response) {
            let active = self.recovery_inflight;
            self.discard_recovery();
            if active {
                self.status = "retry_exhausted";
                return self.interrupt(fresh);
            }
        }
        if self.confirm_acceleration {
            if i.target - current >= 1. - 1e-5 {
                self.accel_since.get_or_insert(i.now);
            } else {
                self.accel_since = None;
            }
        }
        if self.pending_release {
            self.next_request = i.now + 0.3_f64.max(i.gap_s);
            self.status = "release";
            return self.interrupt(fresh);
        }
        if self.fault {
            self.status = "fault";
            return None;
        }
        if self.exhausted {
            let Some(due) = self.recovery_due else {
                self.status = "retry_exhausted";
                return None;
            };
            if i.now > due + 0.2 {
                self.recovery_due = None;
                self.status = "retry_exhausted";
                return None;
            }
            if i.now < due || !fresh {
                self.status = "recovery_wait";
                return None;
            }
            self.recovery_due = None;
            self.recovery_used = true;
            self.recovery_inflight = true;
            self.decel_only = true;
            self.exhausted = false;
            self.phase = Phase::Idle;
            self.next_request = i.now;
        }
        if self.decel_only
            && (!i.decel_recovery || i.target - current > -1. + 1e-5)
            && !recovery_response
        {
            self.status = "decel_only";
            return self.interrupt(fresh);
        }
        if self.phase != Phase::Idle {
            let change = current - self.baseline;
            if change * self.direction < 0. {
                self.fault = true;
                self.status = "wrong_direction";
                return self.interrupt(fresh);
            }
            if change * self.direction > 0. {
                if !self.acknowledged {
                    self.stats.acks += 1;
                    self.attempts = 0;
                    self.exhausted = false;
                    self.recovery_inflight = false;
                    self.decel_timeouts = 0;
                    self.preferred_delay = self.request_delay;
                }
                self.acknowledged = true;
            }
            if i.now - self.started >= 0.5 && !self.acknowledged {
                self.stats.timeouts += 1;
                self.attempts = self.attempts.saturating_add(1);
                self.decel_timeouts = if self.direction < 0. {
                    self.decel_timeouts.saturating_add(1)
                } else {
                    0
                };
                if self.recovery_inflight || self.attempts > i.retry_limit.clamp(0, 2) as u8 {
                    self.exhausted = true;
                    if i.decel_recovery
                        && self.decel_timeouts == 3
                        && self.attempts == 3
                        && !self.recovery_used
                    {
                        self.recovery_due = Some(i.now + 3.0_f64.max(i.gap_s));
                        self.delay = 0.01 - self.request_delay;
                    }
                    self.recovery_inflight = false;
                    self.status = "retry_exhausted";
                    return self.interrupt(fresh);
                }
                self.delay = 0.01 - self.request_delay;
                self.next_request = i.now + 0.5_f64.max(i.gap_s);
                self.status = "retry_wait";
                return self.interrupt(fresh);
            }
            if self.phase == Phase::Press
                && (self.acknowledged
                    || self.slots >= self.limit
                    || i.now - self.started >= self.hold - 1e-9)
            {
                self.phase = Phase::Release;
                self.releases = 0;
            }
            if self.phase == Phase::Release {
                self.status = "release";
                if fresh {
                    self.releases += 1;
                    if self.releases >= 2 {
                        self.phase = Phase::Wait;
                    }
                    return Some(0);
                }
                return None;
            }
            if self.phase == Phase::Wait {
                self.status = if self.acknowledged {
                    "acknowledged"
                } else {
                    "waiting_ack"
                };
                if !self.acknowledged || i.now < self.next_request {
                    return None;
                }
                self.phase = Phase::Idle;
            }
        }
        if self.phase == Phase::Idle {
            if (i.target - current).abs() < 1. - 1e-5 || i.now < self.next_request {
                self.status = "at_target_or_cooldown";
                return None;
            }
            if target > current
                && self.confirm_acceleration
                && !i.accel_ready
                && self.accel_since.is_none_or(|t| i.now - t < 0.5 - 1e-9)
            {
                self.status = "accel_confirm";
                return None;
            }
            if !fresh {
                self.status = "waiting_frame";
                return None;
            }
            self.direction = if target > current { 1. } else { -1. };
            self.confirm_acceleration = self.direction < 0.;
            self.accel_since = None;
            self.baseline = current;
            self.started = i.now;
            self.request_delay = self.delay;
            self.hold = i.press_s.clamp(0.04, 0.06);
            self.limit = (self.hold / 0.02 - 1e-9).ceil() as u8;
            self.slots = 0;
            self.next_request = i.now + 0.3_f64.max(i.gap_s);
            self.acknowledged = false;
            self.phase = Phase::Press;
            self.stats.requests += 1;
        }
        self.status = "press";
        if fresh {
            self.slots += 1;
            if self
                .last_press
                .is_none_or(|t| i.now - t >= PRESS_INTERVAL_S - 1e-9)
            {
                self.last_press = Some(i.now);
                return Some(if self.direction > 0. { 1 } else { 2 });
            }
        }
        None
    }
}

#[derive(Default)]
pub struct Cancel {
    pub phase: Phase,
    pub stats: Stats,
    key: Option<u64>,
    last: Option<f64>,
    last_press: Option<f64>,
    started: f64,
    next: f64,
    frames: u8,
    group: u8,
}
impl Cancel {
    pub fn busy(&self) -> bool {
        self.phase != Phase::Idle
    }
    pub fn update(
        &mut self,
        now: f64,
        key: Option<u64>,
        requested: bool,
        stock: bool,
        valid: bool,
        manual: bool,
    ) -> Option<u8> {
        let clock = continuous(self.last, now);
        self.last = Some(now);
        let fresh = key.is_some() && key != self.key;
        if manual || !requested || !stock || !valid || !clock {
            if self.phase == Phase::Press {
                self.phase = Phase::Release;
            }
            if !requested || !stock {
                self.group = 0;
                self.next = 0.;
            }
            if self.phase == Phase::Release && fresh && !manual {
                self.phase = Phase::Idle;
                self.key = key;
                return Some(0);
            }
            if self.phase != Phase::Release {
                self.phase = Phase::Idle;
            }
            return None;
        }
        if self.phase == Phase::Press && (now - self.started >= 0.06 - 1e-9 || self.frames >= 3) {
            self.phase = Phase::Release;
        }
        if self.phase == Phase::Release {
            if fresh {
                self.key = key;
                self.phase = Phase::Wait;
                self.next = now
                    + if self.group >= 3 {
                        self.group = 0;
                        3.
                    } else {
                        0.5
                    };
                return Some(0);
            }
            return None;
        }
        if self.phase != Phase::Press {
            if now < self.next || !fresh {
                return None;
            }
            self.phase = Phase::Press;
            self.started = now;
            self.frames = 0;
            self.group += 1;
            self.stats.requests += 1;
        }
        if fresh {
            self.key = key;
            if self
                .last_press
                .is_some_and(|t| now - t < PRESS_INTERVAL_S - 1e-9)
            {
                return None;
            }
            self.frames += 1;
            self.last_press = Some(now);
            return Some(4);
        }
        None
    }
}
