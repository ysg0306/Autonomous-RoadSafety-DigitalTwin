# 확정 구현 명세

기준: 2026-11-28 대화에서 확정한 수업용 교통안전 디지털 트윈. 실행 순서는 README.md를 따른다. 실제 도로·차량용 시스템이 아니다.

## 구성과 통신

```text
Minecraft 채팅 → 차량 구독기 → HTTP → Mobius/control
USB 카메라 → 라즈베리파이 MediaPipe → HTTP → Mobius/vision
Mobius/vision → MQTT → 차량 구독기 → mcpi/RaspberryJuice → Minecraft
차량 구독기 → HTTP → Mobius/feedback
Mobius 최신 CIN → Freeboard 브리지 → SQLite / JSON API → Freeboard
```

nCube-Thyme의 기존 AE·컨테이너 설정과 환경변수를 유지한다. 기본 AE는 `/Mobius/RoadSafetyTwin`, 컨테이너는 `control`, `vision`, `feedback`이다. HTTP·MQTT·RaspberryJuice 기본 포트는 7579·1883·4711이다.

| 파일 | 책임 |
| --- | --- |
| conf.js | 수업 nCube-Thyme AE·컨테이너 설정 |
| ai_vision_publisher.py | control 조회, 활성 모드 모델 추론, vision 기록 |
| minecraft_dt_subscriber.py | 채팅·MQTT 검증, 맵·차량·경고음 제어, feedback 기록 |
| drowsy_warning.wav | Windows용 4회 비프음 |
| resource_browser.py | 원본 리소스와 최신 CIN 조회, 8088 |
| freeboard_bridge.py | 최신 CIN 수집·로컬 SQLite·Freeboard JSON·CSV, 8089 |
| freeboard_dashboard.json | Freeboard 기능별 패널 설정 |

## 모드별 판정

알콜: Face/Hand Landmarker로 얼굴과 손이 보이면 4초 미션을 시작한다. 정면 주시 중 왼쪽·오른쪽 표적을 순서대로 집고 중간에 손가락을 펴야 통과한다. 손끝 간격/손바닥 길이가 0.35 미만이면 집기로 판정한다. 정면 주시는 양쪽 홍채 가로 비율이 각각 0.15~0.85인 경우다. 미완료·시간 초과는 LOCKED, 성공은 NORMAL, 대기·진행은 WAITING이다. 홍채 평균 위치의 유효 표본 최댓값-최솟값을 iris_range로 기록하되 시동 판정에 쓰지 않는다. 혈중알코올농도를 측정하지 않는다. `--mission-seconds`로 시간을 바꿀 수 있다.

졸음: Face Landmarker에서 계산한 양안 EAR 평균이 0.20 미만인 유효 관측이 1.5초 연속이면 DROWSY다. 유효 프레임 간격이 0.45초를 넘거나 얼굴 추적이 끊기면 감김 타이머를 초기화한다. DROWSY는 정상 속도의 약 33%(0.28/0.85)로 주행하며 1.5초마다 짧은 1200Hz 비프음 네 번을 반복한다. 정상 복귀 시 반복 경고를 해제하고 점진 가속한다. 얼굴 미검출은 TRACKING_LOST 정지다.

보행자: Pose Landmarker의 발목 가시성 0.6 이상을 사용한다. 빨간 차도 다각형에 유효 발목 하나라도 들어오면 road_occupied=true다. 유효한 두 발목이 모두 밖이면 false다. 판정 불가·사람 미검출도 확정된 시연 정책에 따라 false, far, 고개 각도 null로 보내 NORMAL 주행한다. 구버전 pedestrian tracking_lost 알림도 NORMAL로 처리한다. 가림과 실제 부재를 구분하지 못할 수 있다.

카메라 노란 영역은 near 주의 경보용이다. 차도 밖 near 또는 보정된 고개 숙임 35° 초과는 PEDESTRIAN_ALERT지만 거리 제한 없는 경우 정상 속도를 유지한다. C 키로 고개 기준을 잡지 않으면 각도는 null이다. 적색 신호만으로 즉시 정지하지 않는다.

