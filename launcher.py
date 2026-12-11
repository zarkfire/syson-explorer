"""Lanceur de SysON Explorer : demarre le serveur Streamlit en local, ouvre le navigateur, arrete proprement.

  python launcher.py                # demarre (ou rouvre l'instance deja en cours) et ouvre le navigateur
  python launcher.py --no-browser   # sans ouvrir le navigateur
  python launcher.py --status       # etat de l'instance
  python launcher.py --stop         # arrete l'instance en cours

Garanties :
  * le serveur n'ecoute QUE sur 127.0.0.1 (jamais expose sur le reseau) ;
  * un port deja occupe n'est jamais ecrase : un autre port libre est choisi ;
  * une seule instance par utilisateur : relancer rouvre simplement le navigateur ;
  * pas de processus orphelin : arret sur Ctrl+C / fermeture de la fenetre / SIGTERM, et le serveur s'arrete seul
    si le lanceur est tue (voir config/watchdog.py). La fermeture du navigateur n'arrete PAS le serveur.
Bibliotheque standard uniquement, hormis config.* (meme dossier).
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from datetime import datetime, timezone
from pathlib import Path

PROGRAM = Path(__file__).resolve().parent
sys.path.insert(0, str(PROGRAM))

from config.paths import StorageLocationError, prepare_runtime, startup_notes  # noqa: E402
from config.version import __version__  # noqa: E402
from config.watchdog import pid_alive  # noqa: E402

HOST = "127.0.0.1"
DEFAULT_PORT = 8501
STATE_FILE = "instance.json"
READY_TIMEOUT = 90.0


# ------------------------------------------------------------------ reseau
def port_in_use(port: int, host: str = HOST) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        if s.connect_ex((host, port)) == 0:          # quelque chose ecoute deja
            return True
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if not sys.platform.startswith("win"):
            # Comme le serveur : ignore les connexions en attente (TIME_WAIT) d'un arret recent.
            # Sous Windows, SO_REUSEADDR permettrait de "voler" un port actif : on s'en abstient.
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
        except OSError:
            return True
    return False


def find_port(preferred: int = DEFAULT_PORT, span: int = 100) -> int:
    for port in range(preferred, preferred + span):
        if not port_in_use(port):
            return port
    raise RuntimeError(f"Aucun port libre entre {preferred} et {preferred + span - 1}.")


def healthy(port: int, timeout: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(f"http://{HOST}:{port}/_stcore/health", timeout=timeout) as r:
            return r.status == 200 and r.read().strip() == b"ok"
    except OSError:
        return False


# ------------------------------------------------------------------ etat de l'instance
def state_path(run_dir: Path) -> Path:
    return run_dir / STATE_FILE


def read_state(run_dir: Path) -> dict | None:
    try:
        return json.loads(state_path(run_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_state(run_dir: Path, state: dict) -> None:
    tmp = state_path(run_dir).with_suffix(".tmp")
    tmp.write_text(json.dumps(state), encoding="utf-8")
    os.replace(tmp, state_path(run_dir))


def clear_state(run_dir: Path, only_if_pid: int | None = None) -> None:
    st = read_state(run_dir)
    if only_if_pid is not None and st and st.get("launcher_pid") != only_if_pid:
        return
    try:
        state_path(run_dir).unlink()
    except FileNotFoundError:
        pass


def running_instance(run_dir: Path) -> dict | None:
    """Instance reellement active (processus vivant ET serveur qui repond) ; nettoie un etat perime."""
    st = read_state(run_dir)
    if not st:
        return None
    if pid_alive(int(st.get("launcher_pid", 0))) and healthy(int(st.get("port", 0))):
        return st
    clear_state(run_dir)
    return None


# ------------------------------------------------------------------ demarrage
def build_command(app: Path, port: int) -> list[str]:
    return [sys.executable, str(PROGRAM / "serve.py"), "run", str(app), "--server.port", str(port),
            "--server.address", HOST, "--server.headless", "true", "--server.fileWatcherType", "none",
            "--browser.gatherUsageStats", "false", "--global.developmentMode", "false"]


def explain_failure(log_tail: str, port: int) -> str:
    low = log_tail.lower()
    if "no module named" in low or "importerror" in low:
        return ("Des composants de l'application sont absents ou incompatibles. Relancez run.bat (Windows) ou "
                "run.sh (Linux) : l'installation se reprend automatiquement.")
    if "already in use" in low or "address already" in low:
        return f"Le port {port} est devenu indisponible. Relancez : un autre port sera choisi."
    if "permission" in low:
        return "Un fichier ou dossier est inaccessible (droits, antivirus). Consultez le journal indique ci-dessus."
    return "Le serveur s'est arrete de maniere inattendue. Consultez le journal indique ci-dessus."


def _tail(path: Path, lines: int = 12) -> str:
    try:
        return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
    except OSError:
        return ""


def wait_ready(child: subprocess.Popen, port: int, timeout: float = READY_TIMEOUT) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if child.poll() is not None:
            return False
        if healthy(port):
            return True
        time.sleep(0.4)
    return False


def stop_child(child: subprocess.Popen, grace: float = 8.0) -> None:
    if child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=5)


MAX_LOG_BYTES = 5 * 1024 * 1024


def rotate_log(log_file: Path, max_bytes: int = MAX_LOG_BYTES) -> None:
    """Garde un journal du serveur borne : au-dela de max_bytes, l'ancien est conserve en .1 (un seul)."""
    try:
        if log_file.exists() and log_file.stat().st_size > max_bytes:
            os.replace(log_file, log_file.with_name(log_file.name + ".1"))
    except OSError:
        pass


