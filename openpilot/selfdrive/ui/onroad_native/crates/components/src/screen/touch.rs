//! 손가락이 닿은 자리를 할 일로 바꾼다.
//!
//! 충격 안내가 맨 먼저다. 그다음 C3 는 사이드바와 당근(실험 모드) 버튼을 보고, 남은 곳을 누르면 사이드바를
//! 여닫는다. C4 는 어디를 눌러도 홈으로 간다. 순서와 누르는 때는 기존 UI 와 같다.

use model::{AlertSize, Device, ImpactFeedback, UiSnapshot};
use scene::{Point, Rect};

use crate::shell::sidebar::{self, Button};

/// 화면 밖에서 해 줄 일.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Action {
    /// 설정을 연다. 참이면 토글 화면
    Settings {
        toggles: bool,
    },
    CarrotWeb,
    /// 실험 모드를 바꾼다. 바꿔도 되는지는 받는 쪽이 정한다
    Experimental,
    ChangeGap,
    /// 화면이 쓰지 않은 손길이 끝남
    Tapped,
    /// 충격 안내를 띄운 쪽에 줄 답
    Impact(ImpactFeedback),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Press {
    Down,
    Move,
    Up,
}

/// 누르기 시작한 곳. 떼는 곳이 달라도 이쪽 일이다.
#[derive(Clone, Copy, Debug, PartialEq)]
enum Grip {
    Sidebar(Option<Button>),
    Mark,
    Gap(Option<GapPress>),
    Road,
}

#[derive(Clone, Copy, Debug, PartialEq)]
struct GapPress {
    at: Point,
    start_us: Option<u64>,
}

#[derive(Debug, Default)]
pub(super) struct Touch {
    grip: Option<Grip>,
    pub sidebar_open: bool,
    started: bool,
    secondary_down: u8,
    pub gap_area: Option<Rect>,
}

/// C3 의 당근 자리. 화면(가로) px 이다.
#[derive(Clone, Copy, Debug)]
pub(super) struct Mark {
    pub center: Point,
    pub radius: f32,
}

impl Mark {
    fn has(&self, at: Point) -> bool {
        (at - self.center).length() <= self.radius
    }
}

impl Touch {
    /// 새로 출발하면 사이드바를 닫고 도로만 보여준다. `layouts/main.py`
    pub fn watch(&mut self, now: &UiSnapshot) {
        if now.drive.started && !self.started {
            self.sidebar_open = false;
        }
        self.started = now.drive.started;
        if !Self::gap_enabled(now) {
            self.cancel_gap();
        }
    }

    /// 지금 누르고 있는 사이드바 버튼.
    pub fn pressed(&self) -> Option<Button> {
        match self.grip {
            Some(Grip::Sidebar(button)) => button,
            _ => None,
        }
    }

    pub fn follow(
        &mut self,
        now: &UiSnapshot,
        device: Device,
        mark: Option<Mark>,
        press: Press,
        at: Point,
        time_us: Option<u64>,
    ) -> Option<Action> {
        self.watch(now);
        let on_mark = mark.is_some_and(|mark| mark.has(at));
        let on_gap = Self::gap_enabled(now)
            && self
                .gap_area
                .is_some_and(|r| at.x >= r.x && at.x < r.right() && at.y >= r.y && at.y < r.bottom());
        let status = &now.shell.sidebar;
        match (press, self.grip) {
            (Press::Down, _) => {
                let in_sidebar = self.sidebar_open && at.x < sidebar::WIDTH;
                self.grip = Some(match device {
                    Device::C3 if in_sidebar => Grip::Sidebar(sidebar::hit(status, at)),
                    Device::C3 if on_mark => Grip::Mark,
                    _ if on_gap => {
                        Grip::Gap((self.secondary_down == 0).then(|| GapPress { at, start_us: time_us }))
                    }
                    Device::C3 | Device::C4 => Grip::Road,
                });
                if device == Device::C3 && self.grip == Some(Grip::Road) {
                    self.sidebar_open = !self.sidebar_open;
                }
                None
            }
            (Press::Move, Some(Grip::Sidebar(_))) => {
                self.grip = Some(Grip::Sidebar(sidebar::hit(status, at)));
                None
            }
            (Press::Move, Some(Grip::Gap(Some(gap)))) => {
                if !on_gap || (at - gap.at).length() > Self::gap_movement(device) {
                    self.cancel_gap();
                }
                None
            }
            (Press::Move, _) => None,
            (Press::Up, grip) => {
                self.grip = None;
                match grip? {
                    Grip::Sidebar(_) => self.button(sidebar::hit(status, at)?),
                    Grip::Mark => on_mark.then_some(Action::Experimental),
                    Grip::Gap(gap) => gap
                        .filter(|gap| {
                            on_gap
                                && time_us
                                    .zip(gap.start_us)
                                    .and_then(|(end, start)| end.checked_sub(start))
                                    .is_some_and(|elapsed| elapsed <= 500_000)
                                && (at - gap.at).length() <= Self::gap_movement(device)
                        })
                        .map(|_| Action::ChangeGap),
                    Grip::Road => Some(Action::Tapped),
                }
            }
        }
    }

