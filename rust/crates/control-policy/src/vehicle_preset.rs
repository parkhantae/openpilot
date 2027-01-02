use serde::{Deserialize, Serialize};

pub const PENDING: &str = "ManualVehicleSelectionPending";

#[derive(Clone, Copy, Debug, Deserialize, PartialEq, Eq, Serialize)]
pub enum Vehicle {
    #[serde(rename = "HYUNDAI_PORTER_II_EV")]
    Porter,
    #[serde(rename = "HYUNDAI_IONIQ_5")]
    Ioniq5,
}

impl Vehicle {
    pub const CHOICES: [Self; 2] = [Self::Porter, Self::Ioniq5];

    pub const fn label(self) -> &'static str {
        match self {
            Self::Porter => "Hyundai Porter II EV 2024",
            Self::Ioniq5 => "Hyundai Ioniq 5 (with HDA II) 2022-24",
        }
    }

    pub fn settings(self) -> [(&'static str, &'static [u8]); 5] {
        let (camera, radar, hda2, ratio) = match self {
            Self::Porter => (b"0", b"0", b"0", b"202"),
            Self::Ioniq5 => (b"2", b"3", b"1", b"140"),
        };
        [
            ("HyundaiCameraSCC", camera),
            ("EnableRadarTracks", radar),
            ("CanfdHDA2", hda2),
            ("CustomSR", ratio),
            ("CarSelected3", self.label().as_bytes()),
        ]
    }
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Selection {
    version: u8,
    pub vehicle: Vehicle,
    pub boot: String,
}

impl Selection {
    pub fn new(vehicle: Vehicle, boot: String) -> Self {
        Self {
            version: 2,
            vehicle,
            boot,
        }
    }

    pub fn read(bytes: &[u8]) -> Result<Self, crate::Error> {
        let selection: Self = serde_json::from_slice(bytes)?;
        if selection.version != 2 || selection.boot.trim().is_empty() {
            return Err(crate::Error::Contract("invalid pending vehicle selection"));
        }
        Ok(selection)
    }
}

pub fn boot_id() -> std::io::Result<String> {
    let id = std::fs::read_to_string("/proc/sys/kernel/random/boot_id")?;
    let id = id.trim();
    if id.is_empty() {
        return Err(std::io::Error::other("cannot identify the current boot"));
    }
    Ok(id.to_owned())
}
