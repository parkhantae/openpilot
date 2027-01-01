# porter2 fork-only Wiki manual fragments

Apply inside the matching generated CARROT:MANUAL block after generating this fork catalog.
These settings are absent from the upstream carrot-wip catalog; do not publish them to its Wiki.

## ko: 포터: 저속 목표 시 크루즈 취소

<!-- CARROT:MANUAL:BEGIN PorterAutoCancelBelow30 -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
기본 OFF. 포터2 EV의 SpeedFromPCM=0 전용. 취소 기준속도는 아래 설정에서 변경함. 미래 계획만 기준 미만이면 버튼 감속을 유지하고 현재 계획도 기준 미만일 때 0.3초 확인 후 순정 OFF까지 취소함. 계획 0·선택·내비·근접 앞차 목표도 판단함. 실제 차량속도 기준이나 자동 제동 기능은 아님. ON일 때 자동 SET은 목표가 취소 기준과 30km/h 중 높은 값 이상이어야 허용함. 변경 즉시 반영함.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterAutoCancelBelow30 -->

## ko: 포터: 크루즈 취소 기준속도

<!-- CARROT:MANUAL:BEGIN PorterAutoCancelSpeed -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
기본 30km/h, 범위 10~60km/h, 1km/h 단위. 저속 목표 크루즈 취소가 ON일 때 목표가 이 값 미만으로 0.3초 유지되면 취소함. 예: 25는 목표 25km/h 미만, 40은 목표 40km/h 미만임. 높이면 더 높은 목표에서, 낮추면 더 낮은 목표에서 취소함. 변경은 즉시 적용되며 확인 중이면 0.3초를 다시 확인함. 이미 시작한 취소는 순정 OFF까지 유지함. 순정 최저 설정속도·버튼/Panda 한도와 실제 제동 기능은 바꾸지 않음.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterAutoCancelSpeed -->

## ko: 포터: 무응답 후 감속 1회 재시도 (시험)

<!-- CARROT:MANUAL:BEGIN PorterDecelRetry -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
기본 OFF. SpeedFromPCM=0의 포터2 EV 일반 크루즈 전용. 무응답 재시도(Test3)=2에서 감속 요청 3회가 연속 실패하면 3초 이상 대기한 뒤 SET− 한 번만 추가 요청함. 현재 차량·계획·레이더 신호와 1km/h 이상 낮은 목표가 유효해야 하며 조건 이탈·시간 공백·설정 OFF이면 대기 요청을 버림. 추가 요청도 실패하면 계속 중단함. 성공해도 감속만 허용하고 RES+는 수동 버튼 또는 순정 OFF 전까지 차단함. 추가 요청은 순정 ON 한 구간에 최대 한 번이며 수동 버튼으로 횟수가 보충되지 않음. 중단 중에는 직접 조작 안내가 표시됨. 이 경고가 표시되는 동안 시험 ON/OFF와 무관하게 1초마다 뚜뚜 경고음을 반복하고 표시가 사라지면 중단함. 더 높은 우선순위 경고음과 기존 음량 설정을 따름. 버튼·Panda 한도 유지. 자동 제동·차량 수락 보장은 아님.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterDecelRetry -->

## ko: 포터: MAIN 대기 중 자동 SET

<!-- CARROT:MANUAL:BEGIN PorterAutoSetMain -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
확인된 CRUISE 대기에서 엑셀을 1초 이상 밟았다 놓으면 SET− 한 번을 요청합니다. MAIN은 부팅 후 실제 버튼으로 켭니다. 30~160km/h·D단·정상 신호·브레이크 해제가 필요합니다. 변경 후 호스트와 Panda를 함께 재시작합니다. 각 누름 최대 6프레임/120ms, 새 페달 입력과 마지막 송신 후 3초가 필요합니다. 차량 수락을 보장하지 않습니다.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterAutoSetMain -->

## ko: 포터: 전용 GAP 사용

<!-- CARROT:MANUAL:BEGIN PorterGapUse -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
켜면 포터 GAP 1~4와 반응시간을 사용해 앞차 접근과 설정속도 복구를 판단합니다. 끄면 공통 롱컨 GAP을 사용합니다. 속도·주행 모드 보정은 유지합니다.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterGapUse -->

## ko: 포터 GAP 1: 추종시간 ×0.01초

<!-- CARROT:MANUAL:BEGIN PorterGap1 -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
포터 전용 GAP 사용이 ON일 때 1단계 기본 추종시간임. 50=0.50초, 100=1.00초. 높이면 간격 판단을 넓히고 낮추면 좁힘. 기존 저장값을 유지하며 플래너의 속도·모드·감속 보정 후 버튼 판단에도 같은 시간을 적용함. 감속 예측 시간은 별도 설정이며 실제 차간거리·자동 제동을 보장하지 않음.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterGap1 -->

