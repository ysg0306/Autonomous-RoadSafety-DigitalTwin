# 마인크래프트 교통안전 디지털 트윈 구현 명세서

마인크래프트 채팅에서 안전 시나리오를 선택하면 라즈베리파이 카메라가 해당 모드를 분석한다. 측정값은 Mobius를 거쳐 가상 차량의 시동 차단, 경보, 감속, 긴급 제동으로 이어진다. 카메라 한 대로 세 모드를 차례로 시연한다. 프로젝트 계획서 수정본과 수업 5장 표정인식 Minecraft 제어 예제를 기준으로 하며, 아래 수치는 시뮬레이션용이다.

## 1. 시스템 구성과 파일별 역할

~~~text
Minecraft 채팅 → Python 구독기 → HTTP POST Mobius/control
라즈베리파이 → HTTP GET Mobius/control/la → 해당 모드 적용
카메라 → MediaPipe → HTTP POST Mobius/vision
Mobius/vision → MQTT → Python 구독기 → mcpi/RaspberryJuice → 가상 차량
                    제어 적용 결과 → HTTP POST Mobius/feedback
리소스브라우저 → HTTP GET Mobius의 컨테이너와 최신 CIN → 실시간 표시
~~~

| 파일 | 실행 위치 | 책임 |
| --- | --- | --- |
| `conf.js` | 수업용 nCube-Thyme 환경 | 기존 AE와 `vision`·`feedback` 리소스 설정에 `control` 컨테이너를 추가한다. |
| `ai_vision_publisher.py` | 라즈베리파이 | `control/la`를 읽고 활성 모드의 영상만 분석한다. 기존 시동 미션, EAR·자세 계산, HTTP 전송에 모드 조회, 홍채 변동폭, 보행자 거리 구간을 추가한다. |
| `minecraft_dt_subscriber.py` | Minecraft 제어 PC | 채팅으로 받은 모드를 `control`에 기록한다. MQTT로 받은 `vision` 결과를 검증해 차량에 적용하고 `feedback`을 기록한다. |
| `resource_browser.py` | 관찰용 PC | `control`, `vision`, `feedback`의 실제 리소스 ID와 최신 CIN을 2초마다 표시한다. |

