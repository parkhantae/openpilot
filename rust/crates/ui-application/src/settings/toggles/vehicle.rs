use super::*;
use crate::{params::Read, state::messages};
use openpilot_cereal::car_capnp::car_state;
use openpilot_control_policy::vehicle_preset::{boot_id, Selection, Vehicle, PENDING};

pub(super) const KEY: &str = PENDING;
const DESCRIPTION: &str = "Select while the ignition is off or the car is stopped in Park. The vehicle settings apply after reboot.";
const PENDING_DESCRIPTION: &str = "Vehicle change saved. Reboot the comma to apply it.";

pub(super) fn item(
    context: &Context,
    changes: Rc<RefCell<VecDeque<Change>>>,
) -> Result<ListItem, Error> {
    let mut item = ListItem::new("")?;
    item.title = context.text("Vehicle (restart)");
    let mut action = MultipleButtonAction::new(
        ["Porter II EV", "Ioniq 5 HDA2"]
            .into_iter()
            .map(|name| context.text(name))
            .collect(),
        295.0,
        usize::MAX,
    );
    action.callback = Some(Callback::new(move |index| {
        changes.borrow_mut().push_back(Change::Vehicle(index));
    }));
    item.action = Some(Box::new(action));
    Ok(item)
}

fn allowed(context: &Context) -> Result<bool, crate::Error> {
    let ui = context.ui.borrow();
    if ui.engaged {
        return Ok(false);
    }
    if !ui.ignition && !ui.started {
        return Ok(context.params.boolean("IsOffroad")? && !context.params.boolean("IsOnroad")?);
    }
    let sm = context.messages.borrow();
    let car = sm.state.topic("carState")?;
    let age = (context.now_monotonic)() - car.receive_time;
    Ok(car.seen && car.valid && messages::car_state(&sm.state).is_ok_and(|cs| parked(cs, age)))
}

fn parked(car: car_state::Reader<'_>, age: f64) -> bool {
    if !(0.0..=0.25).contains(&age)
        || !car.get_can_valid()
        || car.get_can_timeout()
        || car.get_gear_shifter() != Ok(car_state::GearShifter::Park)
        || !car.get_standstill()
    {
        return false;
    }
    car.get_wheel_speeds().is_ok_and(|wheels| {
        [
            car.get_v_ego(),
            car.get_v_ego_raw(),
            wheels.get_fl(),
            wheels.get_fr(),
            wheels.get_rl(),
            wheels.get_rr(),
        ]
        .into_iter()
        .all(|speed| speed.abs() <= 0.1)
    })
}

impl Toggles {
    fn vehicle_action(&mut self) -> Result<&mut MultipleButtonAction, Error> {
        self.item(KEY)?
            .action_mut::<MultipleButtonAction>()
            .ok_or(Error::Contract("vehicle choice action missing"))
    }

    pub(super) fn refresh_vehicle_enabled(&mut self) -> Result<(), Error> {
        let enabled = allowed(&self.context)?;
        self.vehicle_action()?.state.enabled = enabled.into();
        Ok(())
    }

    pub(super) fn refresh_vehicle(&mut self) -> Result<(), Error> {
        let pending = self.context.params.bytes(PENDING)?;
        let request = pending.as_deref().and_then(|raw| Selection::read(raw).ok());
        let description = self.context.text(if request.is_some() {
            PENDING_DESCRIPTION
        } else {
            DESCRIPTION
        });
        let current = self.context.params.string("CarSelected3")?;
        let index = Vehicle::CHOICES
            .iter()
            .position(|vehicle| match &request {
                Some(selection) => selection.vehicle == *vehicle,
                None => vehicle.label() == current,
            })
            .unwrap_or(usize::MAX);
        self.item(KEY)?.description = description;
        self.vehicle_action()?.selected = index;
        self.refresh_vehicle_enabled()
    }

    pub(super) fn select_vehicle(&mut self, index: usize) -> Result<(), Error> {
        if let Some(&vehicle) = Vehicle::CHOICES.get(index) {
            let save = || -> Result<(), Error> {
                if allowed(&self.context)? {
                    let selection = Selection::new(vehicle, boot_id()?);
                    let pending = serde_json::to_vec(&selection).map_err(std::io::Error::other)?;
                    self.context.params.put(PENDING, &pending)?;
                }
                Ok(())
            };
            if let Err(error) = save() {
                openpilot_startup_ui::logging::emit(
                    openpilot_logging::record::Level::Error,
                    format!("Could not save the vehicle choice: {error}"),
                );
                self.context.actions.push(Action::Alert(
                    self.context.tr("Could not save the vehicle choice."),
                ));
            }
        }
        self.refresh_vehicle()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use capnp::message::Builder;

    #[test]
    fn manual_vehicle_selection_requires_fresh_stopped_park() {
        let mut message = Builder::new_default();
        let mut car = message.init_root::<car_state::Builder<'_>>();
        car.set_gear_shifter(car_state::GearShifter::Park);
        car.set_can_valid(true);
        car.set_standstill(true);
        assert!(parked(car.reborrow_as_reader(), 0.05));
        assert!(!parked(car.reborrow_as_reader(), 0.26));
        assert!(!parked(car.reborrow_as_reader(), -0.01));
        car.reborrow().init_wheel_speeds().set_fl(0.2);
        assert!(!parked(car.reborrow_as_reader(), 0.01));
        car.reborrow().get_wheel_speeds().unwrap().set_fl(0.0);
        car.set_can_timeout(true);
        assert!(!parked(car.reborrow_as_reader(), 0.01));
        car.set_can_timeout(false);
        car.set_gear_shifter(car_state::GearShifter::Drive);
        assert!(!parked(car.reborrow_as_reader(), 0.01));
    }
}
