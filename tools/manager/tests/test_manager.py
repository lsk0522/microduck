"""가상 모터로 메뉴 전체를 돌려 본다. 실행: uv run --with pytest pytest tools/manager/tests"""
import builtins
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import debug  # noqa: E402
import robot  # noqa: E402
import servo  # noqa: E402
import settings  # noqa: E402
import ui  # noqa: E402
from bus import BAUD, Bus, BusError, SimPort, SimServo  # noqa: E402


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    """설정과 기록을 임시 폴더로 돌려서 실제 파일을 건드리지 않는다."""
    monkeypatch.setattr(ui, "LOGS", tmp_path / "logs")
    monkeypatch.setattr(servo, "SETTINGS", tmp_path / "settings/servo_settings.json")
    monkeypatch.setattr(settings, "FILE", tmp_path / "settings/robotd.toml")
    monkeypatch.setattr(settings.load, "__defaults__", (tmp_path / "settings/robotd.toml",))
    monkeypatch.setattr(settings.save, "__defaults__", (tmp_path / "settings/robotd.toml",))
    monkeypatch.setattr(servo.time, "sleep", lambda _s: None)
    (tmp_path / "logs").mkdir()


@pytest.fixture
def keys(monkeypatch):
    """키보드 대신 답을 차례로 넣는다. 다 쓰면 입력이 끝난 것으로 본다."""
    def give(*answers):
        q = list(answers)

        def fake(prompt=""):
            if not q:
                raise EOFError
            return q.pop(0)
        monkeypatch.setattr(builtins, "input", fake)
        return q
    return give


def session(*servos):
    s = servo.Session()
    s.sim = SimPort(list(servos))
    return s


def ready(ident, model=1200):
    """이미 등록한 모터."""
    m = SimServo(ident, model, BAUD)
    for n, v in servo.standard(ident, model).items():
        m.set(n, v)
    return m


def test_register_new_mouth_motor(keys):
    m = SimServo(1, 1190)
    s = session(m)
    left = keys("y", "", "")               # 1개만 꽂음, 추천 번호(34), 다음 모터 없음
    servo.menu_register(s)
    assert left == []
    assert m.get("id") == 34 and m.get("baud_rate") == 3
    assert [m.get(n) for n in ("return_delay_time", "pwm_slope", "shutdown", "current_limit", "homing_offset",
                               "velocity_limit")] == [0, 255, 52, 1000, 0, 1620]


def test_register_knee_next_to_registered_motor(keys):
    a, b = ready(33), SimServo(1, 1200)
    s = session(a, b)
    keys("y", "33", "23", "")              # 33번은 이미 있어서 거절되고, 23번으로
    servo.menu_register(s)
    assert b.get("id") == 23 and b.get("homing_offset") == -512 and a.get("id") == 33


def test_nine_motors_get_the_planned_ids(keys):
    s = session()
    for model in [1190] * 3 + [1200] * 6:
        s.sim.servos.append(SimServo(1, model))
        keys("y", "", "")
        servo.menu_register(s)
    assert [m.get("id") for m in s.sim.servos] == [34, 41, 42, 33, 32, 31, 30, 20, 21]


def test_two_new_motors_are_refused(keys):
    a, b = SimServo(1, 1200), SimServo(1, 1200, 115200)
    keys("y", "")
    servo.menu_register(session(a, b))
    assert a.get("id") == b.get("id") == 1


def test_m077_in_m288_joint_needs_confirmation(keys):
    m = SimServo(1, 1190)
    keys("y", "33", "", "34", "")
    servo.menu_register(session(m))
    assert m.get("id") == 34


def test_too_high_voltage_stops_registration(keys):
    m = SimServo(1, 1200)
    m.set("present_voltage", 120)
    keys("y", "")
    servo.menu_register(session(m))
    assert m.get("id") == 1


