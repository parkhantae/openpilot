# Settings Wiki patches

These patches preserve reviewed Wiki edits in the code branch when the author
cannot push to the separate Wiki repository. Committing a patch here does not
publish its content to the live Wiki.

## Porter dashboard speed units

`porter-speed-units.patch` supplies complete Korean, English and Chinese MANUAL
regions for `PorterGapUse` and `AutoGasSyncSpeed`, preserving the preceding GAP
and release-speed explanations. Generate fresh pages from the current fork
catalog and apply this patch with `git apply --unidiff-zero`, then regenerate
with that staging directory as `--wiki-dir` and validate. For these two settings,
it replaces the older dedicated-GAP/touch/adaptive/restart/speed-response and
gas-release patch chain; do not apply both sets to the same page. Other settings
may still use their existing patches. It documents physical-to-dashboard speed
conversion and invalid-ratio inhibition, without changing transmission limits.
This fork-specific patch is staged, not published to the upstream Wiki.

## Porter one-shot deceleration recovery trial

`porter-decel-retry.patch` supplies Korean, English and Chinese MANUAL regions
for `PorterDecelRetry` and `CruiseButtonTest3`. Generate initial pages from the
current fork catalog, apply with `git apply --check --unidiff-zero` and
`git apply --unidiff-zero`, then regenerate and validate. The trial defaults OFF
and adds at most one deceleration-only press per stock-ON session after three
unanswered deceleration requests and a three-second quiet period. The unavailable
banner also applies with the trial OFF. It now includes the display-bound double
beep once per second, immediate cancellation and preserved alert priority/volume.
This fork-specific patch is staged,
not published to the upstream live Wiki.

## Cruise speed at accelerator release

`gas-release-speed.patch` supplies Korean, English and Chinese manual regions
for `AutoGasSyncSpeed` on `c3-pht-porter`. Generate fresh pages from this branch's
catalog, apply with `git apply --unidiff-zero`, regenerate with that staging
directory as `--wiki-dir`, and validate. It describes release-speed selection
instead of pedal-peak capture, interruption priority and stock/PCM limitations.
For active Porter cruise it also describes a fresh >=0.1s release above the OEM
setting, one bounded SET press, planner/lead/navigation vetoes and stale GAP
memory rebasing. Standby auto SET remains separate. This patch does not publish
to the upstream Wiki.


## P/R-only cluster screens

`cluster-gear-screens.patch` contains only the KO/EN `ClusterHudScreenMode`
manual regions for `thftgr/carrot-wip-cluster`. It applies to empty manual
regions generated from this branch's catalog; reconcile existing manual text
when integrating elsewhere. The clean driving layout and device-screen sleep
changes are excluded. This patch is local and has not been published. It uses
zero context lines; check/apply it with `git apply --unidiff-zero`.

Follow the [authoring guide](../AUTHORING_GUIDE.md), regenerate with the staged
pages as `--wiki-dir`, and validate before any later publication.

## Bosch passive reception

`bosch-passive-reception.patch` changes only the Korean and English
`EnableRadarTracks` manual regions. It documents the Bosch startup exception,
the unchanged activation-result parameter, and the distinction between passive
radar reception and vehicle control. It also corrects the stale mode-0 manual
description to match the current SCC-only policy.

The patch is based on `ajouatom/openpilot.wiki.git` commit
`d7117c2db74a5e683f9e8d4d2338ac68bebabff0` and corresponds to Wiki commit
`6fba8803dec100aeaecd9d4751bc205402699f78`. The Bosch behavior was verified on
the Bosch code branch; the text explicitly applies to versions supporting this
receiver. The candidate-platform wording (Elantra AD plus unvalidated i30 PD, Kona,
Kona Electric and K3 BD/Forte) was added on 2026-10-12, after that Wiki commit.

From a Wiki checkout, use the absolute path to this patch:

```sh
git apply --check --unidiff-zero /absolute/path/to/bosch-passive-reception.patch
git apply --unidiff-zero /absolute/path/to/bosch-passive-reception.patch
```

The patch uses zero context lines, so `--unidiff-zero` is required. Follow the
[authoring guide](../AUTHORING_GUIDE.md), validate the edited pages and regenerate
the Wiki catalog before publishing. If the check fails after later Wiki edits,
reconcile only the matching manual regions instead of forcing the patch.
## Tesla automatic turn signals

