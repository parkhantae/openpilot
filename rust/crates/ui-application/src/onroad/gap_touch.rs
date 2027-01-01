use openpilot_ui_framework::geometry::{MouseEvent, Point, Rect};

/// One or two neighboring rectangles, leaving other HUD controls outside.
pub(crate) struct GapHit(pub Rect, pub Option<Rect>);

impl GapHit {
    pub fn contains(&self, at: Point) -> bool {
        self.0.contains(at) || self.1.is_some_and(|area| area.contains(at))
    }
}

#[derive(Default)]
pub(super) struct GapTouch {
    pub owns_press: bool,
    start: Option<(Point, f64)>,
    secondary_down: bool,
    pub secondary_in_frame: bool,
}

impl GapTouch {
    pub fn update(
        &mut self,
        hit: Option<&GapHit>,
        event: MouseEvent,
        multitouch: bool,
        max_move: f32,
    ) -> bool {
        if event.pressed {
            self.owns_press = hit.is_some_and(|area| area.contains(event.pos));
            self.start = (self.owns_press && !multitouch).then_some((event.pos, event.time));
            return false;
        }
        let Some((at, time)) = self.start else {
            return false;
        };
        let valid = !multitouch
            && hit.is_some_and(|area| area.contains(at) && area.contains(event.pos))
            && (at.x - event.pos.x).hypot(at.y - event.pos.y) <= max_move
            && (0.0..=0.5).contains(&(event.time - time));
        if !valid || event.released {
            self.start = None;
        }
        event.released && valid
    }

    pub fn watching(&self) -> bool {
        self.start.is_some()
    }

    pub fn observe_secondary(&mut self, events: &[MouseEvent]) {
        self.secondary_in_frame = self.secondary_down;
        for event in events.iter().filter(|event| event.slot == 1) {
            self.secondary_in_frame |= event.pressed || event.down;
            self.secondary_down = event.down;
        }
        if self.secondary_in_frame {
            self.cancel();
        }
    }

    pub fn cancel(&mut self) {
        self.start = None;
    }
}

pub(super) fn next_gap(current: i32, maximum: i32, requested: Option<i32>) -> i32 {
    let maximum = if maximum == 4 { 4 } else { 3 };
    let levels = requested
        .filter(|n| *n > 0)
        .map_or(maximum, |n| n.clamp(2, maximum));
    if (1..levels).contains(&current) {
        current - 1
    } else {
        levels - 1
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn porter_gap_tap_accepts_wide_target_and_rejects_hold_drag_or_two_fingers() {
        let hit = GapHit(
            Rect {
                x: 10.,
                y: 20.,
                width: 150.,
                height: 100.,
            },
            None,
        );
        let hit = Some(&hit);
        let event = |x, time, pressed, released| MouseEvent {
            pos: Point { x, y: 60. },
            time,
            pressed,
            released,
            ..MouseEvent::default()
        };
        for (up_x, up_time, multi, accepted) in [
            (30., 1.1, false, true),
            (30., 1.6, false, false),
            (80., 1.1, false, false),
            (30., 1.1, true, false),
        ] {
            let mut tap = GapTouch::default();
            assert!(!tap.update(hit, event(28., 1., true, false), false, 35.));
            assert!(tap.owns_press);
            assert_eq!(
                tap.update(hit, event(up_x, up_time, false, true), multi, 35.),
                accepted
            );
            assert!(!tap.update(hit, event(up_x, up_time, false, true), multi, 35.));
        }
    }

    #[test]
    fn porter_gap_cycle_matches_legacy_and_respects_vehicle_maximum() {
        let mut level = 3;
        for expected in [2, 1, 0, 3] {
            level = next_gap(level, 4, None);
            assert_eq!(level, expected);
        }
        assert_eq!(next_gap(3, 3, None), 2);
        assert_eq!(next_gap(3, 4, Some(2)), 1);
    }
}