구독 생성, CIN 추출, `mc.setBlock()`과 `mc.postToChat()`은 수업 예제를 활용한다. 플레이어 입력은 `mc.events.pollChatPosts()`로 읽는다. Pi에서는 연결 방식에 맞게 USB 웹캠은 OpenCV, Raspberry Pi 카메라 모듈은 Picamera2로 읽고 RGB 프레임을 MediaPipe에 전달한다. [RaspberryJuice 명령](https://github.com/zhuowei/RaspberryJuice#extra-commands) · [Raspberry Pi 카메라 문서](https://www.raspberrypi.com/documentation/accessories/camera-software.html) · [MediaPipe 설치 가이드](https://developers.google.com/edge/mediapipe/solutions/setup_python)

Publisher의 `--models` 경로에는 `hand_landmarker.task`, `face_landmarker.task`, `pose_landmarker_lite.task`를 둔다. Mobius HTTP, MQTT, RaspberryJuice 연결의 기본 포트는 각각 `7579`, `1883`, `4711`이다. 제어 PC와 라즈베리파이가 사용하는 서버 주소는 실습 환경에 맞춰 설정한다.

## 2. 채팅과 모드 전환

| 일반 채팅 입력 | 모드 | 촬영 준비 |
| --- | --- | --- |
| `!mode alcohol` | 음주 모의검사 | 얼굴과 손이 나오도록 촬영하고 Pi 카메라 프리뷰에 미션 표적을 표시한다. |
| `!mode pedestrian` | 보행자 확인 | 카메라를 고정하고 발목과 모의 차도 경계가 보이게 촬영한다. |
| `!mode drowsy` | 졸음 검사 | 운전자의 양쪽 눈이 보이게 촬영한다. |

1. 유효한 명령마다 새 `request_id`를 발급한다. 같은 모드를 다시 선택하면 새 시연을 시작한다.
2. `control` 저장이 확인되면 새 요청을 활성화하고 `WAITING`으로 전환한다. 구독기는 채팅으로 선택을 알리고 첫 측정값을 받을 때까지 차량을 정지시킨다. HTTP 응답이 시간 초과되면 `control/la`의 요청 ID로 저장 여부를 확인하고, 실패 시 채팅으로 알린다.
3. Publisher는 `control/la`를 기본 0.5초마다 조회한다. 새 요청 ID를 읽으면 모드별 타이머·측정값·순번을 초기화하고 필요한 모델만 실행한다.
4. 구독기는 현재 요청 ID·모드와 일치하고 `seq`가 마지막 적용 순번보다 큰 결과만 처리한다. 이전 요청이나 중복 알림은 건너뛴다. 프로세스를 재시작한 뒤 같은 채팅 명령을 입력하면 새 요청으로 시연을 다시 시작한다. 세 모드는 각각 실행할 수 있다.

## 3. Mobius와 데이터 계약

기본 AE 경로는 `/Mobius/RoadSafetyTwin`이다. nCube와 두 Python 프로세스에서 `MOBIUS_HOST`, `MOBIUS_PORT`, `MOBIUS_CSE`, `MOBIUS_AE`, `MOBIUS_ORIGIN`을 맞춘다. `MOBIUS_CSE_ID`, `MQTT_HOST`, `MQTT_PORT`는 실습 서버에 맞춰 설정한다.

| 컨테이너 | 쓰는 쪽 | 읽는 쪽 |
| --- | --- | --- |
| `control` | 구독기 HTTP POST | 라즈베리파이 HTTP GET `/control/la` |
| `vision` | 라즈베리파이 HTTP POST | 구독기 MQTT 알림 |
| `feedback` | 구독기 HTTP POST | 시연 확인용 HTTP GET `/feedback/la` |

HTTP CIN 생성은 `Content-Type: application/json; ty=4`, 등록된 `X-M2M-Origin`, 개별 호출마다 고유한 `X-M2M-RI`를 사용한다. 아래 JSON 객체를 직렬화한 문자열을 `m2m:cin.con`에 저장한다. `request_id`는 하나의 시연을 연결하는 UUID다. 시각은 UTC ISO 8601로 기록한다. [Mobius 저장 및 조회 가이드](https://iotketi.github.io/Mobius/en/#storing-and-reading-data)

구독기는 MQTT 연결을 확인한 뒤 `vision`에 CIN 생성 구독을 만든다. 생성 요청은 `ty=23`, `enc.net: [3]`, `nct: 2`, `nu: ["mqtt://{MQTT_HOST}:{MQTT_PORT}/{AE_ID}?ct=json"]`를 사용한다. 구독 토픽은 `/oneM2M/req/{CSE_ID}/{AE_ID}/json`이다. 알림의 `pc["m2m:sgn"]["nev"]["rep"]["m2m:cin"]["con"]`을 읽고, 서버가 `m2m:rqp`로 감싸면 먼저 안쪽 요청을 꺼낸다. `vrq` 검증 알림에는 같은 `rqi`와 `rsc: 2000`으로 응답하고 차량 처리는 건너뛴다. 구독 생성에서 `409`를 받으면 기존 구독의 대상과 이벤트 설정을 확인한다. [Mobius 구독 가이드](https://iotketi.github.io/Mobius/en/#subscriptions-and-notifications) · [MQTT 토픽 구현](https://github.com/IoTKETI/Mobius/blob/master/mobius/sgn_man.js)

### 요청·관측·피드백 필드

모든 레코드는 `schema_version: 1`, `request_id`, `mode`를 포함한다. 모드는 `alcohol`, `pedestrian`, `drowsy` 중 하나다.

| 레코드 | 추가 필드 |
| --- | --- |
| `control` | `issued_at` |
| `vision` | `seq`, `observed_at`, `status`, `measurements` |
| `feedback` | `seq`, `state`, `vehicle_x`, `applied_at`, `minecraft_verified` |

~~~json
{
  "schema_version": 1,
  "request_id": "607d08eb-581d-4faa-99fc-12ec8233748f",
  "mode": "pedestrian",
  "seq": 7,
  "observed_at": "2026-11-28T04:00:02.000Z",
  "status": "ok",
  "measurements": {
    "distance_zone": "near",
    "road_occupied": true,
    "head_pitch_deg": 40.5
  }
}
~~~

| 모드 | `measurements` |
| --- | --- |
| `alcohol` | `mission` (`waiting`, `running`, `passed`, `failed`), `elapsed_ms` (정수), `iris_range` (0~1 또는 `null`) |
| `pedestrian` | `distance_zone` (`near`, `far`, `unknown`), `road_occupied` (불리언 또는 `null`), `head_pitch_deg` (도 단위 숫자 또는 `null`) |
| `drowsy` | `ear` (숫자 또는 `null`), `eyes_closed_ms` (정수), `drowsy` (불리언) |

`seq`는 요청마다 1부터 증가한다. Publisher는 기본 0.25초마다 관측 상태를 보내고, 미션 완료 등 상태 변경은 바로 전송한다. `status`는 `ok`, `tracking_lost`, `camera_lost` 중 하나다. `null`은 값을 추정할 수 없음을 뜻한다.

구독기는 상태가 바뀔 때 `feedback`을 기록한다. `seq`에는 판정에 사용한 관측 번호를 넣고, 관측 없이 설정한 상태는 `null`을 사용한다. 차량과 상태 표시 블록을 읽어 적용 결과가 기대값과 일치하면 `minecraft_verified`를 `true`로 기록한다.

## 4. 모드별 측정과 제어

### 음주 모의검사

- Face Landmarker와 Hand Landmarker로 얼굴과 손이 확인되면 첫 표적을 표시하고 4초 타이머를 시작한다. 정면 주시 상태에서 엄지·검지로 왼쪽과 오른쪽 표적을 순서대로 집으면 통과한다. 두 집기 사이에 손가락을 한 번 편다.
- 시연용 정면 주시 조건은 눈 양끝 사이에서 양쪽 홍채 중심의 정규화된 가로 위치가 각각 0.15~0.85에 드는 상태다. 프레임마다 두 눈의 정규화 위치 평균을 구한다. 유효 프레임 2개 이상의 최댓값과 최솟값 차이를 `iris_range`로 기록한다.
- 4초 이내 성공이면 `NORMAL`, 미완료로 시간이 지나면 `LOCKED`다. 대기와 진행 중에는 정지한다. 완료 판정은 다음 요청까지 유지한다. 홍채 변동폭은 시연 보조 기록이며, 시동 판단은 미션 결과를 따른다.

### 졸음 검사

- Face Landmarker로 양쪽 눈의 EAR을 계산해 평균한다. 가로·세로 픽셀 단위로 변환한 뒤, 눈 세로 거리 두 개의 합을 눈 가로 거리의 두 배로 나눈다.
- `EAR < 0.20`인 유효 관측이 연속 1.5초 이상 이어지면 `DROWSY`로 경보와 감속을 적용한다. `EAR >= 0.20`이면 정상 주행으로 복귀한다. 추적이 끊기거나 유효 프레임 간격이 0.45초를 넘으면 감김 타이머를 초기화한다.

### 보행자 확인

- 고정 카메라 화면에 가까운 구역과 차도 구역을 다각형으로 지정한다. 좌표는 화면 너비·높이로 정규화하고, 거리 구간은 촬영 전에 바닥 기준선에 맞춘다. 발목의 가시성 초깃값은 `0.6`으로 둔다. 유효한 발목 하나라도 가까운 구역 안이면 `near`, 유효한 두 발목이 모두 밖이면 `far`, 그 외에는 `unknown`이다.
- 발목 하나라도 차도 구역 안이면 `road_occupied: true`, 두 발목이 보이고 모두 구역 밖이면 `false`다. 둘 중 어느 쪽도 확인할 수 없으면 `null`이다. 고개 각도는 코와 두 귀로 세로 기울기를 추정하고 정면 자세의 기준값을 빼서 기록한다. 기준값이 없으면 각도는 `null`로 둔다.
- Minecraft에서 보행 신호를 관리한다. 기본 시연은 적색이다. **적색 신호와 차도 진입이 함께 성립하면 즉시 AEB를 적용한다.** 그 외에 `near` 또는 고개 숙임 35° 초과이면 `PEDESTRIAN_ALERT`를 표시한다. AEB 뒤 차도 점유를 확인할 수 없는 동안 정지를 유지한다. 차도에서 벗어난 유효 결과가 들어오면 거리와 자세에 따라 정상 또는 주의 상태로 돌아간다.

## 5. 차량 상태와 예외 처리

| 상태 | Minecraft 동작 |
| --- | --- |
| `WAITING` | 모드 선택, 첫 관측 또는 미션을 기다리며 정지 |
| `NORMAL` | 기본 0.28초마다 한 블록 이동 |
| `LOCKED` | 시동 차단 및 정지 |
| `DROWSY` | 경보 표시, 기본 0.85초마다 한 블록 이동 |
| `PEDESTRIAN_ALERT` | 주의 경보 표시, 정상 이동 유지 |
| `AEB` | 긴급 제동 표시, 다음 제어 처리에서 이동 중지 |
| `TRACKING_LOST` | 영상 확인 필요를 표시하고 정지 |
| `SIGNAL_LOST` | 데이터 연결 확인 필요를 표시하고 정지 |

구독기는 형식, 요청 ID와 모드, 증가 순번, 측정 시각을 검증한다. 측정 후 2초가 지났거나 PC 시각보다 0.5초 넘게 앞선 관측은 폐기한다. 유효한 메시지가 2초를 넘겨 끊기면 `SIGNAL_LOST`로 전환한다. Pi와 PC의 시스템 시각을 맞추고, 타이머에는 각 장치의 단조 시계를 사용한다.

카메라가 끊기거나 졸음 EAR·보행자 차도 점유처럼 제어에 필요한 값을 잃으면 `TRACKING_LOST`로 정지한다. 음주 미션을 시작하기 위한 준비 중에는 `WAITING`으로 표시한다. 새 유효 관측이 오면 해당 모드의 규칙을 적용한다. AEB 이후 점유 미확인 상태에서는 계속 정지한다.

MQTT 콜백은 관측값을 큐로 넘기고, 메인 루프에서 채팅 조회와 블록 제어를 처리해 `mcpi` 연결을 한 곳에서 사용한다. 모드 확정과 상태 변경 때 채팅으로 알린다.

## 6. 실행 순서와 수용 기준

1. Mobius와 MQTT 브로커를 띄운다. nCube를 시작하고 세 컨테이너를 HTTP로 조회한다.
2. 테스트용 Minecraft 월드에서 Spigot·RaspberryJuice를 시작한다. 플레이어가 접속한 뒤 구독기를 실행하고 도로를 그릴 빈 영역의 시작점을 `--origin X Y Z`로 전달한다.
3. 라즈베리파이 Publisher를 실행한다. 먼저 기존 `--demo`를 바탕으로 선택된 모드에 맞는 고정 관측값을 보내 통신과 제어를 검증한다. 이어서 실제 카메라로 세 모드를 확인한다.

| 검사 | 통과 기준 |
| --- | --- |
| 채팅과 연동 | 유효 채팅으로 `control`에 새 요청이 생긴다. `vision`과 `feedback`에 같은 요청 ID가 찍히고 채팅 상태와 차량 블록 상태가 일치한다. |
| 리소스브라우저 | 모드 변경과 차량 상태 전환이 실제 Mobius `control`, `vision`, `feedback`에 저장되고 브라우저에서 같은 요청 ID로 확인된다. |
| 음주 모의검사 | 4초 이내 올바른 응시와 표적 집기로 차량이 출발한다. 시간 초과 또는 표적 순서 미완료 시 시동이 차단된다. |
| 졸음 검사 | `EAR = 0.20` 또는 1.5초 미만의 감김에는 경보가 없다. `EAR < 0.20`가 1.5초 이상 이어지면 경보가 뜨고 이동 간격이 늘어난다. |
| 보행자 확인 | 차도 밖 접근이나 고개 숙임은 주의 경보로 이어진다. 적색 신호에 차도로 진입한 뒤 차량 좌표가 멈춘다. 두 발목이 차도 밖으로 나오면 거리·자세에 맞는 상태로 돌아간다. |
| 모드 전환 | 새 모드를 선택한 뒤 이전 요청의 위험 알림과 현재 요청의 중복·역순 순번을 투입해도 차량 제어가 중복 적용되거나 이전 상태로 되돌아가지 않는다. |
| 추적·통신 유실 | 추적이 끊기면 타이머를 초기화하고 해당 제어 상태를 확인한다. Publisher를 중단하면 유효 데이터가 끊긴 뒤 2초 기준으로 차량이 정지한다. |


## 거리 기반 차량 제어 (2026-11-28)

기존 61블록 도로와 횡단보도·보도·신호등 구성을 유지한다. 보행자 모드에서 카메라가 차도 점유를 확인하면, 차량 앞 블록과 횡단보도의 보행자 X 좌표 사이에 남은 진행 방향 거리로 속도를 제한한다. 카메라 영상의 픽셀 거리를 실제 미터나 블록으로 추정하는 방식은 아니다. 보행자가 차도 밖에 있으면 기존 접근·고개 숙임 경보를 유지한다.

| 남은 블록 거리 | 정상 속도 대비 제한 |
| --- | --- |
| 10 초과 | 100% |
| 7~10 | 70% |
| 4~6 | 30% |
| 3 이하 | 0%, AEB |

차량이 이동할 때마다 거리를 다시 판정하며, 신호 색과 관계없이 차도 보행자에 대한 거리 제한을 적용한다. 감속과 긴급 정지는 즉시 적용한다. 위험 해소 후 속도 비율을 초당 0.5씩 올려 정지 상태에서 약 2초 후 정상 속도에 도달한다. 새 요청은 차량 위치와 속도를 초기화한다. 추적·통신 유실 정지는 유지한다. feedback에 speed_ratio, target_speed_ratio, pedestrian_distance_blocks를 추가한다. 기존 적색 신호 차도 진입 즉시 AEB 규칙은 이 거리 규칙으로 대체한다.

### 현재 실행 환경 점검

2026-11-28 노트북의 Python 3.12.14에서 OpenCV·NumPy·mcpi·paho는 발견됐고 MediaPipe·Picamera2는 발견되지 않았다. project/models 디렉터리와 세 모델 파일도 없다. OpenCV 카메라 0번은 열리지 않았으며 프레임 수신에 실패했다. 로컬 기본 포트 7579·1883·4711의 LISTEN 서버는 발견되지 않았다. 원격 라즈베리파이의 설치 상태나 카메라 동작은 이 결과로 판단할 수 없다.

실제 AI 경로는 MediaPipe Tasks의 FaceLandmarker(음주·졸음), HandLandmarker(음주), PoseLandmarker(보행자)이며 모델명은 face_landmarker.task, hand_landmarker.task, pose_landmarker_lite.task이다. 실제 Pi에서는 기존 안내대로 모델과 requirements-vision.txt를 준비하고 CSI 카메라는 --camera-backend picamera2를 사용한다. Mobius 및 MQTT 환경변수, conf.js와 라즈베리파이 접속 설정은 변경하지 않았다.

검증: `python -m unittest discover -s project -v`에서 9개 테스트 통과. 거리 경계, 접근 중 4단계 속도 제한과 3블록 정지, 위험 해소 후 가속, 추적·통신 유실 및 새 요청 초기화를 포함한다. 실제 카메라·Minecraft·Mobius 통합 시연은 아직 검증되지 않았다.


## 졸음 경고음

DROWSY 상태에서는 정지하지 않고 기존 저속(정상 속도의 약 33%) 주행을 유지하며, 제어 PC에서 즉시 경고음을 내고 1.5초마다 반복한다. Windows에서는 동봉한 drowsy_warning.wav를 비동기로 재생한다. 1200Hz의 짧은 삐 소리를 0.12초씩 네 번(사이 간격 0.08초) 재생하며, 이 묶음을 1.5초마다 반복한다. 구독기를 복사할 때 WAV 파일도 같은 폴더에 둔다. 다른 OS에서는 터미널 벨을 사용하므로 터미널 소리 설정에 따라 들리지 않을 수 있다. 정상 상태로 복귀하거나 모드가 바뀌면 반복 경고를 해제하고 점진 가속한다. 이미 재생 중인 짧은 소리는 끝까지 들릴 수 있다. 카메라 추적 또는 통신이 유실된 경우에는 기존 정지 동작을 유지한다.


알콜 모의검사 기본 제한 시간은 4초이며 `--mission-seconds 3.5`처럼 조정할 수 있다. 실제 카메라와 데모에 동일하게 적용하고, 프리뷰에 경과 시간/제한 시간을 초 단위로 표시한다.


## 보행자 추적 유실 정책 변경

보행자에 한해 tracking_lost 또는 차도 점유 미확인 상태는 NORMAL로 처리한다. Publisher는 정상 프레임에서 사람 미검출·발목 판정 불가이면 road_occupied=false, distance_zone=far, head_pitch_deg=null로 전송한다. 보행자를 가림으로 놓친 경우에도 주행할 수 있는 시연 정책이다. 앞 절의 보행자 추적 유실 정지·점유 미확인 AEB 유지 설명은 이 정책으로 대체한다. 실제 카메라 단절과 통신 유실, 졸음 얼굴 추적 유실은 기존 정지 규칙을 유지한다.


보행자 거리 판정은 차량 진행 방향을 고려한다. 차량 앞부분이 보행자 X 좌표를 이미 지난 경우 거리는 음수이며 정상 주행한다. 뒤쪽 보행자에 대해 거리를 0으로 고정해 AEB를 거는 오류를 수정했다. 0~3블록의 전방 보행자는 기존대로 정지한다. feedback의 pedestrian_distance_blocks가 음수이면 차량 앞부분 뒤쪽이라는 뜻이다.
