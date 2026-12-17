# 머리 먼저 완성 — 마일스톤 M1 (2026-12-17)

목표: 몸통·다리보다 **머리를 먼저** 실물로 완성한다. 참고 영상처럼 머리 안에 보드·HAT·카메라·스피커가 들어가고,
부리가 움직이고, 소리를 내고, 카메라와 ToF가 보이는 상태까지.

- 트랙 A(다이나믹셀, 원본 크기), 출력물은 v1.1 출력판 (`cad/redesign/dynamixel/v1.1/`).
- 원본 런타임의 머리 쪽 사양은 `pollen-robotics/microduck`의 `deploy/audio/*.dts`, `scripts/setup-board.sh`, `docs/design/architecture.md`에서 확인했다 (아래 3절).

## 1. 완료 기준

| | 확인할 것 | 방법 |
|---|---|---|
| M1-1 | 머리 외형 조립 (아래 셸·모터 지지대·얼굴·윗셸·부리) | 조립 가이드 13–16단계 |
| M1-2 | 보드 부팅, Wi-Fi SSH | Armbian (Radxa Zero 3W) |
| M1-3 | 카메라 영상 | IMX219, overlay `radxa-zero3-rpi-camera-v2` |
| M1-4 | 스피커 소리, 마이크 녹음 | `aplay` / `arecord -D plughw:aic3104` (HAT 코덱) |
| M1-5 | ToF 8×8 깊이 | VL53L8CX, I²C3 |
| M1-6 | 부리(34) 열고 닫기, 머리 롤(33) | `docs/assembly/tools/dxl_zero.py` |
| M1+ (선택) | 목에 달아 고개 돌리기·끄덕이기 (32 요, 31 머리 피치, 30 목 피치) | 조립 가이드 9·11·12단계, 받침대에 고정 |

M1+까지 하면 머리·목이 원본처럼 움직이는 데모가 된다. 다리·몸통 없이도 된다.

## 2. 머리에 들어가는 것

### 2.1 출력물 (v1.1)

| 부품 | 재질 | 부피 cm³ | 비고 |
|---|---|---|---|
| bottom_head_shell | ABS/PETG | 23.8 | 서포트 안쪽에만 (4.6절) |
| top_head_shell | ABS/PETG | 29.9 | 〃 |
| motor_support | ABS/PETG | 7.5 | |
| face_part | ABS/PETG | 5.8 | 보드 고정 |
| jaw | ABS/PETG | 9.4 | 부리 서보 혼에 고정 |
| noenoeil (눈 링) | ABS/PETG | 4.3 | |
| m12_lens_holder | ABS/PETG | 1.1 | |
| jaw_soft | TPU 95A | 18.6 | |
| soft_mouth_top | PETG 또는 TPU | 2.7 | |
| (M1+) yaw_roll_motion, neck_pitch | ABS/PETG | 4.6 + 4.1 | |
| (M1+) 목 옆판 ×2 | 알루미늄 2 mm | — | 판재 가공 (출력 대체 가능) |

경질 합 약 82 cm³ (M1+ 91 cm³), 연질 21 cm³. **먼저 공차 쿠폰 → bottom_head_shell 1개 시험 출력** (4.6절 남은 일).

### 2.2 구매품

이미 주문한 오리지널 구매 목록에서 머리에 쓰는 것만 먼저 꺼낸다. 금액은 BOM 기준 단가 (배송비 별도).

| 품목 | 수량 | 금액 | 비고 |
|---|---|---|---|
| XL330-M288-T | 2 (M1+ 5) | 52,800 (132,000) | 33 머리 롤, 34 부리 (+32·31·30) |
| U2D2 + U2D2 Power Hub | 1 + 1 | 58,080 | HAT 전 벤치용 서보 인터페이스·전원 |
| Radxa Zero 3W + 방열판 | 1 | 31,000 | eMMC 없는 모델이면 microSD |
| IMX219 카메라 + M12 렌즈, CSI 22↔15핀 | 1 | 17,000 | |
| Pololu VL53L8CX #3419 | 1 | 34,930 | 원본과 같은 ToF |
| 스피커 35×25 mm 8 Ω 1 W | 1 | 1,500 | |
| 마이크 | 1 | 2,000 | ⚠ **아날로그 출력** MEMS·일렉트릿 (코덱 Mic3R 입력). I²S 마이크(INMP441 등)는 코덱에 못 붙는다 |
| HAT 부품: TLV320AIC3104, 12 MHz 발진기, 스피커 앰프, 반이중 회로, 5 V 강압, JST EH 3핀 | 1식 | 약 21,000 | 3.2절. 12 MHz 발진기·앰프는 BOM에 없음 → 추가 필요 |
| 10×15×3 베어링 | 1 | 1,000 | 머리 안 (M1+ 16×22×4 ×3 추가) |
| 나사 | | 볼트 키트 | 아래 2.3 |