## ko: 포터 GAP 2: 추종시간 ×0.01초

<!-- CARROT:MANUAL:BEGIN PorterGap2 -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
포터 전용 GAP 사용이 ON일 때 2단계 기본 추종시간임. 50=0.50초, 100=1.00초. 높이면 간격 판단을 넓히고 낮추면 좁힘. 기존 저장값을 유지하며 플래너의 속도·모드·감속 보정 후 버튼 판단에도 같은 시간을 적용함. 감속 예측 시간은 별도 설정이며 실제 차간거리·자동 제동을 보장하지 않음.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterGap2 -->

## ko: 포터 GAP 3: 추종시간 ×0.01초

<!-- CARROT:MANUAL:BEGIN PorterGap3 -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
포터 전용 GAP 사용이 ON일 때 3단계 기본 추종시간임. 50=0.50초, 100=1.00초. 높이면 간격 판단을 넓히고 낮추면 좁힘. 기존 저장값을 유지하며 플래너의 속도·모드·감속 보정 후 버튼 판단에도 같은 시간을 적용함. 감속 예측 시간은 별도 설정이며 실제 차간거리·자동 제동을 보장하지 않음.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterGap3 -->

## ko: 포터 GAP 4: 추종시간 ×0.01초

<!-- CARROT:MANUAL:BEGIN PorterGap4 -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
포터 전용 GAP 사용이 ON일 때 4단계 기본 추종시간임. 50=0.50초, 100=1.00초. 높이면 간격 판단을 넓히고 낮추면 좁힘. 기존 저장값을 유지하며 플래너의 속도·모드·감속 보정 후 버튼 판단에도 같은 시간을 적용함. 감속 예측 시간은 별도 설정이며 실제 차간거리·자동 제동을 보장하지 않음.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterGap4 -->

## ko: 포터: 감속 예측 시간 ×0.1초

<!-- CARROT:MANUAL:BEGIN PorterLeadReactionTime -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
포터 전용 GAP 사용이 ON일 때 앞차 접근을 몇 초 앞서 계산할지 정함. 80=8초, 60=6초, 범위 4~8초. 높이면 더 멀리서, 낮추면 더 가까워진 뒤 앞차 속도에 맞추는 버튼 감속을 요청할 수 있음. 버튼 감속과 앞차에 따른 저속 취소 판단에 함께 적용함. OFF는 기존 8초를 사용함. 모델 정지·내비 목표 및 실제 제동은 별개임. 전용 GAP의 연속 버튼 목표는 거리 오차를 이 시간으로 나눠 앞차 속도에 더하므로, 간격 밖에서는 값을 높일수록 접근 속도 여유가 작아짐. 버튼 감속의 간격 밖 접근 계산에는 순정 설정속도를 앞차 속도까지 낮추는 데 필요한 1km/h 단위 요청 시간도 추가함. 요청 간격은 CruiseButtonTest2를 따르며 저속 취소 판단의 기존 시간 기준은 바꾸지 않음.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterLeadReactionTime -->

## en: Porter: cancel cruise at low target

<!-- CARROT:MANUAL:BEGIN PorterAutoCancelBelow30 -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
Default OFF. Porter II EV, SpeedFromPCM=0 only. Set the cancellation threshold below. A low future plan retains button deceleration; cancellation also requires a low current plan for 0.3s, then stays requested until stock OFF. Zero-plan, selected, navigation and close-lead targets also apply. This uses target speed, not measured speed, and does not brake. While ON, automatic SET requires a target at least the higher of this threshold and 30km/h. Applies immediately.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterAutoCancelBelow30 -->

## en: Porter: cruise cancel threshold

<!-- CARROT:MANUAL:BEGIN PorterAutoCancelSpeed -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
Default 30km/h; range 10–60km/h in 1km/h steps. With low-target cancellation ON, a target strictly below this value for 0.3s requests CANCEL. Higher values cancel at higher targets; lower values wait for lower targets. Changes apply immediately and restart pending confirmation; an active cancellation continues until stock OFF. OEM minimum set speed, button/Panda limits and physical braking capability are unchanged.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterAutoCancelSpeed -->

## en: Porter: one deceleration retry after no response (trial)

