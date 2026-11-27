# 마인크래프트 교통안전 디지털 트윈

마인크래프트 일반 채팅으로 시나리오를 선택한다. 라즈베리파이의 MediaPipe 분석 결과가 nCube AE의 Mobius 리소스에 저장되면, MQTT 구독기가 가상 차량을 제어한다. 리소스브라우저에서 명령, 측정값, 제어 결과를 같은 요청 ID로 확인한다.

| 명령 | 측정과 제어 |
| --- | --- |
| `!mode alcohol` | 3초 시선·손동작 모의검사의 통과 여부로 가상 시동을 제어한다. 홍채 중심 변동폭을 기록한다. |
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

보행자 시연에서 카메라 프리뷰의 빨간 영역은 차도, 노란 영역은 가까운 거리 구간이다. 카메라 위치에 맞춰 `--zones zones.json`으로 영역을 바꿀 수 있다. `road`와 `near`는 각각 화면 좌표를 0~1로 정규화한 꼭짓점 목록이다. 보행자가 정면에 서 있을 때 프리뷰에서 `C`를 눌러 고개 기준 각도를 잡는다. 음주 모의검사는 얼굴과 손이 확인되면 시작한다. 3초 동안 두 표적을 순서대로 집으며 집기 사이에 손가락을 편다.

## 통신 확인과 영상 촬영

카메라 없이 테스트하려면 Publisher를 `python ai_vision_publisher.py --demo`로 실행하고 Minecraft 채팅에서 모드를 선택한다. 음주 모의검사는 기본적으로 실패를 재현한다. 통과 경로는 `--demo --demo-alcohol passed`로 실행한다.

기말 영상에서는 **라즈베리파이 카메라 프리뷰, Mobius 로그, 리소스브라우저, Minecraft 월드**를 함께 보여준다. 모드 전환 뒤 `control`·`vision`·`feedback`에 보이는 요청 ID와 차량의 움직임을 비교한다. 실제 카메라로 미션 실패 및 시동 차단, 눈 감김 및 감속, 적색 신호에 차도 진입 및 AEB를 차례로 기록한다.

파일 역할, JSON, 예외 처리와 수용 기준은 [구현 명세서](IMPLEMENTATION_SPEC.md)에 있다.

## 검증 결과

프로젝트 폴더에서 `python -m unittest -v`를 실행하면 미션 순서와 시간 초과, EAR 경계값, 차도 다각형, 모드 전환·MQTT 순서에 대한 테스트 5개를 실행한다.

실제 Mobius(SQLite), nCube-Thyme, MQTT 브로커를 통과하는 연동 시험에서 음주 모의검사 통과·실패, 졸음 감속, 보행자 경보·AEB·정상 복귀, 데이터 유실 정지를 확인했다. 리소스브라우저에서 같은 요청 ID로 제어 결과를 확인했다. 해당 연동 시험의 영상 입력은 `--demo`였고, Minecraft 측에는 RaspberryJuice 소켓 명령을 받는 시험 장치를 사용했다. 실제 라즈베리파이 카메라와 Minecraft 월드에서의 시연은 실습 환경에서 검증한다.
