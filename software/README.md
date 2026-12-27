# 소프트웨어

로봇 안에서 돌아가거나 로봇을 학습시키는 것.

| 폴더 | 내용 | 상태 |
|---|---|---|
| [`firmware/imu_to_dxl/`](firmware/imu_to_dxl/) | IMU 브리지 보드 펌웨어 사양 | 사양만 정리, 코드 없음 |
| [`training/`](training/) | 걷기 학습 명령, 실험 기록 | 실험 전 |

로봇 본체 런타임은 이 저장소에 없고 Pollen의 [`pollen-robotics/microduck`](https://github.com/pollen-robotics/microduck) 를 쓴다.
PC에서 모터와 설정값을 다루는 프로그램은 [`../tools/manager/`](../tools/manager/) 에 있다.
