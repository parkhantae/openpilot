use super::{continuous, timely, Stats, PEDAL_HOLD_S, PRESS_INTERVAL_S};

#[derive(Default)]
pub struct MainSet {
    pub main: bool,
    pub known: bool,
    pub armed: bool,
    pub pressing: bool,
    pub pending_release: bool,
    pub stats: Stats,
    pub status: &'static str,
    previous_main: bool,
    previous_stock: bool,
    previous_gas: bool,
    last_key: Option<u64>,
    sent_key: Option<u64>,
    last_time: Option<f64>,
    last_press: Option<f64>,
    main_since: Option<f64>,
    gas_since: Option<f64>,
    release_since: Option<f64>,
    release_deadline: Option<f64>,
    started: f64,
    slots: u8,
    next_request: f64,
    quiet_until: f64,
    awaiting: bool,
}

pub struct Input {
    pub now: f64,
    pub key: Option<u64>,
    pub age: f64,
    pub main_pressed: bool,
    pub manual: u8,
    pub blocked: bool,
    pub request: bool,
    pub stock: bool,
    pub configured: bool,
    pub gas: bool,
    pub release_eligible: bool,
}

impl MainSet {
    pub fn busy(&self) -> bool {
        self.pressing || self.pending_release
    }
    fn send(&mut self, i: &Input, button: u8) -> Option<u8> {
        self.sent_key = i.key;
        self.quiet_until = i.now + 3.;
        if button == 2 {
            self.last_press = Some(i.now);
        }
        Some(button)
    }
    pub fn update(&mut self, i: &Input) -> Option<u8> {
        let clock_ok = continuous(self.last_time, i.now);
        self.last_time = i.now.is_finite().then_some(i.now);
        let fresh = i.key.is_some() && i.key != self.last_key;
        if fresh {
            self.last_key = i.key;
        }
        let tx_fresh = i.key.is_some() && i.key != self.sent_key;
        let stock_rising = i.stock && !self.previous_stock;
        self.previous_stock = i.stock;
        let interrupted = !clock_ok
            || !i.configured
            || i.blocked
            || i.main_pressed
            || i.manual != 0
            || i.gas
            || !i.release_eligible
            || (!i.request && !i.stock);
        if self.awaiting && interrupted {
            self.awaiting = false;
            self.status = "interrupted";
            self.next_request = self.next_request.max(self.quiet_until);
        }
        if self.awaiting && i.now - self.started > 0.5 + 1e-9 {
            self.awaiting = false;
            self.stats.timeouts += 1;
            self.status = "no_response";
            self.next_request = self.next_request.max(self.quiet_until);
        }
        if stock_rising {
            if self.awaiting && !interrupted {
                self.stats.acks += 1;
                self.status = "engaged";
            }
            self.awaiting = false;
            if i.configured && !i.main_pressed {
                self.main = true;
                self.known = true;
                self.main_since.get_or_insert(i.now);
            }
        }
        if fresh {
            if i.main_pressed && !self.previous_main {
                self.main = !self.main;
                self.known = true;
                self.armed = self.main && i.configured;
                self.main_since = self.main.then_some(i.now);
            }
            self.previous_main = i.main_pressed;
        }
        if i.blocked || i.manual == 4 || !clock_ok || !i.configured {
            self.armed = false;
        }
        let intent_ok = self.main
            && self.known
            && i.configured
            && clock_ok
            && !i.blocked
            && !i.main_pressed
            && i.manual == 0
            && !i.stock;
        if !intent_ok {
            self.gas_since = None;
            self.release_since = None;
        } else if i.gas {
            self.release_since = None;
            self.release_deadline = None;
            if !self.previous_gas {
                self.gas_since = Some(i.now);
            }
        } else if self.previous_gas {
            let qualified = self
                .gas_since
                .is_some_and(|t| i.now - t >= PEDAL_HOLD_S - 1e-9)
                && i.release_eligible;
            self.gas_since = None;
            self.release_since = qualified.then_some(i.now);
            self.release_deadline = self.release_since.map(|_| {
                if i.request && self.main_since.is_some_and(|t| i.now < t + 0.5) {
                    (i.now + 0.5).min(self.main_since.unwrap_or(i.now) + 0.6)
                } else {
                    i.now + 0.1
                }
            });
        }
        self.previous_gas = i.gas;
        if !i.release_eligible
            || !intent_ok
            || i.gas
            || self.release_deadline.is_some_and(|t| i.now > t + 1e-9)
        {
            self.release_since = None;
            self.release_deadline = None;
        }
        if self.release_since.is_some() && i.request {
            self.armed = true;
        }
        let eligible = intent_ok && self.armed && i.release_eligible && i.request && !i.gas;
        if !eligible {
            self.pending_release |= self.pressing;
            self.pressing = false;
        }
        if self.pending_release {
            if tx_fresh && !i.main_pressed && i.manual == 0 {
                self.pending_release = false;
                self.next_request = self.next_request.max(i.now + 3.);
                return self.send(i, 0);
            }
            return None;
        }
        if !eligible {
            return None;
        }
        if self.pressing {
            if i.now - self.started >= 0.12 - 1e-9 || self.slots >= 6 {
                self.pressing = false;
                self.pending_release = true;
                if tx_fresh {
                    self.pending_release = false;
                    self.next_request = self.next_request.max(i.now + 3.);
                    return self.send(i, 0);
                }
            } else if fresh && tx_fresh && timely(i.age) {
                self.slots += 1;
                if self
                    .last_press
                    .is_none_or(|t| i.now - t >= PRESS_INTERVAL_S - 1e-9)
                {
                    return self.send(i, 2);
                }
            }
            return None;
        }
        if self.release_since.is_none()
            || !self.main_since.is_some_and(|t| i.now - t >= 0.5 - 1e-9)
            || i.now < self.next_request - 1e-9
            || !fresh
            || !tx_fresh
            || !timely(i.age)
        {
            return None;
        }
        self.release_since = None;
        self.release_deadline = None;
        self.pressing = true;
        self.started = i.now;
        self.slots = 1;
        self.awaiting = true;
        self.stats.requests += 1;
        self.status = "pending";
        self.next_request = i.now + 3.;
        self.send(i, 2)
    }
}
