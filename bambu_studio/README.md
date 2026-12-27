# Bambu Studio 배치 파일

Bambu Lab P1S (0.4 노즐) 기준. 출력 부품 29개를 재질과 부위별로 나눠 놓은 프로젝트 파일이다.

| 파일 | 내용 |
|---|---|
| `microduck_plates_by_part.3mf` | **출력할 때 여는 파일.** 플레이트 7개로 정리함 |
| `original_before_arrange.3mf` | 정리하기 전 배치 (비교용) |

| 플레이트 | 부품 | 개수 |
|---|---|---|
| 커버_PLA | `top_head_shell`, `bottom_head_shell`, `left_shell`, `right_shell` | 4 |
| 머리_ABS | `jaw`, `jaw_soft`, `motor_support`, `m12_lens_holder`, `noenoeil` | 5 |
| 머리_PETG | `face_part`, `soft_mouth_top` | 2 |
| 목_ABS | `neck_pitch`, `yaw_roll_motion` | 2 |
| 몸통_ABS | `power_support`, `banana_pcb_locker` | 2 |
| 다리_ABS | `leg` x2, `hip_l` x2, `yaw2roll` x2, `ankle`·`foot`·`upper_leg` 좌우 | 12 |
| 발바닥_TPU | `sole_left`, `sole_right` | 2 |

- 셸 4개와 `motor_support`, `power_support` 는 서포트를 줄이려고 `ready_to_use/print_stl` 과 다른 방향으로 놓았다.
- 벽 2줄, 채움 15 % 는 Bambu Studio 기본값이다. 설계 권장값은 벽 4줄, 채움 40 % ([`v1.1/README.md`](../cad/redesign/dynamixel/v1.1/README.md)).
- 부품 형상은 Pollen Robotics 원본의 수정본이라 CC BY-NC-SA 4.0 을 따른다.
