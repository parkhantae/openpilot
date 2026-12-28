# Ioniq branch guide

[한국어](../ko/ioniq.md) · [Shared settings](settings.md) · [Following gap](cruise-gap.md#following-gap)

## Phone map and GAP touch controls

The Display menu on `c3-pht-ioniq` adds `CarrotNaviOnroad` to the shared settings. Choose the **Legacy driving view** to use the right-hand map panel and GAP touch controls.

1. While parked, open **Settings → Display → Brightness/on-road view → Onroad Graphics** (`CarrotUiRenderer`). Select **0 Legacy** and reboot the comma device. The default is **1 Modern**.
2. For the phone map, enable **Settings → Toggles → CarrotNavi / CarrotNM Map** on the device and start sending maps from the phone. You can leave `CarrotWebMode` unchanged.

### Map display and connection loss

`CarrotNaviOnroad` appears in comma Toggles as **CarrotNavi / CarrotNM Map**. It shows either phone map in the same right-side panel as the Porter branch, above turn guidance, while preserving the left camera/driving path, speed, driver monitoring and safety alerts. The phone map fills the panel without changing its aspect ratio. Native map demand is also reported to CarrotNM so transmission can start without opening the web map.

The last phone map remains visible during a connected session if frames stall. After disconnect, it is held for up to about 10 seconds. With no phone map and valid route data, a roughly 800m local map/route is shown. If the road image is unavailable, the panel draws the route on a grid. Without route data the road camera remains. Disabling the setting releases the phone receiver/decoder. Leaving onroad also releases local map resources. The phone app must support map transmission.

<a id="gap-touch"></a>

### Changing the following gap

Tap the broad area around the GAP number and bars at the lower left of the comma driving screen to change one level on release. Holding does not repeat the change. This works only with openpilot longitudinal control and follows the vehicle maximum and `CruiseGapLevels` cycle. Pressing the GAP area does not toggle the sidebar.

## Porter–Ioniq 5 manual vehicle selection

This manual selector is available on both `c3-pht-porter` and `c3-pht-ioniq`.

On the comma, open **Settings → Toggles → Vehicle (restart)** and select **Porter II EV** or **Ioniq 5 HDA2**. Selection is available with ignition off or with valid vehicle feedback confirming stopped in Park, and changes the vehicle and these four settings.

| Setting | Porter II EV | Ioniq 5 HDA2 |
|---|---|---|
| `HyundaiCameraSCC` | `0` | `2` |
| `EnableRadarTracks` | `0` | `3` |
| `CanfdHDA2` | `0` | `1` |
| `CustomSR` (steering ratio ×10) | `202` (20.2) | `140` (14.0) |

Manually choose `c3-pht-porter` for the Porter or `c3-pht-ioniq` for the Ioniq 5, then restart before driving. Automatic identification, preset restoration and Git branch switching have been removed. Manual selection skips active VIN/firmware queries. Passive CAN bus detection and camera/model startup are still required.

With the ignition on and the car in Park, choosing a vehicle queues the change. The current vehicle and settings stay active. Reboot the comma to apply the queued vehicle and four settings. Process restarts or cycling ignition within the same OS boot do not apply it.

If the previously selected vehicle cannot decode the current car, this Ioniq branch independently receives the Ioniq EV Park and four-wheel-speed messages while Toggles is open. Both signals must have valid CRCs and consecutive counters and confirm Park and standstill continuously for 0.5 seconds before a choice can be queued. Drive, Reverse, Neutral, motion, missing, corrupt or stale inputs block this fallback. Closing the panel releases the receiver. It never transmits vehicle messages.

Ignition-off choices retain immediate storage and still require a restart before driving.

A pending choice changes the title to **Vehicle (reboot pending)** and opens a description showing the applied vehicle, queued vehicle and four post-reboot preset values. The current settings remain in use until reboot.

The ratio preset changes when a vehicle selection is applied. Later manual adjustments remain until the next selection is applied. Other manual settings, including steering strength, GAP and Porter automatic SET, low-speed cancellation and dedicated GAP toggles, are preserved. Porter-specific features run only on the Porter and remain inactive on the Ioniq 5. Shared steering settings can affect both cars. Check them for the selected vehicle. Calibration is no longer reset automatically. Reset calibration in the Device menu after moving to the other vehicle's mounting position.

## Changing branches on the comma device

With ignition OFF, open **Settings > Software** to check for updates. Select a **Target Branch**, then press **Download** after the check and **Install** after download completes. Selection and download do not request a reboot. Install reboots to apply the update. Native updates use branches from the `origin` repository.

With `SoftwareMenu` off, an explicit device check or download still runs and the updater exits afterward. The background preference stays unchanged. Disabled-update policy and onroad download/install blocking remain in force. Startup and check failures are displayed. An old last-check date does not establish a successful check.
