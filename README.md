# MediaPipe 기반 마인크래프트 교통안전 디지털 트윈

라즈베리파이 USB 카메라·MediaPipe·Mobius/nCube·MQTT로 Minecraft 차량을 제어하고 Freeboard에서 핵심 값을 확인하는 수업용 프로젝트다.

- 알콜 모의검사: 4초 시선·손동작 미션과 가상 시동 제어
- 졸음: EAR 기반 경고 판정, 반복 비프음과 저속 주행
- 보행자: 차도 점유와 Minecraft 전방 거리별 100/70/30/0% 속도 제어, 점진 가속

보행자 미검출·판정 불가는 정상 주행하는 시연 정책이며 실제 안전 제어용이 아니다. 블록 거리는 Minecraft 좌표이며 카메라의 실거리 추정값이 아니다.

[실행 안내](RUN_GUIDE.md) · [Freeboard 안내](FREEBOARD_GUIDE.md) · [확정 명세](IMPLEMENTATION_SPEC.md)

[제출용 프로젝트 계획서 PDF](documents/project_plan_final.pdf) · [최종 검토](FINAL_REVIEW.md)

현재 자동 테스트 20개가 통과한다. 인식 정확도·평균 FPS·사고 예방 효과에 대한 정량 검증 결과는 없다.

```bash
python -m unittest discover -v
```