def _spawn(app: Path, port: int, log_file: Path) -> subprocess.Popen:
    rotate_log(log_file)
    env = dict(os.environ, SYSON_PARENT_PID=str(os.getpid()), PYTHONUNBUFFERED="1",
               STREAMLIT_BROWSER_GATHER_USAGE_STATS="false")
    kwargs: dict = {}
    if sys.platform.startswith("win"):
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kwargs["start_new_session"] = True
    out = open(log_file, "ab")                                     # noqa: SIM115 (ferme par le systeme a l'arret)
    return subprocess.Popen(build_command(app, port), cwd=str(PROGRAM), env=env, stdout=out,
                            stderr=subprocess.STDOUT, **kwargs)


def _install_signal_handlers() -> None:
    def _stop(signum, _frame):
        raise SystemExit(0)
    for name in ("SIGTERM", "SIGHUP", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _stop)


def run(args: argparse.Namespace) -> int:
    try:
        dirs = prepare_runtime()
    except StorageLocationError as e:
        print(f"\n  ERREUR : {e}\n")
        return 2
    for note in startup_notes(dirs):
        print(f"  {note}")
    existing = running_instance(dirs.run)
    if existing:
        url = f"http://{HOST}:{existing['port']}"
        print(f"\n  SysON Explorer est deja ouvert : {url}")
        if not args.no_browser:
            webbrowser.open(url)
        return 0

    preferred = args.port or int(os.getenv("SYSON_PORT", DEFAULT_PORT))
    port = find_port(preferred)
    if port != preferred:
        print(f"  Le port {preferred} est utilise par un autre programme : utilisation du port {port}.")
    log_file = dirs.logs / "streamlit.log"
    print(f"\n  Demarrage de SysON Explorer {__version__} ...")
    child = _spawn(PROGRAM / "app.py", port, log_file)
    _install_signal_handlers()
    url = f"http://{HOST}:{port}"
    try:
        if not wait_ready(child, port):
            stop_child(child)
            print(f"\n  ERREUR : l'application n'a pas demarre.\n  {explain_failure(_tail(log_file), port)}"
                  f"\n  Journal : {log_file}\n")
            return 1
        write_state(dirs.run, {"launcher_pid": os.getpid(), "server_pid": child.pid, "port": port, "url": url,
                               "version": __version__,
                               "started": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        print(f"\n  SysON Explorer est pret : {url}")
        print("  Gardez cette fenetre ouverte pendant l'utilisation. Fermez-la (ou Ctrl+C) pour arreter.\n")
        if not args.no_browser:
            webbrowser.open(url)
        while child.poll() is None:
            time.sleep(0.5)
        print("  Le serveur s'est arrete.")
        return 0 if child.returncode in (0, None) else 1
    except (KeyboardInterrupt, SystemExit):
        print("\n  Arret de SysON Explorer ...")
        return 0
    finally:
        stop_child(child)
        clear_state(dirs.run, only_if_pid=os.getpid())


def stop(_args: argparse.Namespace) -> int:
    dirs = prepare_runtime()
    st = running_instance(dirs.run)
    if not st:
        print("  SysON Explorer n'est pas en cours d'execution.")
        return 0
    for pid in (st.get("launcher_pid"), st.get("server_pid")):
        if pid and pid_alive(int(pid)):
            try:
                os.kill(int(pid), signal.SIGTERM)
            except OSError:
                pass
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and healthy(int(st["port"])):
        time.sleep(0.3)
    clear_state(dirs.run)
    stopped = not healthy(int(st["port"]))
    print("  SysON Explorer est arrete." if stopped else "  Arret impossible : fermez la fenetre du lanceur.")
    return 0 if stopped else 1


def status(_args: argparse.Namespace) -> int:
    st = running_instance(prepare_runtime().run)
    print(f"  En cours : {st['url']} (version {st['version']}, depuis {st['started']})" if st
          else "  SysON Explorer n'est pas en cours d'execution.")
    return 0 if st else 3


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Lanceur de SysON Explorer")
    p.add_argument("--port", type=int, help=f"port prefere (defaut {DEFAULT_PORT} ou SYSON_PORT)")
    p.add_argument("--no-browser", action="store_true", help="ne pas ouvrir le navigateur")
    p.add_argument("--stop", action="store_true", help="arreter l'instance en cours")
    p.add_argument("--status", action="store_true", help="afficher l'etat")
    p.add_argument("--version", action="store_true")
    a = p.parse_args(argv)
    if a.version:
        print(__version__)
        return 0
    return stop(a) if a.stop else status(a) if a.status else run(a)


if __name__ == "__main__":
    raise SystemExit(main())
