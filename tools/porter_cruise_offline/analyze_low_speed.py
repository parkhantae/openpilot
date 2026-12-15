"""Offline Porter low-speed observations; never sends CAN or changes settings.

Report raw E_EMS11 rather than treating the host's filtered cruiseState.speed
as an independent ECU measurement. A reported target is not proof of regulation.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import warnings


PORTER = 'HYUNDAI_PORTER_II_EV'
MAX_GAP_NS = 100_000_000
MIN_SPAN_NS = 500_000_000


def analyze_events(events):
  origin = None
  profiles = set()
  counts = Counter()
  targets = Counter()
  buttons = {'rx': Counter(), 'requested': Counter()}
  runs = []
  run = None
  latest_raw = None
  host_filtered = 0

  def finish_run():
    nonlocal run
    if run is not None:
      runs.append(run)
      run = None

  for event in events:
    kind, now = event.which(), int(event.logMonoTime)
    counts[kind] += 1
    if kind == 'carParams':
      if event.valid:
        cp = event.carParams
        profiles.add((cp.carFingerprint, bool(cp.pcmCruise), bool(cp.openpilotLongitudinalControl)))
      else:
        profiles.add(('invalid', False, False))
    elif kind == 'carState' and latest_raw is not None:
      timestamp, target = latest_raw
      cs = event.carState
      if (event.valid and cs.canValid and 0 <= now - timestamp <= MAX_GAP_NS and
          0 < target < 30 and cs.accFaulted and cs.cruiseState.speed == 0):
        host_filtered += 1
    elif kind in ('can', 'sendcan'):
      if kind == 'can' and origin is None:
        origin = now
      for message in getattr(event, kind):
        # Exclude TX echoes (128+), forwarded buses, and other vehicles' buses.
        if message.src != 0:
          continue
        payload = bytes(message.dat)
        if message.address == 0x4f1 and len(payload) == 4 and event.valid:
          button = payload[0] & 7
          buttons['rx' if kind == 'can' else 'requested'][button] += 1
        if kind != 'can' or message.address != 0x371:
          continue
        if not event.valid or len(payload) != 8:
          counts['invalid_target_frames'] += 1
          latest_raw = None
          finish_run()
          continue
        # hyundai_kia_generic.dbc: E_EMS11 / Cruise_Limit_Target, 23|8@1+.
        target = int.from_bytes(payload, 'little') >> 23 & 255
        targets[target] += 1
        latest_raw = now, target
        if run is not None and (target != run['target_kph'] or not 0 <= now - run['last_ns'] <= MAX_GAP_NS):
          finish_run()
        if run is None:
          run = {'start_ns': now, 'last_ns': now, 'target_kph': target, 'frames': 0}
        run['last_ns'] = now
        run['frames'] += 1
  finish_run()

  low_runs = []
  for item in runs:
    if 0 < item['target_kph'] < 30:
      low_runs.append({'start_seconds': round((item['start_ns'] - origin) / 1e9, 6),
                       'span_seconds': (item['last_ns'] - item['start_ns']) / 1e9,
                       'target_kph': item['target_kph'], 'frames': item['frames'],
                       'persistent': item['last_ns'] - item['start_ns'] >= MIN_SPAN_NS})
  verified_profile = profiles == {(PORTER, True, False)}
  persistent = any(item['persistent'] for item in low_runs)
  observation = ('unverified_vehicle' if not verified_profile else
                 'missing_raw_target' if not targets else
                 'persistent_raw_sub30_target' if persistent else
                 'transient_raw_sub30_target' if low_runs else 'no_raw_sub30_target_observed')
  return {'observation': observation,
          'profile': [{'fingerprint': fp, 'pcm_cruise': pcm, 'openpilot_long': longitudinal}
                      for fp, pcm, longitudinal in sorted(profiles)],
          'services': dict(sorted(counts.items())),
          'raw_target_histogram_kph': {str(k): v for k, v in sorted(targets.items())},
          'raw_sub30_runs': low_runs,
          'host_fault_zero_with_fresh_raw_sub30_frames': host_filtered,
          'button_frame_counts': {source: {str(k): v for k, v in sorted(values.items())}
                                  for source, values in buttons.items()},
          'low_speed_control_verified': False,
          'limitations': [
            'Raw target observations do not prove cruise engagement, ECU acceptance or physical speed regulation.',
            'Absence of a sub-30 target does not prove that the ECU cannot support it.',
            'RX buttons may include injected traffic; they are not identified as manual driver inputs.',
            'A sendcan request or TX echo does not prove delivery to the ECU.',
            'The host rejects targets below 30; cruiseState.speed alone cannot exclude a raw sub-30 target.',
            'A segment may omit vehicle identification, button presses or feedback.',
          ]}


def analyze_log(path):
  """Accept one local file only: no route downloads, IPC, Params or vehicle IO."""
  if '://' in str(path):
    raise ValueError('A local rlog file is required; URLs are not supported')
  path = Path(path).expanduser().resolve(strict=True)
  if not path.is_file():
    raise ValueError('A local rlog file is required')
  if 'qlog' in path.name.lower():
    raise ValueError('Use the full rlog, not qlog')
  from openpilot.tools.lib.logreader import LogReader

  # Do not silently turn a truncated/corrupt log into a negative finding.
  with warnings.catch_warnings():
    warnings.simplefilter('error', RuntimeWarning)
    return analyze_events(LogReader(str(path), sort_by_time=True))


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('rlog', help='One local full rlog file')
  args = parser.parse_args()
  try:
    result = analyze_log(args.rlog)
  except (OSError, ValueError, RuntimeWarning) as exc:
    parser.exit(2, f'Cannot analyze rlog: {exc}\n')
  print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
  main()
