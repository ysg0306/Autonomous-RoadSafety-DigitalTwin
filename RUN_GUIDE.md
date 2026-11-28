# 마인크래프트 교통안전 디지털 트윈

마인크래프트 일반 채팅으로 시나리오를 선택한다. 라즈베리파이의 MediaPipe 분석 결과가 nCube AE의 Mobius 리소스에 저장되면, MQTT 구독기가 가상 차량을 제어한다. 리소스브라우저에서 명령, 측정값, 제어 결과를 같은 요청 ID로 확인한다.

| 명령 | 측정과 제어 |
| --- | --- |
| `!mode alcohol` | 4초 시선·손동작 모의검사의 통과 여부로 가상 시동을 제어한다. 홍채 중심 변동폭을 기록한다. |
| `!mode pedestrian` | 발목 위치로 차도 진입과 가까움·멀리 있음을 판정한다. 접근 또는 고개 숙임은 경보, 적색 신호의 차도 진입은 긴급 제동으로 이어진다. |
| `!mode drowsy` | EAR 0.20 미만이 1.5초 지속되면 가상 차량이 경보를 표시하고 감속한다. |

## 환경 설정

1. Mobius와 MQTT 브로커를 시작한다. Mobius의 알림 브로커와 구독기가 같은 브로커를 사용해야 한다.
2. `conf.js`를 수업용 nCube-Thyme 폴더의 설정에 적용한 뒤 그 폴더에서 `node thyme.js`를 실행한다. `/Mobius/RoadSafetyTwin` 아래에 `control`, `vision`, `feedback`이 생성되는지 확인한다.
3. 빈 테스트 월드에서 Spigot과 RaspberryJuice를 시작한다. 기본 RaspberryJuice TCP 포트는 4711이다.
4. 모든 프로세스의 `MOBIUS_HOST`, `MOBIUS_PORT`, `MOBIUS_CSE`, `MOBIUS_AE`, `MOBIUS_ORIGIN` 값을 맞춘다. 기본값은 `127.0.0.1`, `7579`, `Mobius`, `RoadSafetyTwin`, `SRoadSafetyTwin`이다. 다른 장치가 접속할 때는 서버의 LAN 주소를 사용한다. 구독기의 `MQTT_HOST`, `MQTT_PORT`와 필요하면 `MOBIUS_CSE_ID`를 설정한다.

제어 PC에서 실행한다. `--origin` 좌표의 도로 구역은 블록으로 덮이므로 테스트 월드의 빈 위치를 지정한다.

~~~bash
python -m pip install -r requirements-controller.txt
python minecraft_dt_subscriber.py --origin 100 64 100
python resource_browser.py
~~~

