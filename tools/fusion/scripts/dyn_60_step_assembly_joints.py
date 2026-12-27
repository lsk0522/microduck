"""v1.1 어셈블리 STEP(make_assembly_step.py) 을 Fusion 에 가져온 뒤 실행: 관절 14개(as-built 회전) + 고정.
- 문서는 parametric 이어야 함 (direct 면 먼저 바꿈). 몸체 = 'body_<MJCF 바디>' 컴포넌트, 부품은 몸체에 Ground to Parent.
- 관절 축·원점·+방향·범위 = MJCF (manifest.json). 2026-12-21 확인: 20° 돌렸을 때 기대 변환과 오차 0.
"""
import adsk.core, adsk.fusion, math
J = [{"child": "yaw2roll", "parent": "trunk_base", "name": "left_hip_yaw", "anchor": [6.0, 17.5, -5.0], "axis": [0.0, 0.0, -1.0], "rng": [-25.0, 30.0]}, {"child": "hip_l", "parent": "yaw2roll", "name": "left_hip_roll", "anchor": [22.5, 17.5, -17.5], "axis": [1.0, 0.0, 0.0], "rng": [-22.0, 22.0]}, {"child": "upper_leg_left", "parent": "hip_l", "name": "left_hip_pitch", "anchor": [4.0, 42.5, -17.5], "axis": [-0.0, 1.0, 0.0], "rng": [-90.0, 90.0]}, {"child": "leg", "parent": "upper_leg_left", "name": "left_knee", "anchor": [-31.7771, 38.5, -39.5], "axis": [0.0, -1.0, -0.0], "rng": [-90.0, 90.0]}, {"child": "ankle_left", "parent": "leg", "name": "left_ankle", "anchor": [-31.7771, 64.5, -81.5], "axis": [-0.0, 1.0, 0.0], "rng": [-90.0, 90.0]}, {"child": "neck", "parent": "trunk_base", "name": "neck_pitch", "anchor": [26.0, 14.5, 32.4215], "axis": [0.0, -1.0, 0.0], "rng": [-90.0, 60.0]}, {"child": "neck_pitch", "parent": "neck", "name": "head_pitch", "anchor": [26.0, 14.5, 82.4215], "axis": [0.0, 1.0, 0.0], "rng": [-90.0, 90.0]}, {"child": "yaw_roll_motion", "parent": "neck_pitch", "name": "head_yaw", "anchor": [26.0, 0.0, 101.1146], "axis": [0.0, 0.0, 1.0], "rng": [-170.0, 170.0]}, {"child": "jaw_soft", "parent": "yaw_roll_motion", "name": "head_roll", "anchor": [8.1, 0.0, 115.6146], "axis": [-1.0, 0.0, 0.0], "rng": [-25.0, 25.0]}, {"child": "bearing_roll", "parent": "trunk_base", "name": "right_hip_yaw", "anchor": [6.0, -17.5, -5.0], "axis": [0.0, 0.0, -1.0], "rng": [-30.0, 25.0]}, {"child": "hip_l_2", "parent": "bearing_roll", "name": "right_hip_roll", "anchor": [22.5, -17.5, -17.5], "axis": [1.0, 0.0, 0.0], "rng": [-22.0, 22.0]}, {"child": "upper_leg_right", "parent": "hip_l_2", "name": "right_hip_pitch", "anchor": [4.0, -42.5, -17.5], "axis": [-0.0, -1.0, 0.0], "rng": [-90.0, 90.0]}, {"child": "leg_2", "parent": "upper_leg_right", "name": "right_knee", "anchor": [-31.7771, -38.5, -39.5], "axis": [0.0, 1.0, -0.0], "rng": [-90.0, 90.0]}, {"child": "ankle_right", "parent": "leg_2", "name": "right_ankle", "anchor": [-31.7771, -64.5, -81.5], "axis": [-0.0, -1.0, 0.0], "rng": [-90.0, 90.0]}]

def run(_context: str):
    app = adsk.core.Application.get()
    des = adsk.fusion.Design.cast(app.activeProduct)
    if des.designType != adsk.fusion.DesignTypes.ParametricDesignType:
        des.designType = adsk.fusion.DesignTypes.ParametricDesignType   # 같은 실행에서 바꾸면 반영이 안 될 수 있음 → 바꾼 뒤 한 번 더 실행
        print('parametric 으로 바꿈 — 스크립트를 한 번 더 실행'); return
    root = des.rootComponent
    top = root.occurrences.item(0)
    B = {o.component.name[5:]: o for o in top.childOccurrences if o.component.name.startswith('body_')}
    top.isGrounded = True
    B['trunk_base'].isGrounded = True
    ng = 0
    for b in B.values():
        for o in b.childOccurrences:
            o.isGroundToParent = True; ng += 1
    made = []
    for j in J:
        if top.component.asBuiltJoints.itemByName(j['name']):
            continue
        child, parent = B[j['child']], B[j['parent']]
        cc = child.component
        sk = cc.sketches.add(cc.xYConstructionPlane); sk.name = 'joint_' + j['name']
        a, d = j['anchor'], j['axis']
        p0 = adsk.core.Point3D.create((a[0] - 8 * d[0]) * 0.1, (a[1] - 8 * d[1]) * 0.1, (a[2] - 8 * d[2]) * 0.1)
        p1 = adsk.core.Point3D.create((a[0] + 8 * d[0]) * 0.1, (a[1] + 8 * d[1]) * 0.1, (a[2] + 8 * d[2]) * 0.1)
        W = child.transform2.copy(); W.invert()
        S = sk.transform.copy(); S.invert()
        for p in (p0, p1):
            p.transformBy(W); p.transformBy(S)
        ln = sk.sketchCurves.sketchLines.addByTwoPoints(p0, p1)
        sk.isVisible = False
        jg = adsk.fusion.JointGeometry.createByCurve(ln.createForAssemblyContext(child), adsk.fusion.JointKeyPointTypes.MiddleKeyPoint)
        ji = root.asBuiltJoints.createInput(child, parent, jg)
        ji.setAsRevoluteJointMotion(adsk.fusion.JointDirections.ZAxisJointDirection)
        jt = root.asBuiltJoints.add(ji); jt.name = j['name']
        lim = jt.jointMotion.rotationLimits
        lim.isMinimumValueEnabled = True; lim.minimumValue = math.radians(j['rng'][0])
        lim.isMaximumValueEnabled = True; lim.maximumValue = math.radians(j['rng'][1])
        lim.isRestValueEnabled = True; lim.restValue = 0.0
        made.append(j['name'])
    print('ground-to-parent', ng, 'joints', len(made), made)
