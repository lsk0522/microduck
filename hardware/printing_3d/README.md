# 3D 프린팅 (다이나믹셀 v1.1)

| 폴더 | 내용 |
|---|---|
| [`stl/`](stl/) | 출력용 STL 26개. 이미 출력 방향으로 놓여 있다 |
| [`bambu_studio/`](bambu_studio/) | 재질과 부위별로 플레이트 7개에 배치한 `.3mf` (P1S, 0.4 노즐) |

바로 출력하려면 `bambu_studio/microduck_plates_by_part.3mf` 를 연다. 부품을 하나씩 뽑을 때는 `stl/` 의 파일을 Bambu Studio에 끌어다 놓는다.

## 수량과 재질

- **2개씩:** `leg`, `hip_l`, `yaw2roll`. 나머지는 1개씩. 모두 29개.
- **재질:**

| 부품 | 재질 |
|---|---|
| `sole_left`, `sole_right` | TPU 95A |
| `face_part`, `soft_mouth_top` | PETG |
| 커버 4개 (`top_head_shell`, `bottom_head_shell`, `left_shell`, `right_shell`) | 흰색 PLA (배치 파일 기준. 설계 권장은 ABS 또는 PETG) |
| 나머지 | ABS 또는 PETG |

- 서포트, 브림, 온도: [`v1.1/README.md`](../design/dynamixel/v1.1/README.md)

**머리만 먼저 만들 때 (9개):** `bottom_head_shell`, `top_head_shell`, `motor_support`, `face_part`, `jaw`, `noenoeil`, `m12_lens_holder`, `jaw_soft`, `soft_mouth_top`

`stl/` 은 `tools/design/print_dfam.py` 가 만든다. 형상을 바꾸려면 설계([`../design/`](../design/))를 고친다.