def test_check_and_fix_with_custom_value(keys):
    m = ready(33)
    m.set("shutdown", 53)
    m.set("torque_enable", 1)              # 토크가 켜져 있으면 EEPROM은 잠겨 있다
    servo.save_settings({"all": {"current_limit": 900}, "33": {"temperature_limit": 65}})
    keys("y")
    servo.check_and_fix(session(m))
    assert (m.get("shutdown"), m.get("current_limit"), m.get("temperature_limit")) == (52, 900, 65)


def test_edit_setting_saves_and_reverts(keys):
    n = next(i for i, r in enumerate(servo.TUNABLE, 1) if r.name == "temperature_limit")
    keys("34", str(n), "99", str(n), "60", "")
    servo.edit_settings(servo.Session())
    assert servo.load_settings() == {"34": {"temperature_limit": 60}}
    keys("34", str(n), "r", "")
    servo.edit_settings(servo.Session())
    assert servo.load_settings() == {}


def test_zero_and_quit_turns_torque_off(keys):
    m = ready(33)
    s = session(m)
    keys("33", "y")
    servo.go_zero(s)
    assert m.get("present_position") == 2048 and m.get("torque_enable") == 1 and s.torque_on == {33}
    s.all_off()
    assert m.get("torque_enable") == 0


def test_zero_refuses_wrong_homing(keys):
    m = ready(23)
    m.set("homing_offset", 0)
    keys("23", "y")
    with pytest.raises(BusError, match="원점 보정"):
        servo.go_zero(session(m))
    assert m.get("torque_enable") == 0


def test_move_refuses_motor_in_error():
    m = ready(34, 1190)
    m.set("hardware_error_status", 0x20)
    s = session(m)
    s.need()
    with pytest.raises(BusError, match="과부하"):
        servo.move(s, {34: 10.0})


def test_jog_stays_in_joint_range_and_releases(keys):
    m = ready(34, 1190)
    keys("34", "90", "20", "")             # 90°는 부리 범위 밖이라 거절
    with pytest.raises(ui.Back):
        servo.jog(session(m))
    assert abs(servo.deg(m.get("present_position")) - 20) < 0.1 and m.get("torque_enable") == 0


def test_mouth(keys):
    m = ready(34, 1190)
    keys("2")
    servo.mouth(session(m))
    assert abs(servo.deg(m.get("present_position")) + 5) < 0.1 and m.get("torque_enable") == 0


def test_factory_reset(keys):
    m = ready(34, 1190)
    keys("34", "y")
    servo.factory_reset(session(m))
    assert m.get("id") == 1 and m.get("baud_rate") == 1


def test_diagnose_finds_every_problem(capsys):
    a, b, c = ready(33), ready(34, 1190), ready(32)
    a.set("hardware_error_status", 0x04)
    b.set("present_voltage", 42)
    c.set("current_limit", 1750)
    debug.diagnose(session(a, b, c))
    out = capsys.readouterr().out
    for text in ("과열", "33번: 걸린 곳", "34번으로 가는 케이블", "32번: '모터 설정값", "할 일"):
        assert text in out


def test_diagnose_without_motors(capsys):
    debug.diagnose(session())
    assert "5 V 전원" in capsys.readouterr().out


def test_clear_errors(keys):
    m = ready(33)
    m.set("hardware_error_status", 0x20)
    keys("y")
    debug.clear_errors(session(m))
    assert m.get("hardware_error_status") == 0


def test_lost_reply_is_retried():
    m = ready(33)
    s = session(m)
    b = s.need()
    s.sim.drop = 2
    assert b.read(33, "id") == 33


def test_report_has_no_home_folder(keys, tmp_path):
    keys()
    debug.report(session(ready(33)))
    text = next((tmp_path / "logs").glob("debug_report_*.txt")).read_text(encoding="utf-8-sig")
    assert "자동 진단" in text and str(Path.home()) + "/" not in text


# ── 본체 설정값 ──

def test_every_default_passes_its_own_rules():
    doc = settings.tomlkit.document()
    assert settings.problems(doc) == []
    for k, e in settings.KEYS.items():
        if e["default"] != "unset" and e["kind"] not in settings.LOCKED:
            settings.parse(e, e["default"].strip("[]"))
    assert sorted(settings.KEYS) == sorted(k for _, g in settings.GROUPS for k in settings.in_sections(g))


