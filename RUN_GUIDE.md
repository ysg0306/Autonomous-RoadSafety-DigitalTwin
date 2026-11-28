# MediaPipe 기반 마인크래프트 교통안전 디지털 트윈

라즈베리파이 USB 카메라의 분석 결과를 Mobius에 저장하고 MQTT로 받아 Minecraft 차량을 제어한다. 일반 채팅에서 모드를 바꾸며 Freeboard에서 기능별 핵심 값을 확인한다. 수업용 시뮬레이션이며 실제 음주 판정이나 차량 제어 시스템은 아니다.

| 채팅 | 확정 동작 |
| --- | --- |
| `!mode alcohol` | 얼굴·손이 확인되면 4초 시선·손동작 미션 시작. 두 표적을 왼쪽부터 집고 중간에 손가락을 편다. 실패는 LOCKED, 성공은 정상 출발. 홍채 변동폭은 참고 기록이다. |
| `!mode drowsy` | EAR < 0.20이 연속 1.5초 이상이면 약 33% 속도로 주행하며 노트북에서 삐 소리 네 번을 1.5초마다 반복한다. |
| `!mode pedestrian` | 카메라의 발목 위치로 차도 점유를 판정하고, Minecraft 전방 보행자까지의 블록 거리로 감속·AEB를 적용한다. |

## 보행자 거리 규칙

| 차량 앞부분에서 보행자까지 | 속도 제한 |
| --- | --- |
| 10블록 초과 | 100% |
| 7~10블록 | 70% |
| 4~6블록 | 30% |
| 0~3블록 | 정지 / AEB |
| 음수: 차량 앞부분이 이미 지남 | 정상 주행 |

61블록 도로·횡단보도·보도·신호등·4블록 차량을 유지한다. 빨간 화면 영역은 차도이고 노란 영역은 가까움 경보용이다. 두 영역이 겹친다고 즉시 정지하지 않는다. 블록 거리는 Minecraft 진행 방향 좌표 기준이며 실제 카메라 거리 측정이 아니다. 차도 밖 접근·고개 숙임 35° 초과는 주의 경보다. 신호등 색은 거리 제어 조건에 사용하지 않는다.

보행자 미검출·발목 판정 불가는 NORMAL로 처리한다. 가림으로 사람을 놓친 경우에도 주행할 수 있는 시연 정책이다. 카메라 단절·통신 유실과 졸음 얼굴 추적 유실은 정지한다. 위험 해소 후 속도 비율을 초당 0.5씩 높여 정지에서 약 2초 후 정상 속도로 복귀한다.

## 연결과 실행 순서

1. 노트북에서 Mobius·MQTT 브로커와 Spigot·RaspberryJuice를 실행한다.
2. 수업 nCube-Thyme의 기존 `conf.js` 설정을 유지하고 `node thyme.js`를 실행한다. AE 아래 `control`, `vision`, `feedback`을 확인한다.
3. 아래 차량 구독기를 실행한다. `--origin` 구역을 다시 그리므로 빈 테스트 월드의 기존 좌표를 사용한다.
4. 라즈베리파이 카메라 Publisher를 하나만 실행한다. `--demo` 프로세스와 동시에 실행하지 않는다.
5. Minecraft 일반 채팅에 모드 명령을 입력한다. `/`는 붙이지 않는다.

기존 환경변수는 유지한다. 기본값은 `MOBIUS_HOST=127.0.0.1`, `MOBIUS_PORT=7579`, `MOBIUS_CSE=Mobius`, `MOBIUS_AE=RoadSafetyTwin`, `MOBIUS_ORIGIN=SRoadSafetyTwin`이다. 현재 노트북 LAN 주소는 `192.168.54.183`이며 네트워크가 바뀌면 확인한다. MQTT 기본 포트는 1883, RaspberryJuice는 4711이다. `MQTT_HOST`, `MQTT_PORT`, `MOBIUS_CSE_ID`, `MC_HOST`, `MC_PORT`도 기존 설정을 유지한다.

