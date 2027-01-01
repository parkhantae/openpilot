use super::{continuous, MIN_KPH};

pub const DEFAULT_GAPS: [f64; 4] = [1., 1.3, 1.6, 2.];
pub const COMMON_GAPS: [f64; 4] = [1.1, 1.2, 1.4, 1.6];
pub fn gap_time(level: usize, dedicated: bool, configured: i32, applied: Option<f64>) -> f64 {
    if let Some(t) = applied.filter(|v| v.is_finite() && (0.3..=30.).contains(v)) {
        return t;
    }
    if (40..=300).contains(&configured) {
        return f64::from(configured) * 0.01;
    }
    (if dedicated { DEFAULT_GAPS } else { COMMON_GAPS })[level.clamp(1, 4) - 1]
}
pub fn reaction(value: i32, dedicated: bool) -> f64 {
    if dedicated && (40..=80).contains(&value) {
        f64::from(value) * 0.1
    } else {
        8.
    }
}
pub fn desired_distance(speed: f64, gap: f64) -> f64 {
    7.0_f64.max(5. + speed * gap)
}
pub fn margin(speed: f64, distance: f64, relative: f64, gap: f64, reaction: f64) -> f64 {
    distance + relative.min(0.) * reaction - desired_distance(speed, gap)
}
pub fn target(
    target: f64,
    speed: f64,
    distance: f64,
    relative: f64,
    gap: f64,
    reaction: f64,
    ratio: f64,
) -> f64 {
    if relative > 0.2 || margin(speed, distance, relative, gap, reaction) >= 0. {
        target
    } else {
        MIN_KPH.max(target.min((speed + relative).max(0.) * 3.6 / ratio))
    }
}

pub struct Input {
    pub now: f64,
    pub target: f64,
    pub stock: f64,
    pub speed: f64,
    pub distance: f64,
    pub relative: f64,
    pub visible: bool,
    pub radar: bool,
    pub sample: u64,
    pub gap: f64,
    pub reaction: f64,
    pub ratio: f64,
    pub spacing: f64,
    pub recovery: bool,
    pub planner_rising: bool,
    pub adaptive: bool,
}