def test_edit_and_revert_setting(keys):
    keys("150", "40")                      # 150은 범위 밖
    settings.edit("audio.volume")
    assert settings.FILE.read_text(encoding="utf-8") == "[audio]\nvolume = 40\n"
    keys("100")                            # 기본값을 넣으면 파일에서 빠진다
    settings.edit("audio.volume")
    assert settings.FILE.read_text(encoding="utf-8").strip() == ""


def test_nested_setting_and_pair_rule(keys):
    keys("2.5")
    settings.edit("pad_axes.drive.vx.gain")
    assert settings.changed(settings.load()) == {"pad_axes.drive.vx.gain": 2.5}
    keys("0.9", "0.5")                     # 멈춤 확률(0.8)보다 커서 거절되고 0.5는 된다
    settings.edit("pickup.resume_threshold")
    assert settings.get(settings.load(), "pickup.resume_threshold") == 0.5


def test_typo_sized_value_needs_confirmation(keys):
    keys("260", "", "1.2")
    settings.edit("policy.standing_action_scale")
    assert settings.get(settings.load(), "policy.standing_action_scale") == 1.2


def test_push_keeps_what_only_the_robot_has(keys, monkeypatch):
    settings.save(settings.tomlkit.parse("[audio]\nvolume = 40\n"))
    theirs = settings.tomlkit.parse('# note\n[audio]\nvolume = 70\ngreet = false\n[[policy.skill]]\nname = "bow"\n')
    monkeypatch.setattr(robot, "read_remote", lambda: theirs)
    monkeypatch.setattr(robot, "need", lambda: "a@b")
    monkeypatch.setattr(ui, "ROOT", settings.FILE.parents[1])
    ran = []

    class Done:
        returncode = 0
    monkeypatch.setattr(robot.subprocess, "run", lambda args, **k: ran.append(args) or Done)
    keys("y", "")
    robot.push()
    sent = (settings.FILE.parent / "robotd_to_send.toml").read_text(encoding="utf-8")
    assert "volume = 40" in sent and "bow" in sent and "greet" not in sent and "# note" in sent
    assert [a[0] for a in ran] == ["scp", "ssh"]


# ── GitHub 업데이트 ──

@pytest.fixture
def clone(tmp_path, monkeypatch):
    import subprocess

    import pc

    def g(where, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=where, check=True,
                              capture_output=True, text=True).stdout
    up, here = tmp_path / "up", tmp_path / "here"
    up.mkdir()
    g(up, "init", "-q", "-b", "main")
    (up / "a.txt").write_text("1\n")
    g(up, "add", "."), g(up, "commit", "-qm", "one")
    g(tmp_path, "clone", "-q", str(up), str(here))
    (up / "a.txt").write_text("2\n")
    (up / "새파일.txt").write_text("github\n", encoding="utf-8")
    g(up, "add", "."), g(up, "commit", "-qm", "two")
    monkeypatch.setattr(ui, "ROOT", here)
    return pc, here


def test_update_restarts_menu(clone, keys):
    pc, here = clone
    keys("")
    with pytest.raises(SystemExit) as e:
        pc.update()
    assert e.value.code == pc.RESTART and (here / "a.txt").read_text() == "2\n"


def test_update_keeps_my_changed_files(clone, keys):
    pc, here = clone
    (here / "a.txt").write_text("mine\n")
    (here / "새파일.txt").write_text("mine too\n", encoding="utf-8")
    keys("")                               # 아니오: 아무것도 안 바뀐다
    pc.update()
    assert (here / "a.txt").read_text() == "mine\n"
    keys("y", "")
    with pytest.raises(SystemExit):
        pc.update()
    box = next((here / "local_archive").iterdir())
    assert (here / "a.txt").read_text() == "2\n" and (box / "a.txt").read_text() == "mine\n"
    assert (box / "새파일.txt").read_text(encoding="utf-8") == "mine too\n"
