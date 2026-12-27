# 1.5배 기준 치수 (일반 서보 버전)

계획: [`../../docs/plan-hobby-servo.md`](../../docs/plan-hobby-servo.md) · 작업 방법: [`../FUSION_REDESIGN.md`](../FUSION_REDESIGN.md)

| 파일 | 내용 |
|---|---|
| `joint_frames.*` | 관절 위치·축·링크 길이, 원본의 1.5배 |
| `fusion_params.csv` | Fusion 매개변수용 치수 |

설계 결과는 [`../hobby_servo/`](../hobby_servo/) 와 [`../mg996r/`](../mg996r/) 에 있다.

재생성: `python tools/design/extract_joint_frames.py --scale 1.5 --out hardware/design/reference_1.5x`