#[derive(Default)]
pub struct Tracker {
    pub recovery_ready: bool,
    adaptive: bool,
    stock: Option<bool>,
    last: Option<f64>,
    seen: Option<f64>,
    distance: f64,
    relative: f64,
    opening: Option<f64>,
    cap: Option<(f64, f64)>,
    last_target: Option<f64>,
    clear: Option<f64>,
    open_road: Option<f64>,
    vision_since: Option<f64>,
    vision_ceiling: f64,
    vision_samples: u32,
    vision_sample: u64,
    vision_seen: f64,
}
impl Tracker {
    fn reset_vision(&mut self) {
        self.vision_since = None;
        self.vision_samples = 0;
        self.vision_sample = 0;
    }
    pub fn observe_stock(&mut self, on: bool, valid: bool) {
        if !valid {
            return;
        }
        if on && self.stock == Some(false) {
            *self = Self {
                stock: Some(on),
                ..Self::default()
            };
        }
        self.stock = Some(on);
    }
    pub fn sync_driver_speed(&mut self, speed: f64) {
        self.cap = None;
        self.last_target = Some(speed);
        self.reset_vision();
    }
    pub fn holding(&self, now: f64) -> bool {
        self.seen.is_some_and(|t| (0. ..=0.6).contains(&(now - t)))
    }
    pub fn update(&mut self, i: &Input) -> f64 {
        self.recovery_ready = false;
        if ![i.now, i.target, i.stock, i.speed, i.ratio]
            .into_iter()
            .all(f64::is_finite)
            || i.speed < 0.
            || !(0.5..=1.5).contains(&i.ratio)
        {
            self.clear = None;
            self.open_road = None;
            self.reset_vision();
            return [Some(i.target), Some(i.stock), self.last_target]
                .into_iter()
                .flatten()
                .filter(|v| v.is_finite())
                .reduce(f64::min)
                .unwrap_or(MIN_KPH);
        }
        if self.adaptive != i.adaptive {
            *self = Self {
                stock: self.stock,
                adaptive: i.adaptive,
                ..Self::default()
            };
        }
        let previous = self.last;
        let dt = previous.map_or(0., |t| i.now - t);
        if i.adaptive && !continuous(previous, i.now) {
            let cap = i
                .target
                .min(i.stock)
                .min(self.last_target.unwrap_or(i.stock));
            *self = Self {
                stock: self.stock,
                adaptive: true,
                last: Some(i.now),
                last_target: Some(cap),
                ..Self::default()
            };
            return cap;
        }
        self.last = Some(i.now);
        let fresh =
            i.visible && i.distance.is_finite() && i.relative.is_finite() && i.distance > 0.;
        if fresh {
            self.distance = i.distance;
            self.relative = i.relative;
            self.seen = Some(i.now);
        }
        let held = !fresh && self.holding(i.now);
        if held {
            self.distance = 0.1_f64.max(self.distance + self.relative.min(0.) * dt.max(0.));
        }
        if !i.adaptive {
            return self.legacy(i, fresh, held);
        }
        let spacing_ok = i.spacing.is_finite() && i.spacing >= 0.3;
        let spacing = if spacing_ok { i.spacing } else { 0.3 };
        let recovery = i.recovery && spacing_ok;
        let mut cap = i.target;
        let mut clear = !i.visible && !held;
        let mut confirm_vision = false;
        if fresh || held {
            let response = if (4. ..=8.).contains(&i.reaction) {
                i.reaction
            } else {
                8.
            };
            let margin = self.distance - desired_distance(i.speed, i.gap);
            let lead = (i.speed + self.relative).max(0.);
            let lead_kph = lead * 3.6 / i.ratio;
            let steps = ((i.stock - MIN_KPH.max(lead_kph)).max(0.) - 1e-9)
                .ceil()
                .max(0.);
            let approach = response + steps * spacing;
            cap = cap.min(MIN_KPH.max(
                (lead + margin / if margin > 0. { approach } else { response }) * 3.6 / i.ratio,
            ));
            clear = fresh
                && (self.relative >= -0.2 || i.planner_rising)
                && margin + self.relative.min(0.) * approach >= 0.;
            confirm_vision = !i.radar
                && fresh
                && recovery
                && i.planner_rising
                && self.distance >= 40.0_f64.max(2. * (self.distance - margin))
                && margin + self.relative.min(0.) * approach >= 5.;
        }
        let mut pending = false;
        if !confirm_vision
            || self.last_target.is_none()
            || cap > i.stock - 1. + 1e-5
            || i.sample == 0
            || i.sample < self.vision_sample
        {
            self.reset_vision();
        } else {
            let new_sample = i.sample != self.vision_sample;
            if new_sample {
                self.vision_sample = i.sample;
                self.vision_seen = i.now;
            }
            let ceiling = if self.vision_since.is_some() {
                self.vision_ceiling
            } else {
                self.last_target.unwrap_or(i.stock)
            };
            if i.now - self.vision_seen > 0.1 + 1e-9 || cap >= ceiling - 1e-5 {
                self.reset_vision();
            } else {
                if self.vision_since.is_none() {
                    self.vision_since = Some(i.now);
                    self.vision_ceiling = ceiling;
                    self.vision_samples = 1;
                } else if new_sample {
                    self.vision_samples += 1;
                }
                pending = !self
                    .vision_since
                    .is_some_and(|t| i.now - t >= 0.15 - 1e-9 && self.vision_samples >= 3);
                if pending {
                    cap = i
                        .target
                        .min(self.last_target.unwrap_or(i.stock))
                        .min(i.stock);
                }
            }
        }
        if !recovery || !clear {
            self.clear = None;
        } else {
            self.clear.get_or_insert(i.now);
        }
        self.recovery_ready = self.clear.is_some_and(|t| i.now - t >= 0.5 - 1e-9) && !pending;
        if !(recovery && clear && (!i.visible || (fresh && self.relative > 0.2))) {
            self.open_road = None;
        } else {
            self.open_road.get_or_insert(i.now);
        }
        let rise = if self.open_road.is_some_and(|t| i.now - t >= 1. - 1e-9) {
            3.0_f64.min(1. / spacing)
        } else {
            1.8
        };
        cap = match self.last_target {
            None => cap.min(i.stock),
            Some(last) if cap > last => {
                cap.min(last + if self.recovery_ready { rise * dt } else { 0. })
            }
            Some(_) => cap,
        };
        if !recovery || !clear {
            cap = cap.min(i.stock);
        }
        self.last_target = Some(cap);
        cap
    }
    fn legacy(&mut self, i: &Input, fresh: bool, held: bool) -> f64 {
        if !fresh && !held {
            self.seen = None;
            self.opening = None;
            self.cap = None;
            self.recovery_ready = i.recovery && !i.visible;
            return if self.recovery_ready {
                i.target
            } else {
                i.target.min(i.stock)
            };
        }
        if fresh && self.relative > 0.2 {
            self.opening.get_or_insert(i.now);
        } else {
            self.opening = None;
        }
        let opening = self.opening.is_some_and(|t| i.now - t >= 0.5);
        let relative = if opening {
            self.relative
        } else {
            self.relative.min(0.2)
        };
        let mut cap = target(
            i.target,
            i.speed,
            self.distance,
            relative,
            i.gap,
            i.reaction,
            i.ratio,
        );
        if opening {
            self.cap = None;
        } else if cap < i.target.min(i.stock) {
            self.cap = Some((cap, i.now));
        }
        if let Some((old, t)) = self.cap {
            if (0. ..=0.6).contains(&(i.now - t)) {
                cap = cap.min(old);
            } else {
                self.cap = None;
            }
        }
        let clear = fresh && margin(i.speed, self.distance, self.relative, i.gap, i.reaction) >= 0.;
        self.recovery_ready = i.recovery && clear && self.cap.is_none();
        if (!opening && !clear) || !i.recovery {
            cap = cap.min(i.stock);
        }
        cap
    }
}

pub fn cancel_speed(value: i32) -> f64 {
    if (10..=60).contains(&value) {
        f64::from(value)
    } else {
        30.
    }
}
#[derive(Default)]
pub struct LowSpeedCancel {
    pub active: bool,
    since: Option<f64>,
    last: Option<f64>,
    threshold: f64,
}
impl LowSpeedCancel {
    pub fn update(
        &mut self,
        now: f64,
        target: Option<f64>,
        eligible: bool,
        stock: bool,
        threshold: f64,
    ) -> bool {
        if self.threshold != threshold {
            self.threshold = threshold;
            self.since = None;
        }
        let clock = continuous(self.last, now);
        self.last = now.is_finite().then_some(now);
        if !eligible || !stock {
            self.since = None;
            self.active = false;
            return false;
        }
        if self.active {
            return true;
        }
        if !clock || !target.is_some_and(|v| v.is_finite() && v >= 0. && v < threshold - 1e-5) {
            self.since = None;
            return false;
        }
        self.active = now - *self.since.get_or_insert(now) >= 0.3 - 1e-9;
        self.active
    }
}