<!-- CARROT:MANUAL:BEGIN PorterDecelRetry -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
Default OFF. Porter II EV conventional cruise, SpeedFromPCM=0 only. With Test3=2, three unanswered deceleration requests allow one extra SET− after at least 3s. Fresh vehicle/planner/radar inputs and a target at least 1km/h below stock are required. Lost conditions, clock gaps or switching OFF discard pending authority. Another failure stays blocked. Success permits deceleration only; RES+ stays blocked until a manual button or stock OFF. One extra attempt per stock-ON session; manual input does not replenish it. An unavailable banner requests direct driver control. With the trial ON or OFF, this displayed warning repeats a double beep once per second and stops when it clears. Higher-priority warning sounds and normal volume settings apply. Button/Panda limits remain. No braking or ECU acceptance guarantee.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterDecelRetry -->

## en: Porter: automatic SET from MAIN standby

<!-- CARROT:MANUAL:BEGIN PorterAutoSetMain -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
After a fresh accelerator hold of at least one second and release in confirmed MAIN standby, request one SET− press. Switch physical MAIN on after boot. Requires 30–160 km/h, Drive, valid signals and no brake. Restart host and Panda together after changing. Each press is bounded to six frames/120 ms; a new pedal action and three seconds after the last transmission are required. ECU acceptance is not guaranteed.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterAutoSetMain -->

## en: Porter: dedicated GAP

<!-- CARROT:MANUAL:BEGIN PorterGapUse -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
ON uses Porter GAP 1–4 and reaction time for lead approach and set-speed recovery. OFF uses common longitudinal GAP. Speed and driving-mode adjustments remain.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterGapUse -->

## en: Porter GAP 1: follow time ×0.01s

<!-- CARROT:MANUAL:BEGIN PorterGap1 -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
Base following time for level 1 while dedicated Porter GAP is ON. 50=0.50s; 100=1.00s. Higher values widen the gap criterion; lower values narrow it. Preserve saved values and share the planner’s adjusted time with button decisions. Deceleration lookahead is separate; this does not guarantee distance or automatic braking.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterGap1 -->

## en: Porter GAP 2: follow time ×0.01s

<!-- CARROT:MANUAL:BEGIN PorterGap2 -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
Base following time for level 2 while dedicated Porter GAP is ON. 50=0.50s; 100=1.00s. Higher values widen the gap criterion; lower values narrow it. Preserve saved values and share the planner’s adjusted time with button decisions. Deceleration lookahead is separate; this does not guarantee distance or automatic braking.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterGap2 -->

## en: Porter GAP 3: follow time ×0.01s

<!-- CARROT:MANUAL:BEGIN PorterGap3 -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
Base following time for level 3 while dedicated Porter GAP is ON. 50=0.50s; 100=1.00s. Higher values widen the gap criterion; lower values narrow it. Preserve saved values and share the planner’s adjusted time with button decisions. Deceleration lookahead is separate; this does not guarantee distance or automatic braking.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterGap3 -->

## en: Porter GAP 4: follow time ×0.01s

<!-- CARROT:MANUAL:BEGIN PorterGap4 -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
Base following time for level 4 while dedicated Porter GAP is ON. 50=0.50s; 100=1.00s. Higher values widen the gap criterion; lower values narrow it. Preserve saved values and share the planner’s adjusted time with button decisions. Deceleration lookahead is separate; this does not guarantee distance or automatic braking.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterGap4 -->

## en: Porter: deceleration lookahead ×0.1s

<!-- CARROT:MANUAL:BEGIN PorterLeadReactionTime -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
Lead-closing projection while dedicated Porter GAP is ON. 80=8s; 60=6s; range 4–8s. Higher values can request button deceleration farther away; lower values can wait until closer. Applied to both button lead limits and lead-based low-target cancellation. OFF retains the existing 8s projection. Model stop/navigation targets and physical braking are separate. Dedicated GAP adds distance error divided by this time to lead speed; outside the selected gap, a larger value allows less approach speed. Outside-gap button approach calculations also add the time for 1km/h requests to lower the stock setting toward lead speed, using CruiseButtonTest2 spacing. The existing low-target cancellation time basis is unchanged.
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterLeadReactionTime -->

## zh: 波特：低目标速度时取消巡航

<!-- CARROT:MANUAL:BEGIN PorterAutoCancelBelow30 -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
默认关闭，仅适用于波特II EV且SpeedFromPCM=0。取消阈值在下方调整。仅未来计划低于阈值时保持按钮减速，当前计划也低于阈值并持续0.3秒后请求取消直至原厂巡航关闭。零速计划、选择速度、导航及近距离前车目标同样参与判断。依据目标速度而非实际车速，不提供制动。开启时自动SET目标须不低于取消阈值与30km/h中的较大值。立即生效。
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterAutoCancelBelow30 -->

## zh: 波特：巡航取消阈值

