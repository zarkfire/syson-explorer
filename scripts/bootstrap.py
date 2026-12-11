"""Installation et lancement de SysON Explorer a partir des sources (aucune commande a saisir).

Etapes : verifie Python -> verifie l'espace disque -> cree/repare l'environnement virtuel DEDIE (.venv, sans toucher
aux installations Python globales) -> installe les dependances de maniere REPRENABLE -> lance l'application.

Reprise apres interruption : un fichier-marqueur n'est ecrit qu'APRES une installation complete et verifiee ; sans
lui (ou si requirements/Python ont change), l'installation reprend. Bibliotheque standard uniquement.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import venv
from datetime import datetime, timezone
from pathlib import Path

MIN_PY = (3, 11)
MAX_TESTED_PY = (3, 13)
NEED_FREE_BYTES = int(1.5 * 1024**3)
DEFAULT_IMPORTS = ("streamlit", "pandas", "pydantic", "requests", "openpyxl", "dotenv")
MARKER = ".syson-install-ok"
WINDOWS = sys.platform.startswith("win")


class BootstrapError(Exception):
    """Echec explique a l'utilisateur (message complet, avec la solution)."""


# ------------------------------------------------------------------ verifications
def check_python(version: tuple[int, ...]) -> list[str]:
    """Erreurs (liste vide = compatible). Une version plus recente que testee n'est pas bloquante."""
    if tuple(version[:2]) < MIN_PY:
        return [f"Python {version[0]}.{version[1]} est trop ancien : SysON Explorer demande Python "
                f"{MIN_PY[0]}.{MIN_PY[1]} ou plus recent. Installez une version recente depuis "
                "https://www.python.org/downloads/ (cochez « Add python.exe to PATH »), puis relancez."]
    return []


def python_warning(version: tuple[int, ...]) -> str | None:
    if tuple(version[:2]) > MAX_TESTED_PY:
        return (f"Python {version[0]}.{version[1]} est plus recent que les versions testees "
                f"({MIN_PY[0]}.{MIN_PY[1]} a {MAX_TESTED_PY[0]}.{MAX_TESTED_PY[1]}) : l'installation peut echouer. "
                "En cas de probleme, installez Python 3.12.")
    return None


def free_space_problem(path: Path, need: int = NEED_FREE_BYTES) -> str | None:
    probe = path
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    free = shutil.disk_usage(probe).free
    if free < need:
        return (f"Espace disque insuffisant sur « {probe} » : {free // 2**20} Mo disponibles, "
                f"{need // 2**20} Mo necessaires. Liberez de l'espace puis relancez.")
    return None


def explain_pip_failure(output: str) -> str:
    low = output.lower()
    if any(k in low for k in ("certificate_verify_failed", "ssl:", "sslerror")):
        return ("Echec de securite TLS pendant le telechargement (souvent un proxy d'entreprise qui remplace les "
                "certificats). Demandez a votre service informatique le certificat racine, puis definissez la "
                "variable PIP_CERT avec le chemin de ce fichier. Ne desactivez pas la verification TLS.")
    if any(k in low for k in ("no space left", "errno 28", "not enough space")):
        return "Espace disque insuffisant pendant l'installation. Liberez de l'espace puis relancez."
    if any(k in low for k in ("permissionerror", "access is denied", "errno 13")):
        return ("Acces refuse pendant l'installation : un antivirus ou les droits du dossier bloquent l'ecriture. "
                "Installez l'application dans un dossier ou vous pouvez ecrire (ex. Documents).")
    if any(k in low for k in ("proxyerror", "407 proxy")):
        return ("Un proxy bloque l'acces a Internet. Definissez HTTPS_PROXY (ex. http://proxy.entreprise:8080) "
                "ou demandez les parametres a votre service informatique.")
    if any(k in low for k in ("connectionerror", "max retries exceeded", "name resolution", "timed out",
                              "could not find a version", "no matching distribution", "network is unreachable",
                              "newconnectionerror", "resolutionimpossible", "conflicting dependencies")):
        return ("Impossible de telecharger les composants : Internet est indisponible ou filtre. Verifiez la "
                "connexion (et le VPN/proxy), puis relancez : l'installation reprend la ou elle s'est arretee. "
                "Hors ligne : utilisez l'option --wheelhouse avec un dossier de paquets prepares. Si la connexion est "
                "bonne, un fichier requirements.txt ou constraints.txt a peut-etre ete modifie : restaurez-le.")
    return "L'installation d'un composant a echoue. Consultez le journal indique ci-dessous."