`tesla-auto-turn-signals.patch` fills only the Korean, English and Chinese
`TeslaAutoTurnSignals` manual regions. Its base is the initial pages generated
from the working catalog that introduces this setting. Generate those pages,
then check and apply the patch from the staged Wiki directory:

```sh
git apply --check /absolute/path/to/tesla-auto-turn-signals.patch
git apply /absolute/path/to/tesla-auto-turn-signals.patch
```

Regenerate with that directory as `--wiki-dir` to preserve the manual text,
then validate following the authoring guide. The review marker deliberately
remains unset; this patch and local verification do not publish or certify
vehicle behavior.


## RAV4 PCM mode 0

`rav4-pcm-mode0.patch` updates only the Korean and English `SpeedFromPCM`
manual regions from public Wiki commit `fbe96d08c066844a60dc909500c1e2d9393bca5d`.
It describes observed SET/RES speed synchronization for the exact 2022 RAV4
platform with PCM and direct longitudinal control, local-input priority, and
the preserved lower deceleration targets. It does not enable corner hardware
or add button transmission. The reviewed text was published to the live Wiki on
October 14 in commit `e4f2435`; the patch remains as the original review artifact.

```sh
git apply --check --unidiff-zero /absolute/path/to/rav4-pcm-mode0.patch
git apply --unidiff-zero /absolute/path/to/rav4-pcm-mode0.patch
```

The patch uses zero context lines. Validate both edited pages and regenerate the catalog using the authoring guide
before publishing. Reconcile later manual edits if the check fails.

## RAV4 radar display

`rav4-radar-display.patch` updates the Korean and English `ShowRadarInfo` manual
regions from Wiki commit `fbe96d08c066844a60dc909500c1e2d9393bca5d`. It describes
the separate ARS display stream on the standard device screen in mode 3,
unchanged control targets, freshness checks, and the web/mici limitation.
The reviewed text was published to the live Wiki on October 14 in commit `e4f2435`.

```sh
git apply --check --unidiff-zero /absolute/path/to/rav4-radar-display.patch
git apply --unidiff-zero /absolute/path/to/rav4-radar-display.patch
```

Only the matching manual regions are edited. Validate both pages and regenerate
the catalog before publishing, following the authoring guide.

## Porter configurable low-target cancellation

`porter-auto-cancel-below30.patch` supplies Korean/English/Chinese manual regions for
`PorterAutoCancelBelow30` and `PorterAutoCancelSpeed` on c3-pht-porter. The legacy
toggle key is retained; the adjacent speed setting controls the threshold, with
pending confirmation restarted on changes and the original automatic-SET speed
floor retained. Generate initial pages from that branch's current catalog, then
use `git apply --check --unidiff-zero` and `git apply --unidiff-zero` in the staged
Wiki directory; regenerate to preserve the reviewed manual content. Validate
before publishing. This branch-specific patch is not a live Wiki publication
and must not be generated from a catalog that lacks this setting.

## Porter common and dedicated GAP times

`porter-gap-times.patch` supplies branch-specific Korean/English manual regions
for common `TFollowGap1`–`TFollowGap4`, used when `PorterGapUse` is OFF.
`porter-dedicated-gap.patch` supplies the six dedicated setting explanations:
`PorterGapUse`, `PorterGap1`–`PorterGap4`, and `PorterLeadReactionTime`.
Dedicated mode shares its base settings between the Porter conventional-cruise
planner and button decisions, preserving both sets of stored values. Generate
from c3-pht-porter, apply both patches in staging and validate.
This patch is not published to the upstream live Wiki.

## Porter MAIN standby SET

`porter-main-set.patch` supplies reviewed Korean/English/Chinese manual regions for
`PorterAutoSetMain` on c3-pht-porter, including the automatic-SET sample deadline
and the 15 ms minimum between positive requests at the actual host dispatch clock.
The current single-press version preserves a qualified release during MAIN settling
only through MAIN ON + 0.6s, capped at release + 0.5s, with immediate cancellation
on request/override loss and no waiting behind a retry quiet period. Host and Panda
must both be updated; normal releases retain their 0.1s request window.
Apply to staged pages generated from this branch with `git apply --check --unidiff-zero` and `git apply --unidiff-zero`, then
regenerate and validate.
The zero-context patch requires that flag. No live upstream Wiki publication.