## 거리와 움직임

도로는 61블록, 횡단보도 시작 상대 X=36, 보행자 X=37, 차량 길이 4블록이다. 블록 거리 = 보행자 X - 차량 앞부분 X이며 카메라의 실거리 추정값이 아니다. 차량 앞부분이 지나면 음수이고 정상 주행한다.

| 전방 거리 | 속도 제한 | 상태 |
| --- | --- | --- |
| >10 | 100% | NORMAL |
| 7~10 | 70% | PEDESTRIAN_ALERT |
| 4~6 | 30% | PEDESTRIAN_ALERT |
| 0~3 | 0% | AEB |
| <0 | 100% | NORMAL |

감속은 즉시, 가속은 초당 속도 비율 0.5 증가다. 기본 정상 속도는 0.28초/블록이며 소수 이동량을 누적해 블록 단위로 그린다. 매 제어·이동 뒤 거리 제한을 다시 적용한다. 정지 시 미사용 이동량을 버린다. 도로 끝에서 처음으로 순환하며 새 요청 ID는 위치·속도를 초기화한다.

## 데이터 계약과 예외

모든 레코드는 schema_version=1, request_id, mode(alcohol/pedestrian/drowsy)를 포함한다.

| 레코드 | 주요 값 |
| --- | --- |
| control | issued_at |
| vision | seq, observed_at, status, measurements |
| alcohol measurements | mission, elapsed_ms, iris_range |
| drowsy measurements | ear, eyes_closed_ms, drowsy |
| pedestrian measurements | road_occupied, distance_zone, head_pitch_deg, person_detected(실제 카메라) |
| feedback | seq, state, vehicle_x, speed_ratio, target_speed_ratio, pedestrian_distance_blocks, minecraft_verified, applied_at |

시각은 UTC ISO 8601이다. request_id는 시연마다 새로 생성하고 seq는 요청별 증가한다. Publisher는 control을 0.5초마다 조회하고 vision을 기본 0.25초마다 전송하며 상태 변경은 다음 처리에서 즉시 보낸다. 실제 추론 속도와 네트워크 지연에 따라 주기가 늘어날 수 있다.

구독기는 현재 요청·모드와 일치하고 증가 순번이며 관측 나이가 -0.5초 이상 2초 미만인 메시지만 적용한다. 데이터가 2초 이상 유실되면 SIGNAL_LOST로 정지한다. camera_lost와 졸음 얼굴 추적 유실은 TRACKING_LOST 정지다. 보행자 추적 유실만 NORMAL 예외를 적용한다. MQTT 수신은 큐로 전달하고 mcpi 접근은 메인 루프에서 수행한다.

CIN은 JSON 문자열을 m2m:cin.con에 저장한다. MQTT 구독은 vision CIN 생성(net=3), nct=2이며 `/oneM2M/req/{CSE_ID}/{AE_ID}/json`을 사용한다. vrq 검증 알림에 같은 rqi와 rsc=2000으로 응답한다. 기존 구독 충돌(409)은 대상과 이벤트 설정이 일치해야 허용한다.

## Freeboard와 검증 범위

Freeboard는 같은 요청 ID의 vision·feedback을 연결하고 각 모드의 마지막 값을 유지한다. 서로 다른 seq의 최신 관측·제어가 표시될 수 있으므로 각각의 시각을 제공한다. 2초 이상 지난 측정은 지난 값으로 구분한다. 브리지 실행 이후 포착한 최신 CIN을 SQLite에 보관하고 CSV로 내보낸다. 전체 과거 CIN·원본 영상의 수집기는 아니다. 자세한 구성은 FREEBOARD_GUIDE.md를 따른다.

자동 테스트 20개 통과. 실제 Mobius HTTP 연결 및 Freeboard 화면·API·CSV 응답을 확인했다. 카메라의 정량 정확도·평균 FPS·지연·실제 사고 예방 효과는 측정하지 않았다. Raspberry Pi의 얼굴·손 동시 추론에서 지연이 관찰돼 미션 기본 시간을 4초로 확정했다.
