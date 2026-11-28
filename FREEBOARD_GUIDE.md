# 교통안전 Freeboard 대시보드

노트북에서 실행한다. 라즈베리파이는 기존 카메라 Publisher만 실행하면 된다.
Mobius, nCube, MQTT와 차량 구독기는 그대로 켜 둔다. 추가 pip 패키지는 없다.

## 실행

프로젝트 Python 파일이 있는 폴더에서 새 PowerShell을 연다.
Freeboard를 처음 받을 때만 아래 명령을 실행한다.

```powershell
git clone --depth 1 https://github.com/Freeboard/freeboard.git freeboard
```

수업에서 받은 `freeboard-master` 폴더가 이미 있으면 새로 받지 않고 그 폴더를 사용할 수 있다.
그 폴더에는 `index.html`, `js`, `css`, `plugins`가 있어야 한다.

```powershell
$env:MOBIUS_HOST = "192.168.54.183"
$env:MOBIUS_PORT = "7579"
python freeboard_bridge.py --freeboard-dir freeboard
```

수업 폴더를 쓴다면 마지막 줄을 다음처럼 바꾼다. 경로는 실제 위치로 바꾼다.

```powershell
python freeboard_bridge.py --freeboard-dir "C:\수업자료\freeboard-master"
```

브라우저에서 <http://127.0.0.1:8089/>를 열고 **Freeboard 열기**를 누른다.
자동 설정 로드가 안 되면 **Load Freeboard**에서 `freeboard_dashboard.json`을 불러온다.
이 안내대로 Freeboard를 브리지와 같은 서버에서 열어야 `/api/dashboard` 주소가 연결된다.
Freeboard HTML 파일을 탐색기에서 직접 더블클릭하거나 다른 포트의 Freeboard에 설정을 불러오는 방식은 사용하지 않는다.

## 핵심 값

| 패널 | 표시 값 |
| --- | --- |
| 알콜 모의검사 | `mission` 결과, `elapsed_ms` 검사 소요 시간, `iris_range` 홍채 중심 변동폭, 차량 시동 상태 |
| 졸음 | `ear` 눈 종횡비, `eyes_closed_ms` 연속 눈 감김 시간, `drowsy` 경고 판정, 차량 상태 |
| 보행자 | `road_occupied` 차도 점유, `pedestrian_distance_blocks` 차량 앞부분과 보행자의 진행 방향 거리, `speed_ratio × 100` 속도 비율, AEB, 고개 각도, 영상 거리 구간 |
| 연결 | Mobius 조회 상태, 현재 모드·요청 ID, 각 모드의 마지막 측정·제어 시각 |

알콜은 실제 알코올 농도 측정이 아니라 시선·손동작 모의검사다.
EAR 기준은 0.20 미만, 졸음 경고 기준은 1.5초 연속 눈 감김이다.
보행자 블록 거리는 Minecraft 좌표 기준이며 영상의 실제 물리 거리 추정값이 아니다.
`null`은 0으로 꾸미지 않고 `—`로 표시한다. 데이터 상태가 지난 측정값이면 그 수치를 현재 상황으로 해석하지 않는다.
차량 상태와 속도는 같은 요청 ID의 최신 feedback이고, vision과 feedback은 서로 다른 주기로 들어온다.

## 저장과 다운로드

- 브리지는 시작 시 각 컨테이너의 최신 CIN을 읽고 이후 0.5초 간격으로 조회한다.
- 실행 중 포착한 control·vision·feedback을 중복 없이 `freeboard_data.sqlite3`에 저장한다.
- 새 모드로 바꿔도 이전 모드의 마지막 측정값은 남으며 프로그램을 다시 켜도 복구한다.
- 과거 Mobius의 전체 CIN 이력을 소급 수집하지 않으며, 조회 사이에 생성된 관측을 모두 보존하는 방식도 아니다.
- Freeboard는 1초마다 값을 갱신한다. 작은 추이 그래프는 브라우저가 열린 동안 갱신된 최근 값이며 전체 DB 이력 차트가 아니다.
- 시작 페이지의 **수집 기록 CSV 다운로드**로 저장된 행 전체를 내보낸다. 원본 JSON·요청 ID·수집 시각을 포함한다.
- 수집을 계속하려면 이 터미널을 켜 두어야 한다. `Ctrl+C`로 종료한다.
- 브리지는 노트북 내부의 `127.0.0.1`에만 제공한다. 라즈베리파이에서 8089로 접속할 필요가 없다.

## 확인 및 문제 해결

1. <http://127.0.0.1:8089/api/dashboard>에 JSON이 나오는지 확인한다.
2. Minecraft에서 모드를 선택하고 카메라로 검사한다. 해당 패널이 바뀌는지 확인한다.
3. 다른 모드로 전환하면 이전 패널은 지난 측정값으로 남는다.
4. Mobius 조회 실패이면 브리지 터미널의 환경변수와 Mobius 실행 상태를 확인한다.
5. 차도 거리·속도가 `—`이면 최신 차량 구독기를 실행했는지, 같은 요청 ID의 feedback이 도착하는지 확인한다.
6. 데이터 없음은 브리지 실행 이후 해당 모드의 관측을 아직 수집하지 않았다는 뜻이다.

기존 리소스브라우저(`resource_browser.py`, 8088)는 원본 oneM2M 리소스 확인용으로 계속 사용할 수 있다.

Freeboard 기본 JSON 데이터소스와 Text/Sparkline 위젯을 사용한다. 외부 thingproxy는 비활성화하며 직접 로컬 API에서 읽는다.
공식 소스: <https://github.com/Freeboard/freeboard>