    fn gap_enabled(now: &UiSnapshot) -> bool {
        now.drive.started
            && !now.car.lost
            && now.car.gap.is_some()
            && !now.drive.alert.as_ref().is_some_and(|alert| alert.size == AlertSize::Full)
    }

    fn gap_movement(device: Device) -> f32 {
        if device == Device::C3 { 35.0 } else { 12.0 }
    }

    pub fn cancel_gap(&mut self) {
        if matches!(self.grip, Some(Grip::Gap(_))) {
            self.grip = Some(Grip::Gap(None));
        }
    }

    pub fn secondary(&mut self, press: Press) {
        match press {
            Press::Down => {
                self.secondary_down = self.secondary_down.saturating_add(1);
                self.cancel_gap();
            }
            Press::Up => self.secondary_down = self.secondary_down.saturating_sub(1),
            Press::Move => {}
        }
    }

    fn button(&mut self, button: Button) -> Option<Action> {
        Some(match button {
            Button::CarrotWeb => Action::CarrotWeb,
            Button::Settings | Button::Microphone => {
                self.sidebar_open = false;
                Action::Settings { toggles: button == Button::Microphone }
            }
        })
    }

    /// 손을 떼는 것을 보지 못했을 때.
    pub fn forget(&mut self) {
        self.grip = None;
        self.secondary_down = 0;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const MARK: Mark = Mark { center: Point::new(2000.0, 100.0), radius: 80.0 };
    const ROAD: Point = Point::new(1200.0, 600.0);
    const SETTINGS: Point = Point::new(100.0, 90.0);
    const WEB: Point = Point::new(150.0, 950.0);

    fn tap(touch: &mut Touch, device: Device, from: Point, to: Point) -> Option<Action> {
        let mut now = UiSnapshot::default();
        now.shell.sidebar.recording_audio = true;
        let mark = (device == Device::C3).then_some(MARK);
        assert_eq!(touch.follow(&now, device, mark, Press::Down, from, Some(0)), None);
        assert_eq!(touch.follow(&now, device, mark, Press::Move, to, Some(10_000)), None);
        touch.follow(&now, device, mark, Press::Up, to, Some(20_000))
    }

    #[test]
    fn tapping_the_road_opens_and_closes_the_sidebar() {
        let mut touch = Touch::default();
        // 닫혀 있으면 왼쪽도 도로다.
        assert_eq!(tap(&mut touch, Device::C3, SETTINGS, SETTINGS), Some(Action::Tapped));
        assert!(touch.sidebar_open);
        tap(&mut touch, Device::C3, ROAD, ROAD);
        assert!(!touch.sidebar_open);
    }

    #[test]
    fn a_new_drive_starts_with_the_sidebar_closed() {
        let mut touch = Touch::default();
        let mut now = UiSnapshot::default();
        now.drive.started = true;
        touch.watch(&now);
        touch.follow(&now, Device::C3, None, Press::Down, ROAD, Some(0));
        touch.follow(&now, Device::C3, None, Press::Up, ROAD, Some(20_000));
        touch.watch(&now);
        assert!(touch.sidebar_open);
        touch.watch(&UiSnapshot::default());
        touch.watch(&now);
        assert!(!touch.sidebar_open);
    }

    #[test]
    fn a_button_acts_where_the_finger_leaves() {
        let mut touch = Touch { sidebar_open: true, ..Touch::default() };
        assert_eq!(tap(&mut touch, Device::C3, SETTINGS, ROAD), None);
        assert_eq!(tap(&mut touch, Device::C3, SETTINGS, WEB), Some(Action::CarrotWeb));
        assert!(touch.sidebar_open, "웹은 위에 겹쳐 뜬다");
        let settings = Some(Action::Settings { toggles: false });
        assert_eq!(tap(&mut touch, Device::C3, SETTINGS, SETTINGS), settings);
        assert!(!touch.sidebar_open);
    }

    #[test]
    fn the_carrot_changes_the_mode_and_leaves_the_sidebar_alone() {
        let mut touch = Touch::default();
        assert_eq!(tap(&mut touch, Device::C3, MARK.center, MARK.center), Some(Action::Experimental));
        assert_eq!(tap(&mut touch, Device::C3, MARK.center, ROAD), None);
        assert!(!touch.sidebar_open);
    }

    #[test]
    fn a_small_screen_only_reports_the_tap() {
        let mut touch = Touch::default();
        let at = Point::new(100.0, 90.0);
        assert_eq!(tap(&mut touch, Device::C4, at, at), Some(Action::Tapped));
        assert!(!touch.sidebar_open);
        // 화면을 쥐기 전에 누른 손가락을 떼도 아무 일이 없다.
        let up = touch.follow(&UiSnapshot::default(), Device::C4, None, Press::Up, at, Some(20_000));
        assert_eq!(up, None);
    }
}
