# 하드웨어

로봇의 몸을 만드는 데 필요한 모든 것. 하고 싶은 일에 맞는 폴더를 연다.

| 폴더 | 내용 | 여는 프로그램 |
|---|---|---|
| [`printing_3d/`](printing_3d/) | **3D 프린팅**: 출력용 STL 26개, Bambu Studio 배치 파일 | Bambu Studio |
| [`design/`](design/) | **설계**: STEP(부품별, 전체 조립), 버전별 설계 원본 | Fusion |
| [`cnc_machining/`](cnc_machining/) | **CNC 가공**: 알루미늄 판 4종의 STEP, DXF, 도면 PDF | 업체에 그대로 보내기 |
| [`electronics/`](electronics/hat/) | 자작 보드(HAT) 계획 | — |
| [`assembly/`](assembly/) | 조립 가이드 PDF, 나사·배선 자료 | PDF 뷰어 |
| [`bom/`](bom/) | 부품 목록, 가격, 구매 링크 | Excel |
| [`docs/`](docs/) | 계획, 하드웨어 메모, 설계 기록 | — |

지금 만드는 것은 **다이나믹셀 v1.1** 이다. `printing_3d`, `cnc_machining`, `design/step_files` 는 모두 이 버전이다.

## 만드는 순서

1. [`bom/BOM.xlsx`](bom/BOM.xlsx) 에서 부품을 산다.
2. [`printing_3d/`](printing_3d/) 의 부품을 출력하고, [`cnc_machining/`](cnc_machining/) 의 판을 주문한다.
3. [조립 가이드 PDF](assembly/Microduck_Assembly_Guide.pdf) 를 보고 조립한다.
