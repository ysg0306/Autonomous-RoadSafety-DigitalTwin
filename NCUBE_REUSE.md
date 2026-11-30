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
