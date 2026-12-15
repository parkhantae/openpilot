# 포터 저속 크루즈 확인용 시험 브랜치

`c3-pht-porter-low-speed-test`는 `c3-pht-porter`의 `8a107b628`을 기준으로
원본 로그 분석기와 저속 목표 판단의 속도 단위 수정을 추가한 브랜치입니다.
**30km/h 미만 크루즈를 활성화하는 수정은 없습니다.** 호스트·Panda의
시작 속도 하한, 버튼 누름·해제 한도와 안전 검사는 유지합니다.

근접 앞차에 따른 저속 취소와 자동 SET 목표는 앞차의 물리 속도를 계기판
속도로 환산한 뒤 비교합니다. 예를 들어 바퀴 기준 28km/h가 계기판 기준
약 31km/h인 경우 이를 30 미만으로 잘못 판단하지 않도록 수정했습니다.
취소 기능은 기존 토글을 켰을 때 적용하며, 자동 SET은 기존 MAIN·새 페달·
속도·유효 신호 조건을 모두 요구합니다. 실제 저속 속도 유지나 제동 지원을
검증한 결과는 아닙니다.

## 확인할 수 있는 것

현재 `update_porter_state()`는 CAN에서 받은 설정속도가 30 미만이면
`accFaulted=True`, `cruiseState.speed=0`을 내보냅니다. 따라서 이 상태 필드만
보고 ECU에 낮은 설정값이 없었다고 결론 내릴 수 없습니다.
분석기는 전체 cereal 스키마로 원본 수신 CAN의 `E_EMS11`(0x371, bus 0)
`Cruise_Limit_Target`를 직접 확인합니다.

```sh
# PC의 저장소 루트에서, 이미 기록된 로컬 rlog 한 구간을 분석합니다.
python -m tools.porter_cruise_offline.analyze_low_speed /path/to/rlog.zst
```

- `raw_target_histogram_kph`: 원본 필드 값별 수신 프레임 수입니다.
- `raw_sub30_runs`: 1~29 값의 연속 구간입니다. 동일 값이 0.5초 이상,
  수신 간격 0.1초 이하로 이어질 때만 `persistent=true`입니다.
- `host_fault_zero_with_fresh_raw_sub30_frames`: 신선한 원본 1~29 값과 동시에
  호스트가 오류·0을 기록한 프레임 수입니다.
- `button_frame_counts`: 수신 버튼과 송신 요청의 프레임 수입니다. 수신에
  자동 입력이 섞일 수 있으므로 수동 버튼 누름 횟수로 해석하지 않습니다.
- `observation`: 포터·PCM 크루즈 프로필을 확인하지 못하면
  `unverified_vehicle`로 표시합니다. 구간에 CarParams가 없을 수도 있습니다.

콤마 목표속도나 실제 차량속도가 30 아래인 것, CAN 원본에 낮은 설정값이
찍힌 것, 실제 크루즈가 그 속도를 유지하는 것은 각각 다른 관측입니다.
이 도구는 마지막 두 가지를 동일하게 판정하지 않으며 항상
`low_speed_control_verified=false`를 출력합니다. 30 미만 값이 없더라도
ECU의 모든 기능을 검증한 것은 아닙니다. TX 반환도 차량 수락 증거가 아닙니다.

## 시험 범위

기존 로그를 먼저 분석할 수 있습니다. 추가 확인은 정비 전문가와 제조사에서
지원하는 순정 기능 범위 안에서 진행하고, ECU 코딩·펌웨어 변경이나
제동 액추에이터 시험을 주행 중 실행하지 마세요. 이 브랜치로 저속 추종·정지
제어를 시험할 수는 없습니다. 원본 로그·VIN·인증키는 저장소에 올리지 않습니다.

사용자가 제공한 진단 식별정보는 VCULDC H/W `36601-0EBA1`,
SubSystem S/W `EHRE2DM-NS1-D000`, Calibration `HRD11125`입니다.
ESC S/W는 사진상 `BN2GAE1F14-3` / `B321`이며, 이 식별정보만으로
30 미만 크루즈 지원이나 외부 제동 인터페이스를 확인한 것은 아닙니다.

```sh
python -m pytest --noconftest -o addopts='' -q tools/porter_cruise_offline/test_analyze_low_speed.py
```
