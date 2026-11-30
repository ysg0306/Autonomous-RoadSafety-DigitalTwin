# 수업 nCube-Thyme 원본과의 대응

사용자가 제공한 `nCube-Thyme-Nodejs-2.3.3 (1).zip`의 `conf.js`, `thyme.js`, `thyme_tas.js`를 직접 대조했다. 프로젝트 conf.js는 이 설정 구조를 기반으로 교통안전용 AE·컨테이너를 구성한다. 원본 저작권 고지는 conf.js에 보존했다.

| 원본 설정 | 프로젝트 적용 |
| --- | --- |
| conf.useprotocol / sim / usesecure | HTTP·시뮬레이션 비활성·기존 비보안 연결 유지 |
| cse.host / port / name / id / mqttport / wsport | 같은 필드 구조 유지, 기존 환경변수 적용 |
| ae.name / id / parent / appid / port / bodytype / tasport | 같은 AE 설정 구조, 프로젝트 AE RoadSafetyTwin 사용 |
| cnt: tvoc·co2·temp | 프로젝트의 control·vision·feedback으로 변경 |
| sub: co2용 sub-ctrl | 센서 구독은 사용하지 않음. 차량 Python 구독기가 vision의 구독을 생성·관리 |
| acp.parent / name / id | 같은 구조 유지 |
| module.exports = conf | 동일한 설정 객체 계약을 내보냄 |

추가된 tas 연결 옵션은 기존 프로젝트 값을 유지했다. 이번 대조에서는 현재 Mobius·MQTT 주소와 포트, AE·Origin, RaspberryJuice·카메라 설정을 변경하지 않았다. ZIP 전체를 라즈베리파이의 기존 폴더에 덮어쓰지 않는다.

라즈베리파이에 적용할 때는 현재 프로젝트 conf.js를 수업 nCube-Thyme 폴더의 conf.js로 복사하고 기존 서버 환경변수가 설정된 터미널에서 nCube를 재시작한다. 카메라 Python 프로그램은 별도 터미널에서 같은 Mobius 주소를 지정해 실행한다. 이번 변경은 출처 고지 추가이므로 현재 정상 동작 중이라면 즉시 교체할 필요는 없다.

검증: 변경 전후의 내보낸 설정 객체를 비교하되 매 실행마다 달라지는 MQTT clientId만 제외했다. 또한 원본 thyme가 요구하는 설정 필드와 세 컨테이너 경로를 확인했다. 실제 라즈베리파이에서 이 ZIP 버전을 새로 실행하는 통합 검증은 별도다.

수업 facial recognition.py 원본 대조는 아직 남아 있다. 이번 확인은 nCube 설정과 Minecraft Section 5 코드의 확인을 대신 확대 해석하지 않는다.


## 라즈베리파이 인식 코드의 수업 근거 추가 확인

사용자가 지목한 03번 강의 PDF를 이미지로 확인했다. 자료에 인쇄된 106~107쪽(PDF 107~108쪽)에 facial_recognition.py의 카메라·분석·전송 코드가 있고, 자료 110쪽(PDF 111쪽)에 컨테이너 이름을 facial_recognition으로 지정한 예가 있다.

- 수업: OpenCV VideoCapture/read/flip, Keras my_model.h5와 Haar 얼굴 검출, 감정 라벨, putText/imshow/waitKey, send_cin.
- 현재: OpenCV 영상 입력·프리뷰 흐름, MediaPipe Face/Hand/Pose, 미션·EAR·차도 점유 측정, vision JSON 저장.
- 전송 차이: 수업 send_cin은 TCP 127.0.0.1:3105에 ctname/con JSON과 <EOF>를 보내 nCube TAS를 통한다. 현재 Publisher는 oneM2M HTTP로 Mobius에 직접 CIN을 저장한다. nCube는 AE·컨테이너 구성을 담당한다.
- 원본 파일 자체를 확보한 것은 아니지만 수업 슬라이드에 있는 코드를 확인했다. 카메라 입력→AI 분석→결과 표시·IoT 저장 구조를 바탕으로 MediaPipe로 재구성했으며, 전송 경로도 변경했다는 범위로 설명한다. 원본 소켓 전송을 그대로 재사용했다고 쓰지 않는다.


## 원본과 동일한 설정 작성 형식

conf.js를 수업 원본처럼 var conf/cse/ae/cnt_arr/sub_arr/acp 선언, build cse·ae·cnt·sub·acp, conf 속성 할당, module.exports = conf 순서로 정리했다. 컨테이너도 원본의 count 인덱스 방식으로 작성했다. 원본의 센서명·불필요한 예시 구독·사용하지 않는 ip 모듈은 가져오지 않았고, 차량 구독기가 담당하는 vision 구독은 중복 생성하지 않는다. 기존 TAS 호환 설정과 환경변수는 유지한다. Node 문법 검사와 기본·서버 IP·전체 사용자 지정 환경 3종에서 수정 전후 export 값 일치를 확인했다. 실제 라즈베리파이의 파일은 별도로 교체한 후 nCube를 재시작해야 한다.