머리(M1) 약 **₩22만**, 머리+목(M1+) 약 **₩31만**. 대부분 이미 구매 목록에 있는 품목이다.

### 2.3 나사 (조립 가이드 계산값)

| 단계 | 체결 | 나사 |
|---|---|---|
| 13 머리 프레임 | motor_support ↔ 아래 셸 | M2.5×6 ×4 |
| 14 얼굴·전자부 | 보드 → 얼굴판 (머리에 달기 전에) | M2.5×6 ×4 |
| 15 윗셸 | 윗셸 ↔ 아래 셸 (부리보다 먼저) | M2.5×6 ×3 |
| 16 부리 | jaw → 부리 서보 혼 | M2×8 ×4 (서보 동봉) |
| M1+ 9·11·12 | 목판·요·롤·피치 혼 | M2×6 ×24, M2×8 ×4 (서보 동봉) |

별도 구매는 M2.5×6 ×11뿐 (나머지는 XL330 동봉 탭볼트).

## 3. 원본 머리 전자부 사양 (Radxa Zero 3W, `zero3`)

### 3.1 원본 HAT가 하는 일

| 기능 | 원본 | 근거 |
|---|---|---|
| I²C 버스 | 헤더 3·5번 핀 = I²C3 (M0 핀맵), 400 kHz, 풀업 10 kΩ 한 쌍 | `deploy/audio/i2c3-pihat.dts` |
| 오디오 코덱 | TLV320AIC3104, I²C 주소 0x18, I²S3, MCLK 12 MHz 고정 발진기 | `aic3104-i2c3.dts` |
| 스피커 | 코덱 라인 출력(LEFT_LOP/RIGHT_LOP) → 스피커 앰프 | `aic3104-init.sh` |
| 마이크 | 보드 위 마이크 → 코덱 Mic3R (오른쪽 PGA) | `aic3104-init.sh` |
| ToF | VL53L8CX, HAT의 Stemma/Qwiic 커넥터(J5)로 같은 I²C3 | `i2c3-pihat.dts`, `architecture.md` |
| 머리 IMU | BMI088 (0x19/0x68) — 원본도 꺼 둠 | `i2c3-pihat.dts` "dormant" |
| 서보 버스 | UART2 (M0, `/dev/ttyS2`), 1 Mbps | `setup-board.sh` (`uart2-m0`) |
| 전원 | 배터리 → HAT → 5 V | `i2c3-pihat.dts` 주석 |
| 얼굴 LED | Zero 3W 보드에는 없음 (런타임이 알아서 건너뜀) | `architecture.md` 3.2 |

### 3.2 우리 HAT v1 (자작, 65×30 mm) — 머리 마일스톤의 핵심

- **코덱 TLV320AIC3104 (QFN)** 은 손납땜이 어렵다 → **JLCPCB 조립(PCBA)** 으로 주문. 리드타임 약 2주라 **가장 먼저 설계 시작**.
- I²C3: 헤더 3(SDA)·5(SCL), 10 kΩ 풀업. Qwiic 4핀 커넥터 1개(ToF용).
- I²S3 + 12 MHz 발진기 → 코덱 MCLK. 코덱 LOP → 소형 D급 앰프(예: PAM8302A) → 스피커 2핀.
- 마이크: 아날로그 MEMS (예: ICS-40180급) 또는 일렉트릿 → Mic3R.
- 서보 버스: JST EH 3핀 ×2, UART2 TX/RX.
  ⚠ **원본 런타임은 방향(DIR) 핀을 제어하지 않는다** (`duck-control`에 GPIO·RS485 설정 없음, 에코 처리도 없음).
  → 기존 계획(SN74LVC2G241 + 방향 GPIO)을 그대로 쓰면 안 된다. **에코 없는 자동 방향 회로**이거나 커널 RS485(RTS) 설정이 필요하다.
  회로를 정하기 전에 브레드보드로 XL330 1개와 시험 (3.3절 H3).
