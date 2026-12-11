"""Lanceur : vrai serveur Streamlit, adresse locale, port occupe, instance unique, arret propre, anti-orphelin."""
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

import launcher
from config.watchdog import pid_alive

ROOT = Path(__file__).resolve().parents[1]
pytestmark = [pytest.mark.slow, pytest.mark.skipif(sys.platform.startswith("win"),
                                                   reason="signaux POSIX : le demarrage Windows est verifie par le job CI windows-smoke")]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def env(tmp_path):
    e = dict(os.environ, SYSON_HOME=str(tmp_path / "home"), PYTHONUNBUFFERED="1")
    e.pop("SYSON_PARENT_PID", None)
    return e


@pytest.fixture
def procs():
    started: list[subprocess.Popen] = []
    yield started
    for p in started:
        if p.poll() is None:
            try:
                os.killpg(os.getpgid(p.pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                p.kill()
    for p in started:
        p.wait(timeout=10)


def start(env, procs, *args, port=None):
    cmd = [sys.executable, str(ROOT / "launcher.py"), "--no-browser", *( ["--port", str(port)] if port else []), *args]
    p = subprocess.Popen(cmd, cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         start_new_session=True)
    procs.append(p)
    return p


def wait_state(env, timeout=60):
    path = Path(env["SYSON_HOME"]) / "run" / "instance.json"
    end = time.time() + timeout
    while time.time() < end:
        if path.exists():
            return json.loads(path.read_text())
        time.sleep(0.2)
    raise AssertionError("instance.json jamais cree")


def wait_gone(pid, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        if not pid_alive(pid):
            return True
        time.sleep(0.3)
    return False


# ------------------------------------------------------------------ fonctions pures
def test_find_port_skips_busy_ports_and_never_returns_a_used_one():
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        p = busy.getsockname()[1]
        assert launcher.port_in_use(p) and launcher.find_port(p) != p
    assert not launcher.port_in_use(free_port())


def test_command_is_local_only_headless_and_without_telemetry():
    cmd = launcher.build_command(ROOT / "app.py", 8777)
    assert cmd[cmd.index("--server.address") + 1] == "127.0.0.1" and "0.0.0.0" not in cmd
    assert cmd[cmd.index("--browser.gatherUsageStats") + 1] == "false"
    assert cmd[cmd.index("--server.headless") + 1] == "true"


def test_failure_messages_are_actionable():
    assert "run.bat" in launcher.explain_failure("ModuleNotFoundError: No module named 'pydantic'", 8501)
    assert "autre port" in launcher.explain_failure("Port 8501 is already in use", 8501)
    assert "journal" in launcher.explain_failure("???", 8501).lower()


def test_server_log_is_bounded(tmp_path):
    log = tmp_path / "streamlit.log"
    log.write_bytes(b"x" * 100)
    launcher.rotate_log(log, max_bytes=1000)
    assert log.exists() and not (tmp_path / "streamlit.log.1").exists()      # petit : conserve
    log.write_bytes(b"y" * 5000)
    launcher.rotate_log(log, max_bytes=1000)
    assert not log.exists() and (tmp_path / "streamlit.log.1").read_bytes() == b"y" * 5000
    log.write_bytes(b"z" * 5000)
    launcher.rotate_log(log, max_bytes=1000)                                   # un seul ancien journal conserve
    assert (tmp_path / "streamlit.log.1").read_bytes() == b"z" * 5000


def test_stale_state_is_cleaned(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    launcher.write_state(run, {"launcher_pid": 2**22 + 99, "port": free_port()})
    assert launcher.running_instance(run) is None and launcher.read_state(run) is None


# ------------------------------------------------------------------ vrai serveur
def test_start_serves_locally_only_and_stops_cleanly_on_sigterm(env, procs):
    port = free_port()
    p = start(env, procs, port=port)
    st = wait_state(env)
    assert st["port"] == port and st["url"] == f"http://127.0.0.1:{port}" and launcher.healthy(port)
    if sys.platform.startswith("linux"):                          # le port n'est ouvert que sur la boucle locale
        listening = [line.split()[1] for line in Path("/proc/net/tcp").read_text().splitlines()[1:]
                     if line.split()[3] == "0A" and line.split()[1].endswith(f":{port:04X}")]
        assert listening == ["0100007F:" + f"{port:04X}"], listening
    p.send_signal(signal.SIGTERM)
    assert p.wait(timeout=20) == 0
    assert wait_gone(st["server_pid"]) and not launcher.port_in_use(port)
    assert not (Path(env["SYSON_HOME"]) / "run" / "instance.json").exists()


def test_second_launch_reuses_the_running_instance(env, procs):
    port = free_port()
    first = start(env, procs, port=port)
    st = wait_state(env)
    second = start(env, procs, port=free_port())
    out, _ = second.communicate(timeout=30)
    assert second.returncode == 0 and "deja ouvert" in out and str(port) in out
    assert launcher.read_state(Path(env["SYSON_HOME"]) / "run")["server_pid"] == st["server_pid"]
    first.send_signal(signal.SIGTERM)
    first.wait(timeout=20)


def test_busy_preferred_port_is_never_taken_over(env, procs):
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        taken = busy.getsockname()[1]
        p = start(env, procs, port=taken)
        st = wait_state(env)
        assert st["port"] != taken and launcher.healthy(st["port"])
        p.send_signal(signal.SIGTERM)
        out, _ = p.communicate(timeout=30)
    assert f"port {taken} est utilise" in out


def test_killing_the_launcher_does_not_leave_an_orphan_server(env, procs):
    p = start(env, procs, port=free_port())
    st = wait_state(env)
    os.kill(p.pid, signal.SIGKILL)                                # arret brutal : aucun nettoyage possible
    p.wait(timeout=10)
    assert wait_gone(st["server_pid"], timeout=20), "le serveur est reste orphelin"
    assert not launcher.port_in_use(st["port"])
    again = start(env, procs, port=free_port())                   # l'etat perime ne bloque pas le relancement
    end = time.time() + 60
    while time.time() < end and (launcher.read_state(Path(env["SYSON_HOME"]) / "run") or {}).get("launcher_pid") != again.pid:
        time.sleep(0.3)
    assert launcher.read_state(Path(env["SYSON_HOME"]) / "run")["launcher_pid"] == again.pid
    again.send_signal(signal.SIGTERM)
    again.wait(timeout=20)


def test_stop_and_status_commands(env, procs):
    port = free_port()
    start(env, procs, port=port)
    st = wait_state(env)
    status = subprocess.run([sys.executable, str(ROOT / "launcher.py"), "--status"], cwd=ROOT, env=env,
                            capture_output=True, text=True, timeout=30)
    assert status.returncode == 0 and st["url"] in status.stdout
    stop = subprocess.run([sys.executable, str(ROOT / "launcher.py"), "--stop"], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=40)
    assert stop.returncode == 0 and "arrete" in stop.stdout
    assert wait_gone(st["server_pid"]) and not launcher.port_in_use(port)
    again = subprocess.run([sys.executable, str(ROOT / "launcher.py"), "--status"], cwd=ROOT, env=env,
                           capture_output=True, text=True, timeout=30)
    assert again.returncode == 3 and "pas en cours" in again.stdout


def test_unusable_data_folder_stops_with_a_clear_message(tmp_path, env):
    blocked = tmp_path / "bloque"
    blocked.write_text("je suis un fichier, pas un dossier")
    env["SYSON_HOME"] = str(blocked)
    r = subprocess.run([sys.executable, str(ROOT / "launcher.py"), "--no-browser"], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 2 and "SYSON_HOME" in r.stdout and "Traceback" not in r.stdout + r.stderr