def requirements_fingerprint(app_dir: Path, py: tuple[int, ...]) -> str:
    h = hashlib.sha256(f"py{py[0]}.{py[1]}".encode())
    for name in ("requirements.txt", "constraints.txt"):
        f = app_dir / name
        h.update(f.read_bytes() if f.exists() else b"-")
    return h.hexdigest()[:20]


# ------------------------------------------------------------------ environnement virtuel
def venv_python(venv_dir: Path) -> Path:
    return venv_dir / ("Scripts/python.exe" if WINDOWS else "bin/python")


def venv_works(venv_dir: Path) -> bool:
    py = venv_python(venv_dir)
    if not py.exists():
        return False
    try:
        return subprocess.run([str(py), "-c", "import sys"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def choose_venv_dir(app_dir: Path, env: dict[str, str] | None = None) -> Path:
    env = dict(os.environ) if env is None else env
    if env.get("SYSON_VENV_DIR"):
        return Path(env["SYSON_VENV_DIR"])
    probe = app_dir / f".ecriture-{os.getpid()}.tmp"
    try:
        probe.write_text("ok")
        probe.unlink()
        return app_dir / ".venv"
    except OSError:                                        # programme installe dans un dossier protege
        sys.path.insert(0, str(app_dir))
        from config.paths import resolve_dirs
        return resolve_dirs().root / "venv"


def needs_install(venv_dir: Path, fingerprint: str) -> bool:
    try:
        return json.loads((venv_dir / MARKER).read_text(encoding="utf-8")).get("fingerprint") != fingerprint
    except (OSError, ValueError):
        return True


def create_venv(venv_dir: Path) -> None:
    if venv_dir.exists() and not venv_works(venv_dir):
        shutil.rmtree(venv_dir, ignore_errors=True)       # environnement casse (installation interrompue, Python desinstalle)
    if venv_dir.exists():
        return
    try:
        venv.EnvBuilder(with_pip=True, clear=False).create(venv_dir)
    except (OSError, subprocess.CalledProcessError) as e:
        shutil.rmtree(venv_dir, ignore_errors=True)
        hint = ("Sous Debian/Ubuntu : sudo apt install python3-venv python3-pip. "
                if not WINDOWS else "Reinstallez Python en cochant « pip » dans les options. ")
        raise BootstrapError(f"Creation de l'environnement Python impossible ({e}). {hint}") from e


def run_pip(py: Path, app_dir: Path, log: Path, wheelhouse: str | None) -> tuple[int, str]:
    cmd = [str(py), "-m", "pip", "--disable-pip-version-check", "install", "-r", str(app_dir / "requirements.txt")]
    if (app_dir / "constraints.txt").exists():
        cmd += ["-c", str(app_dir / "constraints.txt")]
    if wheelhouse:
        cmd += ["--no-index", "--find-links", wheelhouse]
    proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    out = (proc.stdout or "") + (proc.stderr or "")
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"\n===== {datetime.now(timezone.utc).isoformat(timespec='seconds')} {' '.join(cmd)}\n{out}\n")
    return proc.returncode, out


def verify_imports(py: Path, modules: tuple[str, ...]) -> str | None:
    r = subprocess.run([str(py), "-c", "; ".join(f"import {m}" for m in modules)], capture_output=True, text=True)
    return None if r.returncode == 0 else (r.stderr.strip().splitlines() or ["import impossible"])[-1]


def install(app_dir: Path, venv_dir: Path, log: Path, wheelhouse: str | None, modules: tuple[str, ...]) -> None:
    py = venv_python(venv_dir)
    for attempt in (1, 2):                                  # une seconde tentative absorbe une coupure reseau breve
        code, out = run_pip(py, app_dir, log, wheelhouse)
        if code == 0:
            break
        if attempt == 2:
            raise BootstrapError(f"{explain_pip_failure(out)}\n  Journal : {log}")
        print("  Telechargement interrompu : nouvelle tentative ...")
    problem = verify_imports(py, modules)
    if problem:
        raise BootstrapError(f"Installation incomplete ({problem}). Relancez avec --reinstall.\n  Journal : {log}")


# ------------------------------------------------------------------ programme principal
def main(argv: list[str] | None = None, version: tuple[int, ...] | None = None) -> int:
    p = argparse.ArgumentParser(description="Installe (si besoin) puis lance SysON Explorer")
    p.add_argument("--app-dir", default=str(Path(__file__).resolve().parent.parent))
    p.add_argument("--check", action="store_true", help="diagnostic seul, aucune modification")
    p.add_argument("--no-launch", action="store_true", help="installer sans lancer")
    p.add_argument("--reinstall", action="store_true", help="refaire l'installation des composants")
    p.add_argument("--wheelhouse", help="dossier de paquets pour une installation hors ligne")
    p.add_argument("--imports", default=",".join(DEFAULT_IMPORTS), help=argparse.SUPPRESS)
    a, passthrough = p.parse_known_args(argv)
    app_dir = Path(a.app_dir).resolve()
    version = version or tuple(sys.version_info[:3])
    modules = tuple(m for m in a.imports.split(",") if m)

    print("\n  === SysON Explorer : preparation ===")
    try:
        errors = check_python(version)
        if errors:
            raise BootstrapError(errors[0])
        if warn := python_warning(version):
            print(f"  Attention : {warn}")
        venv_dir = choose_venv_dir(app_dir)
        fp = requirements_fingerprint(app_dir, version)
        todo = a.reinstall or needs_install(venv_dir, fp) or not venv_works(venv_dir)
        if a.check:
            print(f"  Python {version[0]}.{version[1]} : compatible\n  Environnement : {venv_dir}\n"
                  f"  Composants : {'a installer / reparer' if todo else 'installes et verifies'}")
            return 0
        if todo:
            if (space := free_space_problem(venv_dir.parent)):
                raise BootstrapError(space)
            print("  Installation des composants (1 a 3 minutes la premiere fois, connexion Internet requise) ...")
            (venv_dir / MARKER).unlink(missing_ok=True)
            create_venv(venv_dir)
            from_dirs = _logs_dir(app_dir)
            install(app_dir, venv_dir, from_dirs / "install.log", a.wheelhouse, modules)
            (venv_dir / MARKER).write_text(json.dumps({"fingerprint": fp, "python": ".".join(map(str, version)),
                                                       "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}),
                                           encoding="utf-8")
            print("  Installation terminee.")
        else:
            print("  Composants deja installes : demarrage direct.")
    except BootstrapError as e:
        print(f"\n  ERREUR : {e}\n")
        return 1
    if a.no_launch:
        return 0
    return subprocess.call([str(venv_python(venv_dir)), str(app_dir / "launcher.py"), *passthrough], cwd=str(app_dir))


def _logs_dir(app_dir: Path) -> Path:
    sys.path.insert(0, str(app_dir))
    try:
        from config.paths import resolve_dirs
        d = resolve_dirs().logs
        d.mkdir(parents=True, exist_ok=True)
        return d
    except OSError:
        return app_dir


if __name__ == "__main__":
    raise SystemExit(main())