- 전원: 몸통에서 버스 케이블로 올라온 2S → 5 V 3 A 강압 → 헤더 5 V. 머리 단독 벤치에선 USB-C 5 V로 보드만 켜도 된다.
- BMI088은 넣지 않는다 (원본도 안 씀).

### 3.3 벤치 순서 (HAT 없이 먼저)

| 단계 | 할 일 | 필요한 것 |
|---|---|---|
| H1 보드 | Armbian(Debian 13) → SSH → `serial-getty@ttyS2` 마스크 | Radxa, USB-C 5 V |
| H2 카메라 | overlay `radxa-zero3-rpi-camera-v2` (`setup-board.sh`의 `configure_camera`) → 프레임 캡처 | IMX219 + CSI 케이블 |
| H3 서보 | U2D2로 33·34 설정·원점(`dxl_zero.py setup/zero`), 부리 −5°↔+30° 움직이기. 같은 서보로 UART2 반이중 회로 시험 | U2D2 + PHB, 5 V |
| H4 ToF | overlay `i2c3-pihat` → `i2cdetect -y 3`에 ToF(0x29) → 8×8 프레임 | VL53L8CX를 헤더 3·5번 + 3.3 V·GND |
| H5 HAT | HAT v1 도착 → overlay `aic3104-i2c3` → `i2cdetect`에 0x18 → `aplay`·`arecord` | HAT v1 |
| H6 조립 | 가이드 13→14→15→16 (M1+는 11·12·9 먼저) | 출력물 |
| H7 데모 | 부리 열기 + 소리 + 카메라 + ToF 한 번에 | 데모 스크립트 (아래) |

## 4. 소프트웨어 — 원본 데몬을 머리만으로 돌릴 때의 제약

- `robotd`는 15개 서보가 다 응답해야 버스 점검을 통과한다 → **머리만으로는 원본 `robotd`가 안 뜬다.**
- `mediad`(카메라·마이크)는 `robotd`에 의존한다. `tofd`는 독립.
- 그래서 M1 데모는 **자체 스크립트**로 한다: `dxl_zero.py`(서보), `aplay`/`arecord`(오디오), GStreamer/V4L2(카메라), `tofd` 단독 실행 또는 VL53L8CX 라이브러리(ToF).
  → 머리 데모 스크립트 `tools/head_demo.py`를 따로 만든다 (빌드 대화).
- 몸통·다리가 붙으면 원본 `robotd`·`mediad`·`tofd`를 그대로 쓴다 (`/etc/robot/robotd.toml`, `[audio] device = "plughw:aic3104"`).

## 5. 할 일과 담당

| 담당 | 할 일 | 막히는 것 |
|---|---|---|
| 설계 대화 | 공차 쿠폰 → bottom_head_shell 시험 출력 → 머리 출력물 9종 (M1+ 2종) | 쿠폰 결과 |
| 계획 대화 | HAT v1 회로 사양 확정 (반이중 방식, 마이크·앰프·발진기 품번), BOM에 12 MHz 발진기·앰프 추가, 마이크 검색어를 아날로그로 | 반이중 시험 결과 |
| 계획/설계 | HAT v1 KiCad → JLCPCB PCBA 주문 | 회로 사양 |
| 빌드 대화 | H1–H4 벤치 (서보·카메라·ToF), 반이중 회로 브레드보드 시험, `head_demo.py` | 부품 도착 |
| 함께 | H5–H7 조립·데모 → `docs/build-log.md`에 사진·결과 | HAT 도착 |

가장 오래 걸리는 것은 **HAT v1 (설계 + PCBA 약 2주)**. 그동안 출력과 H1–H4 벤치를 같이 진행한다.
