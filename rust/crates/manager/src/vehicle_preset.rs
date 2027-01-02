use crate::{parameters::Parameters, Error};
use openpilot_control_policy::vehicle_preset::{boot_id, Selection, PENDING};

pub fn apply(params: &impl Parameters) -> Result<(), Error> {
    let Some(pending) = params.get(PENDING)? else {
        return Ok(());
    };
    let selection = Selection::read(&pending).map_err(std::io::Error::other)?;
    apply_after_reboot(params, &selection, &boot_id()?)
}

fn apply_after_reboot(
    params: &impl Parameters,
    selection: &Selection,
    boot: &str,
) -> Result<(), Error> {
    if selection.boot == boot {
        return Ok(());
    }
    // Keep the request until every write succeeds. Startup will stop before
    // launching card if storage returns a partially applied preset.
    for (key, value) in selection.vehicle.settings() {
        params.put(key, value)?;
        if params.get(key)?.as_deref() != Some(value) {
            return Err(std::io::Error::other(format!("vehicle preset did not save {key}")).into());
        }
    }
    params.remove(PENDING)?;
    if params.get(PENDING)?.is_some() {
        return Err(Error::Contract(
            "vehicle preset request could not be cleared",
        ));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use openpilot_control_policy::vehicle_preset::Vehicle;
    use openpilot_params::Params;

    #[test]
    fn manual_vehicle_selection_applies_both_presets_only_after_reboot() {
        let folder = tempfile::tempdir().unwrap();
        let params = Params::open(folder.path(), "d").unwrap();
        params.put("PorterGapUse", b"1").unwrap();
        params.put("CustomSR", b"190").unwrap();
        for (vehicle, expected) in [
            (
                Vehicle::Ioniq5,
                [
                    "2",
                    "3",
                    "1",
                    "140",
                    "Hyundai Ioniq 5 (with HDA II) 2022-24",
                ],
            ),
            (
                Vehicle::Porter,
                ["0", "0", "0", "202", "Hyundai Porter II EV 2024"],
            ),
        ] {
            let selection = Selection::new(vehicle, "old-boot".into());
            let request = serde_json::to_vec(&selection).unwrap();
            params.put(PENDING, &request).unwrap();
            let before = params.get("CustomSR").unwrap();
            apply_after_reboot(&params, &selection, "old-boot").unwrap();
            assert_eq!(params.get("CustomSR").unwrap(), before);
            assert_eq!(params.get(PENDING).unwrap(), Some(request));

            apply_after_reboot(&params, &selection, "new-boot").unwrap();
            for ((key, _), expected) in vehicle.settings().into_iter().zip(expected) {
                assert_eq!(
                    params.get(key).unwrap().as_deref(),
                    Some(expected.as_bytes())
                );
            }
            assert_eq!(params.get(PENDING).unwrap(), None);
            assert_eq!(
                params.get("PorterGapUse").unwrap().as_deref(),
                Some(&b"1"[..])
            );
        }
    }

    #[test]
    fn manual_vehicle_selection_retries_a_partial_write_before_changing_the_model() {
        let folder = tempfile::tempdir().unwrap();
        let params = Params::open(folder.path(), "d").unwrap();
        let selection = Selection::new(Vehicle::Ioniq5, "old-boot".into());
        let request = serde_json::to_vec(&selection).unwrap();
        params.put(PENDING, &request).unwrap();
        params
            .put("CarSelected3", Vehicle::Porter.label().as_bytes())
            .unwrap();
        let blocked = params.directory().join("CustomSR");
        std::fs::create_dir(&blocked).unwrap();

        let error = apply_after_reboot(&params, &selection, "new-boot").unwrap_err();
        assert!(error.to_string().contains("CustomSR"));
        assert_eq!(params.get(PENDING).unwrap(), Some(request));
        assert_eq!(
            params.get("CarSelected3").unwrap().as_deref(),
            Some(Vehicle::Porter.label().as_bytes())
        );

        std::fs::remove_dir(blocked).unwrap();
        apply_after_reboot(&params, &selection, "new-boot").unwrap();
        assert_eq!(params.get(PENDING).unwrap(), None);
        assert_eq!(
            params.get("CustomSR").unwrap().as_deref(),
            Some(&b"140"[..])
        );
    }
}
