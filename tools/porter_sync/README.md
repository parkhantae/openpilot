# 포터 브랜치 동기화

개발용 PC에서 `parkhantae/openpilot`의 최신 `c3-pht-porter`를 체크아웃하고 작업 트리를 깨끗하게 유지한다. 저장소 최상위에서 Python 3.12와 Git으로 실행한다.

```sh
python3 tools/porter_sync/merge.py
```

도구는 `ajouatom/openpilot`의 `carrot-wip`을 가져와 별도 로컬 브랜치에 병합한다. 최신 상태이면 브랜치를 만들지 않는다. 커밋과 원격 반영은 검토 후 별도로 한다.

- 위키 테스트 두 파일에서 설정 개수 상수만 바뀌면 포터의 카탈로그 기반 검사를 유지한다. 개수 검사 바로 뒤에 새 검사가 추가되면 두 검사를 모두 유지한다. 같은 파일의 다른 수정은 Git의 3방향 병합을 거친다.
- 한·영 설정 안내서가 충돌하면 병합한 설정 목록에서 전체·메뉴별 개수를 계산해 정해진 문구의 숫자만 맞춘다. 설정 목록 자체가 충돌하거나 메뉴에 중복·누락이 있으면 자동으로 처리하지 않는다.
- 한국어 설정 설명에서 같은 문장의 끝만 양쪽이 각각 ‘사용함.’과 ‘사용’처럼 줄였으면 상위 문구를 따른다. 숫자, 조건, 포터 안내 등 내용이 다른 충돌은 자동 처리하지 않는다.
- 해결되지 않은 경로는 `git diff --name-only --diff-filter=U`로 확인한다. 제어 코드와 안전 설정의 충돌은 직접 검토한다.
- 취소하려면 병합 진행 중인 새 브랜치에서 `git merge --abort`를 실행한다. 기존 포터 브랜치와 원격은 그대로 남는다.

공백 검사는 상위 브랜치에서 가져온 Rust 의존성 폴더 `openpilot/selfdrive/ui/onroad_native/vendor/`를 제외한다. 병합 후 `git diff --cached`로 변경 사항을 확인하고 다음 검사를 실행한다. 차량 관련 변경은 저장소의 Signal integration checks 환경에서 CAN 및 안전 라이브러리를 빌드하고 포터 테스트도 실행한다.

```sh
python3 -m pytest -c /dev/null --noconftest -q tools/porter_sync tools/docs/wiki_settings/tests
python3 tools/signal_validation/run.py opendbc_repo/opendbc/car/hyundai/tests/test_porter*.py \
  opendbc_repo/opendbc/safety/tests/test_hyundai_porter*.py \
  openpilot/selfdrive/controls/tests/test_lateral_startup_control.py
```

검증이 끝나면 병합 커밋을 만들어 두 브랜치의 이력을 보존한다. 원격 포터 브랜치가 그사이 바뀌었으면 새 변경도 확인한다. 장치에서는 반영이 끝난 `c3-pht-porter`만 업데이트한다. GitHub의 Sync fork 버튼과 일반 Git 병합은 이 도구를 실행하지 않는다.