`porter-press-spacing.patch` supplies Korean/English/Chinese manual regions for
`CruiseButtonTest1`. Generate fresh pages from this branch, apply with
`git apply --check --unidiff-zero` and `git apply --unidiff-zero`, regenerate and validate. It describes the
Porter-only pacing guard, skipped-sample consumption and unchanged driver/release
priority and pulse budgets. This is a staged patch, not a live Wiki publication.

## Porter comma 3 GAP touch selection

`porter-gap-touch.patch` updates the Korean/English `PorterGapUse` and
`CruiseGapLevels` manual regions for descending GAP selection from the comma 3
screen. Generate from the current c3-pht-porter catalog and apply this patch
with `git apply --unidiff-zero` **after** `porter-dedicated-gap.patch`; regenerate
and validate. The zero-context format requires the same flag for `--check`. This is a staged
branch-specific explanation, with no live upstream Wiki publication.

## Porter driver-torque release

`porter-steering-release.patch` documents the Porter-specific protective release
for `CustomSteerDeltaDown` and `CustomSteerDeltaDownLC` in Korean, English and
Chinese. Generate initial pages from the current c3-pht-porter catalog, apply
with `git apply --check` and `git apply`, then regenerate and validate. It changes
only those manual regions and is staged for this branch, not published upstream.

## Porter / Ioniq manual selection

The automatic-switch setting and its staged patch have been removed from both
fork catalogs. The comma Toggles action now writes the chosen vehicle and only
CAMERA SCC, radar tracks, HDA2 and steering-ratio values. This UI action has no
catalog parameter or generated setting page; its current behavior is documented in the Korean and
English user settings guides. Legacy automatic-switch Wiki pages must disappear
when regenerating from the matching branch catalog. No live upstream Wiki is changed.

## Porter and Ioniq 5 low-speed steering response

`low-speed-steering-response.patch` supplies reviewed Korean, English and Chinese
`LatSmoothSec` and `AutoTurnControl` explanations for the Porter II EV and Ioniq 5
HDA2 CAMERA SCC torque profiles. Generate fresh pages from this branch catalog,
apply with `git apply --check --unidiff-zero` / `git apply --unidiff-zero`,
regenerate and validate. It documents the low-speed duplicate-filter removal,
measured wheel-return completion and the bounded ten-second navigation request.
Torque, rate and driver-override limits remain. This branch-specific patch does
not publish to the live upstream Wiki.

The ATC manual regions also describe a measured manual-countersteer abort
after the wheel has exceeded 80 degrees in the executing turn direction.
Passed-cue rearm is blocked until fresh same-direction preparation and a
positive-distance current turn; opposite turns and explicit driver signals
remain available. This ends an abandoned request without raising steering
authority or proving that a sharp turn is physically trackable.

## Porter adaptive following and confirmed SET speed

`porter-main-set.patch` includes one-shot comma-speed initialization from the
first confirmed OEM setting within 0.5 seconds of a qualified pedal-release cue.
It does not continuously mirror stock speed or grant engagement permission.

`porter-adaptive-gap.patch` updates Korean, English and Chinese MANUAL regions
for `PorterGapUse` and `PorterLeadReactionTime`. Generate from the branch catalog,
apply `porter-dedicated-gap.patch`, then `porter-gap-touch.patch`, then this patch
with `git apply --unidiff-zero`, and regenerate/validate. Dedicated GAP ON uses
own-speed distance plus lead speed/distance error and bounded target recovery;
OFF retains legacy following. This is staged branch documentation, not a live
publication to the upstream Wiki.

## Porter GAP state on stock-cruise restart

`porter-gap-restart.patch` adds Korean, English and Chinese `PorterGapUse`
MANUAL explanations for clearing the preceding session's GAP state after valid
stock OFF followed by ON. Current lead/navigation limits still apply; continuous
ON CAN gaps and invalid OFF samples retain protection. Generate fresh pages,
apply `porter-dedicated-gap.patch`, `porter-gap-touch.patch`,
`porter-adaptive-gap.patch`, then this patch with `git apply --unidiff-zero`.
Regenerate and validate. This staged fork-specific patch is not published to the
upstream live Wiki.