리소스브라우저는 `http://127.0.0.1:8088`에서 열린다. 수업용 oneM2M 리소스브라우저에서도 같은 AE와 세 컨테이너를 조회할 수 있다. [KETI 리소스브라우저](https://github.com/IoTKETI/mobius-open-platform/tree/master/resource_browser)

라즈베리파이에서 실행한다. `models/`에 공식 `face_landmarker.task`, `hand_landmarker.task`, `pose_landmarker_lite.task`를 저장한다. CSI 카메라 모듈은 `--camera-backend picamera2`를 사용한다. Picamera2는 Raspberry Pi OS에서 준비하고 가상 환경에서 장치 패키지에 접근할 수 있게 설정한다. [MediaPipe 모델 가이드](https://developers.google.com/edge/mediapipe/solutions) · [Raspberry Pi 카메라](https://www.raspberrypi.com/documentation/accessories/camera-software.html)

~~~bash
python -m pip install -r requirements-vision.txt
python ai_vision_publisher.py --camera 0
~~~

보행자 시연에서 카메라 프리뷰의 빨간 영역은 차도, 노란 영역은 가까운 거리 구간이다. 카메라 위치에 맞춰 `--zones zones.json`으로 영역을 바꿀 수 있다. `road`와 `near`는 각각 화면 좌표를 0~1로 정규화한 꼭짓점 목록이다. 보행자가 정면에 서 있을 때 프리뷰에서 `C`를 눌러 고개 기준 각도를 잡는다. 음주 모의검사는 얼굴과 손이 확인되면 시작한다. 4초 동안 두 표적을 순서대로 집으며 집기 사이에 손가락을 편다.

## 통신 확인과 영상 촬영

카메라 없이 테스트하려면 Publisher를 `python ai_vision_publisher.py --demo`로 실행하고 Minecraft 채팅에서 모드를 선택한다. 음주 모의검사는 기본적으로 실패를 재현한다. 통과 경로는 `--demo --demo-alcohol passed`로 실행한다.

기말 영상에서는 **라즈베리파이 카메라 프리뷰, Mobius 로그, 리소스브라우저, Minecraft 월드**를 함께 보여준다. 모드 전환 뒤 `control`·`vision`·`feedback`에 보이는 요청 ID와 차량의 움직임을 비교한다. 실제 카메라로 미션 실패 및 시동 차단, 눈 감김 및 감속, 적색 신호에 차도 진입 및 AEB를 차례로 기록한다.

파일 역할, JSON, 예외 처리와 수용 기준은 [구현 명세서](IMPLEMENTATION_SPEC.md)에 있다.

## 검증 결과

프로젝트 폴더에서 `python -m unittest -v`를 실행하면 미션 순서와 시간 초과, EAR 경계값, 차도 다각형, 모드 전환·MQTT 순서에 대한 테스트 9개를 실행한다.

실제 Mobius(SQLite), nCube-Thyme, MQTT 브로커를 통과하는 연동 시험에서 음주 모의검사 통과·실패, 졸음 감속, 보행자 경보·AEB·정상 복귀, 데이터 유실 정지를 확인했다. 리소스브라우저에서 같은 요청 ID로 제어 결과를 확인했다. 해당 연동 시험의 영상 입력은 `--demo`였고, Minecraft 측에는 RaspberryJuice 소켓 명령을 받는 시험 장치를 사용했다. 실제 라즈베리파이 카메라와 Minecraft 월드에서의 시연은 실습 환경에서 검증한다.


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


보행자 `--demo` 타임라인: 모드 선택 후 0~2초 정상, 2~4초 접근 경보, 4~24초 차도 점유(주황색 보행자 20초 유지), 24초 이후 차도 이탈 및 점진 재출발. 같은 시연을 반복하려면 `!mode pedestrian`을 다시 입력한다. 실제 카메라 모드의 점유 시간은 영상 판정을 따른다.


## 졸음 경고음

DROWSY 상태에서는 정지하지 않고 기존 저속(정상 속도의 약 33%) 주행을 유지하며, 제어 PC에서 즉시 경고음을 내고 1.5초마다 반복한다. Windows에서는 동봉한 drowsy_warning.wav를 비동기로 재생한다. 1200Hz의 짧은 삐 소리를 0.12초씩 네 번(사이 간격 0.08초) 재생하며, 이 묶음을 1.5초마다 반복한다. 구독기를 복사할 때 WAV 파일도 같은 폴더에 둔다. 다른 OS에서는 터미널 벨을 사용하므로 터미널 소리 설정에 따라 들리지 않을 수 있다. 정상 상태로 복귀하거나 모드가 바뀌면 반복 경고를 해제하고 점진 가속한다. 이미 재생 중인 짧은 소리는 끝까지 들릴 수 있다. 카메라 추적 또는 통신이 유실된 경우에는 기존 정지 동작을 유지한다.


카메라에서 빨간 물건이 파랗게 보이면 `python ai_vision_publisher.py --camera-backend picamera2 --swap-red-blue`로 실행한다. 이 옵션은 프리뷰와 AI 분석 전에 빨강·파랑 채널을 함께 교환한다. 정상 색상 환경에서는 옵션을 생략한다.


알콜 모의검사 기본 제한 시간은 4초이며 `--mission-seconds 3.5`처럼 조정할 수 있다. 실제 카메라와 데모에 동일하게 적용하고, 프리뷰에 경과 시간/제한 시간을 초 단위로 표시한다.


## Freeboard 기능별 대시보드

수업에서 사용한 Freeboard에 알콜·졸음·보행자의 핵심 값을 표시한다. 노트북에서 `freeboard_bridge.py`를 실행하면 Mobius 최신값을 수집하고 로컬 SQLite에 보관하며 CSV로 내보낼 수 있다. 설정 파일은 `freeboard_dashboard.json`이며 자세한 실행은 [Freeboard 안내](FREEBOARD_GUIDE.md)를 따른다. 기존 리소스브라우저와 연결 설정은 유지한다.


### 보행자 미검출과 추적 유실

보행자 모드에서는 정상 카메라 프레임에서 사람이 검출되지 않거나 발목으로 차도 점유를 판정할 수 없으면 NORMAL로 주행한다. 기존 tracking_lost 보행자 알림도 NORMAL로 처리한다. 이때 차도 점유는 false, 거리 구간은 far로 표시한다. 검출된 차도 점유에 대한 거리별 감속·AEB는 유지한다. 실제로 사람이 가려진 경우에도 주행할 수 있는 시연 정책이며, 사람 부재를 보장하는 판정은 아니다. 카메라 프레임 유실(camera_lost), 통신 유실과 졸음 모드의 얼굴 추적 유실 정지는 유지한다.


보행자 거리 판정은 차량 진행 방향을 고려한다. 차량 앞부분이 보행자 X 좌표를 이미 지난 경우 거리는 음수이며 정상 주행한다. 뒤쪽 보행자에 대해 거리를 0으로 고정해 AEB를 거는 오류를 수정했다. 0~3블록의 전방 보행자는 기존대로 정지한다. feedback의 pedestrian_distance_blocks가 음수이면 차량 앞부분 뒤쪽이라는 뜻이다.