<!-- CARROT:MANUAL:BEGIN PorterAutoCancelSpeed -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
默认30km/h，范围10–60km/h，步长1km/h。低目标速度取消开启时，目标持续0.3秒严格低于此值后请求取消。增大在更高目标速度取消，减小等待更低目标速度。立即生效并重新计时待确认状态；已开始的取消保持至原厂巡航关闭。不改变原厂最低设定速度、按钮/Panda限制或实际制动能力。
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterAutoCancelSpeed -->

## zh: 波特：无响应后单次减速重试（试验）

<!-- CARROT:MANUAL:BEGIN PorterDecelRetry -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
默认关闭，仅适用于波特II EV普通巡航且SpeedFromPCM=0。Test3=2时三次减速请求连续无响应，等待至少3秒后仅增加一次SET−。须有新鲜车辆、规划、雷达输入且目标比原厂设定低至少1km/h；条件失效、时钟间断或关闭设置即丢弃待执行请求。再次失败保持停止；成功后也仅允许减速，RES+须手动按键或原厂关闭后恢复。每个原厂开启周期最多一次，手动按键不补充次数。中断时显示直接操作提示。不论试验开关状态，此警告显示时每秒重复两声提示音，警告消失时停止。遵循更高优先级警告音及现有音量设置。保留按钮/Panda限制，不保证制动或ECU接受。
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterDecelRetry -->

## zh: 波特：MAIN待机自动SET

<!-- CARROT:MANUAL:BEGIN PorterAutoSetMain -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
确认 MAIN 待机后，新踩油门至少一秒再松开时请求一次 SET−。启动后手动开启 MAIN；要求 30–160 km/h、D 挡、有效信号及松开制动。更改后同时重启主机和 Panda。每次最多六帧/120 毫秒，下次需新的油门动作并距最后发送至少三秒，不保证 ECU 接受。
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterAutoSetMain -->

## zh: 波特：专用车距

<!-- CARROT:MANUAL:BEGIN PorterGapUse -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
开启后使用波特 GAP 1–4 及反应时间判断前车接近和速度恢复；关闭后使用通用纵向 GAP，保留速度及驾驶模式修正。
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterGapUse -->

## zh: 波特GAP 1：跟车时间×0.01秒

<!-- CARROT:MANUAL:BEGIN PorterGap1 -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
启用波特专用车距时第1级基础跟车时间。50=0.50秒，100=1秒。增大扩大间隔判断，减小缩短。保留已有值，规划器修正后的时间也用于按钮判断。减速预测时间单独设置，不保证实际车距或自动制动。
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterGap1 -->

## zh: 波特GAP 2：跟车时间×0.01秒

<!-- CARROT:MANUAL:BEGIN PorterGap2 -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
启用波特专用车距时第2级基础跟车时间。50=0.50秒，100=1秒。增大扩大间隔判断，减小缩短。保留已有值，规划器修正后的时间也用于按钮判断。减速预测时间单独设置，不保证实际车距或自动制动。
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterGap2 -->

## zh: 波特GAP 3：跟车时间×0.01秒

<!-- CARROT:MANUAL:BEGIN PorterGap3 -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
启用波特专用车距时第3级基础跟车时间。50=0.50秒，100=1秒。增大扩大间隔判断，减小缩短。保留已有值，规划器修正后的时间也用于按钮判断。减速预测时间单独设置，不保证实际车距或自动制动。
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterGap3 -->

## zh: 波特GAP 4：跟车时间×0.01秒

<!-- CARROT:MANUAL:BEGIN PorterGap4 -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
启用波特专用车距时第4级基础跟车时间。50=0.50秒，100=1秒。增大扩大间隔判断，减小缩短。保留已有值，规划器修正后的时间也用于按钮判断。减速预测时间单独设置，不保证实际车距或自动制动。
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterGap4 -->

## zh: 波特：减速预测时间×0.1秒

<!-- CARROT:MANUAL:BEGIN PorterLeadReactionTime -->
<!-- CARROT:SECTION:BEGIN BEHAVIOR -->
启用波特专用车距时的前车接近预测时间。80=8秒，60=6秒，范围4–8秒。增大可能更远时请求按钮减速，减小可能更近时请求。同时用于前车限速及低目标速度取消判断。关闭专用车距仍使用原8秒。模型停车、导航目标及实际制动另行处理。 专用GAP将距离误差除以此时间后加到前车速度；在选定间隔外，值越大允许的接近速度越小。 间隔外的按钮接近计算另加原厂设定速度按1km/h请求降至前车速度所需时间，间隔由CruiseButtonTest2决定。原低目标取消判断的时间基准不变。
<!-- CARROT:SECTION:END BEHAVIOR -->
<!-- CARROT:MANUAL:END PorterLeadReactionTime -->
