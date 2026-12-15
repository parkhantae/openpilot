from pathlib import Path

import pytest
import zstandard

from openpilot.cereal import log
from analyze_low_speed import analyze_events, analyze_log


def event(kind, time=0, valid=True):
  e = log.Event.new_message(logMonoTime=10_000_000_000 + round(time * 1e9), valid=valid)
  e.init(kind)
  return e


def profile(fingerprint='HYUNDAI_PORTER_II_EV', pcm=True, longitudinal=False):
  e = event('carParams')
  e.carParams.carFingerprint = fingerprint
  e.carParams.pcmCruise = pcm
  e.carParams.openpilotLongitudinalControl = longitudinal
  return e


def can(time, target=25, bus=0, kind='can', valid=True, payload=None, address=0x371):
  e = log.Event.new_message(logMonoTime=10_000_000_000 + round(time * 1e9), valid=valid)
  message = e.init(kind, 1)[0]
  message.address = address
  message.src = bus
  message.dat = (target << 23).to_bytes(8, 'little') if payload is None else payload
  return e


def samples(target=25, start=0):
  return [can(start + i * .02, target=target) for i in range(31)]


def test_persistent_raw_target_is_reported_without_claiming_control():
  result = analyze_events([profile(), *samples()])
  assert result['observation'] == 'persistent_raw_sub30_target'
  assert result['raw_sub30_runs'] == [{'start_seconds': 0, 'span_seconds': .6,
                                      'target_kph': 25, 'frames': 31, 'persistent': True}]
  assert result['low_speed_control_verified'] is False


@pytest.mark.parametrize('target', [0, 30, 35, 160, 255])
def test_zero_normal_and_out_of_range_values_are_not_sub30(target):
  result = analyze_events([profile(), *samples(target)])
  assert result['observation'] == 'no_raw_sub30_target_observed'
  assert not result['raw_sub30_runs']


@pytest.mark.parametrize('bus,kind', [(128, 'can'), (2, 'can'), (0, 'sendcan')])
def test_tx_echo_other_bus_or_request_is_not_oem_target(bus, kind):
  result = analyze_events([profile(), can(0, bus=bus, kind=kind), can(.6, bus=bus, kind=kind)])
  assert result['observation'] == 'missing_raw_target'


@pytest.mark.parametrize('breaker', [can(.3, target=0), can(.3, valid=False), can(.3, payload=b'bad')])
def test_invalid_or_off_frame_breaks_continuity(breaker):
  frames = [can(i * .02) for i in range(15)] + [breaker] + [can(.32 + i * .02) for i in range(15)]
  result = analyze_events([profile(), *frames])
  assert result['observation'] == 'transient_raw_sub30_target'
  assert not any(run['persistent'] for run in result['raw_sub30_runs'])


def test_gaps_cannot_be_filled_by_interpolation():
  result = analyze_events([profile(), can(0), can(.6)])
  assert result['observation'] == 'transient_raw_sub30_target'
  assert len(result['raw_sub30_runs']) == 2


@pytest.mark.parametrize('cp', [None, profile('OTHER_CAR'), profile(pcm=False), profile(longitudinal=True)])
def test_missing_wrong_or_incompatible_profile_stays_unverified(cp):
  result = analyze_events(([cp] if cp else []) + samples())
  assert result['observation'] == 'unverified_vehicle'
  assert result['raw_sub30_runs'][0]['persistent']


def test_mixed_vehicle_profiles_are_not_attributed_to_porter():
  assert analyze_events([profile(), *samples(), profile('OTHER_CAR')])['observation'] == 'unverified_vehicle'


def test_ui_and_vehicle_speed_are_not_an_oem_setpoint():
  cs = event('carState', .01)
  cs.carState.canValid = True
  cs.carState.vEgo = 25 / 3.6
  cs.carState.vCruise = 25
  cs.carState.cruiseState.enabled = True
  cs.carState.cruiseState.speed = 30 / 3.6
  result = analyze_events([profile(), can(0, 30), cs, *samples(30, .02)])
  assert result['observation'] == 'no_raw_sub30_target_observed'


def test_host_filter_is_visible_but_only_with_fresh_raw_and_valid_state():
  states = []
  for t, valid in [(.01, True), (.02, False), (.2, True)]:
    cs = event('carState', t, valid=valid)
    cs.carState.canValid = True
    cs.carState.accFaulted = True
    cs.carState.cruiseState.speed = 0
    states.append(cs)
  result = analyze_events([profile(), can(0), *states])
  assert result['host_fault_zero_with_fresh_raw_sub30_frames'] == 1


def test_buttons_are_reported_as_frames_without_claiming_driver_origin():
  frames = [can(0, payload=b'\x02\x00\x00\x10', address=0x4f1),
            can(.01, kind='sendcan', payload=b'\x02\x00\x00\x20', address=0x4f1),
            can(.02, bus=128, payload=b'\x02\x00\x00\x20', address=0x4f1)]
  result = analyze_events([profile(), *frames])
  assert result['button_frame_counts'] == {'rx': {'2': 1}, 'requested': {'2': 1}}


def test_full_schema_zstd_file_and_can_time_origin(tmp_path):
  boot = event('initData', -9)
  entries = [boot, profile(), *samples(start=50)]
  path = tmp_path / 'rlog.zst'
  path.write_bytes(zstandard.compress(b''.join(e.to_bytes() for e in entries)))
  result = analyze_log(path)
  assert result['services']['initData'] == 1
  assert result['observation'] == 'persistent_raw_sub30_target'
  assert result['raw_sub30_runs'][0]['start_seconds'] == 0
  assert result == analyze_events(entries)


def test_dbc_signal_contract_and_known_payload():
  root = Path(__file__).resolve().parents[2]
  dbc = (root / 'opendbc_repo/opendbc/dbc/hyundai_kia_generic.dbc').read_text()
  block = dbc.split('BO_ 881 E_EMS11: 8 XXX', 1)[1].split('\nBO_', 1)[0]
  assert 'SG_ Cruise_Limit_Target : 23|8@1+ (1,0)' in block
  result = analyze_events([profile(), can(0, payload=bytes.fromhex('0000800c00000000'))])
  assert result['raw_target_histogram_kph'] == {'25': 1}


def test_no_remote_download():
  with pytest.raises(ValueError, match='URLs'):
    analyze_log('https://example.com/rlog.zst')


def test_missing_log_is_an_error(tmp_path):
  with pytest.raises(FileNotFoundError):
    analyze_log(tmp_path / 'absent.zst')


def test_qlog_is_not_silently_substituted(tmp_path):
  path = tmp_path / 'qlog.zst'
  path.write_bytes(b'')
  with pytest.raises(ValueError, match='full rlog'):
    analyze_log(path)


def test_corrupt_log_is_not_a_negative_finding(tmp_path):
  path = tmp_path / 'rlog.zst'
  path.write_bytes(zstandard.compress(profile().to_bytes() + b'broken'))
  with pytest.raises(RuntimeWarning, match='Corrupted'):
    analyze_log(path)