노트북 PowerShell에서:

```powershell
python -m pip install -r requirements-controller.txt
python minecraft_dt_subscriber.py --origin 100 64 100
```

구독기와 `drowsy_warning.wav`는 같은 폴더에 둔다. Windows는 WAV를 비동기로 재생하며 다른 OS는 터미널 벨을 사용한다. 기존 다른 좌표·접속 옵션이 있다면 그 실행 명령을 그대로 쓴다.

라즈베리파이의 기존 가상환경과 모델 파일을 사용한다. 처음 준비할 때만 `python -m pip install -r requirements-vision.txt`를 실행하고 `models/`에 `face_landmarker.task`, `hand_landmarker.task`, `pose_landmarker_lite.task`를 둔다.

```bash
cd ~/YSG/Autonomous-RoadSafety-DigitalTwin
source .venv/bin/activate
MOBIUS_HOST=192.168.54.183 MOBIUS_PORT=7579 python ai_vision_publisher.py --camera-backend opencv --camera 0
```

USB 장치 번호는 실제로 작동한 번호로 바꾼다. `v4l2-ctl --list-devices`로 확인할 수 있다. 이 프로젝트의 현재 카메라는 USB다. CSI 카메라를 사용할 때만 별도로 Picamera2를 준비해 `--camera-backend picamera2`를 지정한다.

- 빨강·파랑이 뒤바뀌면 `--swap-red-blue`를 붙인다. 프리뷰와 AI 입력에 함께 적용한다.
- 검사 시간은 기본 4초다. `--mission-seconds 3.5`로 조절할 수 있다.
- 카메라 프리뷰가 보이는 데스크톱 환경에서 실행한다. 보행자 모드는 전신·발목이 보여야 한다.
- `--zones zones.json`으로 차도·가까운 구역을 지정한다. 각 꼭짓점은 화면의 0~1 좌표다. 프리뷰의 C 키로 고개 기준 각도를 잡는다.

코드 변경 후 관련 Python 프로세스를 종료하고 재실행해야 적용된다.

## 시각화와 저장

- [Freeboard 실행 안내](FREEBOARD_GUIDE.md): 기능별 핵심 값, 마지막 측정 시각, 차량 상태 및 추이. 노트북에서 `python freeboard_bridge.py --freeboard-dir freeboard` 실행 후 `http://127.0.0.1:8089/`에 접속한다.
- 원본 리소스 확인: 새 터미널에서 `python resource_browser.py`, `http://127.0.0.1:8088/` 접속.
- Freeboard 브리지는 실행 중 0.5초마다 최신 CIN을 수집해 로컬 SQLite에 중복 없이 저장한다. CSV를 다운로드할 수 있다. 과거 Mobius 전체 이력을 소급 수집하거나 모든 영상 프레임을 저장하지는 않는다.

## 데모와 검증

카메라 없이 `python ai_vision_publisher.py --demo`로 통신을 확인한다. 알콜 데모는 4초 뒤 실패하며, `--demo --demo-alcohol passed`는 통과한다. 보행자는 4~24초에 차도를 점유해 감속·정지를 충분히 보여준다. 실제 카메라에서는 영상 판정을 따른다.

```bash
python -m unittest discover -v
```

현재 자동 테스트 20개가 통과한다. 미션·EAR·거리 경계·가속·미검출 정상 복귀·후방 보행자·요청 순서·Freeboard 저장과 요청 ID 연결을 검사한다. 실제 Mobius 응답과 Freeboard 화면·CSV 응답도 확인했다. 인식 정확도·평균 FPS·반응 지연·사고 예방 효과를 정량 측정한 결과는 아직 없다.

구현 계약은 [IMPLEMENTATION_SPEC.md](IMPLEMENTATION_SPEC.md), 제출 계획서는 [documents/project_plan_final.pdf](documents/project_plan_final.pdf)를 확인한다. 로컬 인수인계 폴더의 제출 파일은 상위 `documents/final/`에 있다.