## Manual vehicle steering-ratio presets

`manual-vehicle-steering-ratio.patch` documents the comma Toggles action's
`CustomSR` presets for Porter II EV and Ioniq 5 HDA2, preserving the Porter
feature toggles and other manual tuning. Ignition-on Park choices are queued
for manager startup after an OS reboot; same-boot manager/card restarts keep
the active profile. Generate fresh pages from the matching
fork catalog, apply with `git apply --check --unidiff-zero` and
`git apply --unidiff-zero`, regenerate with staging as `--wiki-dir` and validate.
Only Korean, English and Chinese MANUAL regions change. This fork-specific
patch is staged; no live upstream Wiki publication.

## Porter release-speed priority and GAP response

`porter-speed-response.patch` updates only Korean, English and Chinese MANUAL
regions for `AutoGasSyncSpeed`, `PorterGapUse`, `PorterLeadReactionTime` and
`CruiseButtonTest2`. Generate fresh pages from this branch's catalog; apply
`gas-release-speed.patch`, `porter-dedicated-gap.patch`, `porter-gap-touch.patch`,
`porter-adaptive-gap.patch`, `porter-gap-restart.patch`, then this patch using
`git apply --check --unidiff-zero` / `git apply --unidiff-zero`. Regenerate with
the staged directory as `--wiki-dir` and validate. This final delta replaces
the earlier absolute 1.8km/h/s recovery description and reviews the current
catalog hashes; keep it last in that chain.

It covers pedal deceleration without braking, the completed driver-speed
ceiling, OEM setpoint reduction time and confirmed clear-road target recovery.
Range reserve alone cannot permit closing-lead recovery/RES+. A fresh positive
acceleration plan without any forecast speed reduction or stop state can now
release an old cap after projected-gap confirmation, within existing rise
bounds. Dropouts, invalid input, close leads and lower navigation targets
retain their existing protection.
Lead/navigation constraints, actual brake/CANCEL interruptions and existing
button/Panda limits remain. This fork-specific documentation is staged and
does not publish to the upstream live Wiki.

## Native software update requests

`native-software-update.patch` documents the fork-only `SoftwareMenu` manual
check/download behavior in Korean, English and Chinese. Apply to pages freshly
generated from this branch with `git apply --check --unidiff-zero` and
`git apply --unidiff-zero`, regenerate and validate. The background preference
is preserved; installation and reboot require the explicit Install action.
This patch is staged only; it is not published to the upstream Wiki.

## Porter distant camera-lead confirmation

`porter-vision-cap.patch` updates only the Korean, English and Chinese
`PorterGapUse` MANUAL regions and review hashes. Generate from this branch's
catalog, apply the existing dedicated-GAP/touch/adaptive/restart/speed-response
chain above, then this patch with `git apply --check --unidiff-zero` and
`git apply --unidiff-zero`. Regenerate and validate before publication.
It documents the narrow 0.15s / three-new-observation confirmation for a distant
camera lead with a fresh rising plan and projected clearance including button
delivery. Pending confirmation cannot authorize RES+; close/rapid approaches,
lower planner/navigation limits and low-target cancellation remain immediate.
This is a staged fork-specific patch, not a live upstream Wiki update.

## Porter long-pedal SET intent

`porter-long-pedal.patch` supplies complete KO/EN/ZH MANUAL regions for
`AutoGasTokSpeed`, `PorterAutoSetMain` and `AutoGasSyncSpeed`. Apply it directly
to fresh pages generated from this branch with `git apply --check --unidiff-zero`
and `git apply --unidiff-zero`, then regenerate and validate. For these three
pages it replaces older staged pedal explanations; do not stack those older
patches on top. Other settings' staged patches are independent.

The host requires one second of fresh pedal input for standby SET, active-cruise
current-speed SET and confirmed-speed synchronization. The existing sub-0.4s
tap recognition, other vehicles' timing, release deadlines, SET pulse budgets
and Panda rules remain. Production constructors explicitly choose this duration;
legacy standalone protocol fixtures retain their old default minimum.
This fork-specific patch is staged, not published to the upstream live Wiki.
