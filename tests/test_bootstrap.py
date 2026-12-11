"""Installation reprenable : vrais venv et vrais appels pip (petit paquet), diagnostics, scripts de lancement."""
import importlib.util
import os
import shutil
import stat
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("bootstrap", ROOT / "scripts" / "bootstrap.py")
bootstrap = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bootstrap)


def _as_delivered(root: Path, name: str) -> bytes:
    """Octets tels que les recoit l'utilisateur : archive de version / clone (fins de ligne selon .gitattributes).

    Le fichier d'un arbre de travail obtenu par `git am` peut garder des LF : seule la livraison compte.
    """
    if (root / ".git").exists() and shutil.which("git"):
        out = subprocess.run(["git", "archive", "HEAD", name], cwd=root, capture_output=True)
        if out.returncode == 0:
            import io
            import tarfile
            member = tarfile.open(fileobj=io.BytesIO(out.stdout)).extractfile(name)
            if member:
                return member.read()
    return (root / name).read_bytes()


def _pypi_reachable() -> bool:
    try:
        urllib.request.urlopen("https://pypi.org/simple/six/", timeout=5)
        return True
    except OSError:
        return False


network = pytest.mark.skipif(not _pypi_reachable(), reason="PyPI inaccessible : test d'installation reelle ignore")
V = (3, 12, 3)


@pytest.fixture
def app(tmp_path, monkeypatch):
    """Petit programme factice : un paquet a installer et un lanceur qui affiche ses arguments."""
    monkeypatch.setenv("SYSON_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("SYSON_VENV_DIR", raising=False)
    d = tmp_path / "app"
    d.mkdir()
    (d / "requirements.txt").write_text("six\n")
    (d / "constraints.txt").write_text("six>=1.16\n")
    (d / "launcher.py").write_text("import sys\nprint('STUB LANCEUR OK', sys.argv[1:])\n")
    shutil.copytree(ROOT / "config", d / "config", ignore=shutil.ignore_patterns("__pycache__"))
    return d


def run(app, *args, version=V):
    return bootstrap.main(["--app-dir", str(app), "--imports", "six", *args], version=version)


# ------------------------------------------------------------------ diagnostics sans installation
def test_old_python_is_refused_with_the_solution(app, capsys):
    assert run(app, "--no-launch", version=(3, 9, 1)) == 1
    out = capsys.readouterr().out
    assert "3.9" in out and "3.11" in out and "python.org" in out and not (app / ".venv").exists()


def test_supported_and_newer_python_versions():
    assert bootstrap.check_python((3, 11, 0)) == [] and bootstrap.check_python((3, 13, 1)) == []
    assert bootstrap.check_python((3, 10, 9)) and bootstrap.check_python((2, 7, 18))
    assert bootstrap.python_warning((3, 12, 0)) is None and "plus recent" in bootstrap.python_warning((3, 15, 0))


def test_check_mode_changes_nothing(app, capsys):
    assert run(app, "--check") == 0
    assert "a installer" in capsys.readouterr().out and not (app / ".venv").exists()


def test_not_enough_disk_space_stops_before_creating_anything(app, monkeypatch, capsys):
    monkeypatch.setattr(shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(10**10, 10**10 - 300 * 2**20, 300 * 2**20))
    assert run(app, "--no-launch") == 1
    assert "Espace disque insuffisant" in capsys.readouterr().out and not (app / ".venv").exists()


@pytest.mark.parametrize("output,expected", [
    ("ERROR: Could not find a version that satisfies the requirement x", "Internet"),
    ("ERROR: ResolutionImpossible: for help visit https://pip.pypa.io", "constraints.txt"),
    ("WARNING: Retrying after connection broken by 'NewConnectionError'", "Internet"),
    ("urllib3.exceptions.MaxRetryError: HTTPSConnectionPool Max retries exceeded", "Internet"),
    ("ProxyError('Cannot connect to proxy.')", "proxy"),
    ("SSLError(SSLCertVerificationError CERTIFICATE_VERIFY_FAILED)", "PIP_CERT"),
    ("OSError: [Errno 28] No space left on device", "Espace disque"),
    ("PermissionError: [WinError 5] Access is denied", "Acces refuse"),
    ("quelque chose d'inattendu", "journal"),
])
def test_pip_failures_are_explained_with_a_solution(output, expected):
    assert expected.lower() in bootstrap.explain_pip_failure(output).lower()


def test_tls_advice_never_suggests_disabling_verification():
    msg = bootstrap.explain_pip_failure("CERTIFICATE_VERIFY_FAILED").lower()
    assert "trusted-host" not in msg and "ne desactivez pas" in msg


def test_fingerprint_changes_with_requirements_and_python(app):
    a = bootstrap.requirements_fingerprint(app, (3, 12, 1))
    assert a == bootstrap.requirements_fingerprint(app, (3, 12, 9))                # correctif de Python : inchange
    assert a != bootstrap.requirements_fingerprint(app, (3, 11, 1))
    (app / "requirements.txt").write_text("six\nidna\n")
    assert a != bootstrap.requirements_fingerprint(app, (3, 12, 1))


def test_protected_program_folder_falls_back_to_the_user_folder(app, monkeypatch, tmp_path):
    real = Path.write_text
    monkeypatch.setattr(Path, "write_text", lambda self, *a, **k: (_ for _ in ()).throw(OSError("lecture seule"))
                        if ".ecriture-" in self.name else real(self, *a, **k))
    assert bootstrap.choose_venv_dir(app) == tmp_path / "home" / "venv"
    assert bootstrap.choose_venv_dir(app, {"SYSON_VENV_DIR": "/x/venv"}) == Path("/x/venv")


# ------------------------------------------------------------------ installation reelle et reprise
@network
def test_interrupted_install_resumes_and_then_skips_work(app, capsys):
    empty = app.parent / "vide"
    empty.mkdir()
    assert run(app, "--no-launch", "--wheelhouse", str(empty)) == 1                # installation qui echoue
    out = capsys.readouterr().out
    assert "ERREUR" in out and "Internet" in out and "--wheelhouse" in out
    venv = app / ".venv"
    assert venv.exists() and not (venv / bootstrap.MARKER).exists()                # environnement incomplet, non valide
    assert run(app, "--no-launch") == 0                                            # relance : reprise
    assert (venv / bootstrap.MARKER).exists()
    assert subprocess.run([str(bootstrap.venv_python(venv)), "-c", "import six"]).returncode == 0
    calls = []
    original = bootstrap.run_pip
    bootstrap.run_pip = lambda *a, **k: calls.append(1) or original(*a, **k)
    try:
        assert run(app, "--no-launch") == 0
    finally:
        bootstrap.run_pip = original
    assert calls == [] and "deja installes" in capsys.readouterr().out             # aucun travail inutile


@network
def test_changed_requirements_trigger_a_new_install_and_reinstall_flag(app):
    assert run(app, "--no-launch") == 0
    py = bootstrap.venv_python(app / ".venv")
    assert subprocess.run([str(py), "-c", "import idna"], capture_output=True).returncode != 0
    (app / "requirements.txt").write_text("six\nidna\n")
    assert run(app, "--no-launch", "--imports", "six,idna") == 0
    assert subprocess.run([str(py), "-c", "import idna"]).returncode == 0
    marker = (app / ".venv" / bootstrap.MARKER).read_text()
    assert run(app, "--no-launch", "--reinstall", "--imports", "six,idna") == 0
    assert (app / ".venv" / bootstrap.MARKER).exists() and marker


@network
def test_broken_environment_is_rebuilt_automatically(app):
    assert run(app, "--no-launch") == 0
    bootstrap.venv_python(app / ".venv").unlink()                                  # ex. Python desinstalle entre-temps
    assert not bootstrap.venv_works(app / ".venv")
    assert run(app, "--no-launch") == 0 and bootstrap.venv_works(app / ".venv")


@network
@pytest.mark.skipif(sys.platform.startswith("win"), reason="bash : Linux/macOS uniquement")
def test_run_sh_chain_installs_then_starts_the_launcher(app, tmp_path):
    shutil.copy(ROOT / "run.sh", app / "run.sh")
    (app / "scripts").mkdir()
    shutil.copy(ROOT / "scripts" / "bootstrap.py", app / "scripts" / "bootstrap.py")
    env = dict(os.environ, SYSON_HOME=str(tmp_path / "home"))
    cmd = ["bash", str(app / "run.sh"), "--imports", "six", "--no-browser"]
    first = subprocess.run(cmd, cwd=app, env=env, capture_output=True, text=True, timeout=300)
    assert first.returncode == 0 and "STUB LANCEUR OK ['--no-browser']" in first.stdout
    assert "Installation terminee" in first.stdout
    second = subprocess.run(cmd, cwd=app, env=env, capture_output=True, text=True, timeout=120)
    assert second.returncode == 0 and "deja installes" in second.stdout


# ------------------------------------------------------------------ scripts de lancement (verifications statiques)
def test_launch_scripts_are_safe_and_complete():
    bat = _as_delivered(ROOT, "run.bat")
    assert b"\r\n" in bat and b"\n" not in bat.replace(b"\r\n", b"")              # CRLF obligatoire pour cmd.exe
    text = bat.decode()
    assert "scripts\\bootstrap.py" in text and "pause" in text and "%~dp0" in text
    assert "3.11" in text and "python.org" in text
    assert "pip install" not in text                                               # toute la logique est dans bootstrap.py
    sh = ROOT / "run.sh"
    assert "bootstrap.py" in sh.read_text()
    assert sys.platform.startswith("win") or sh.stat().st_mode & stat.S_IXUSR
    attrs = (ROOT / ".gitattributes").read_text()
    assert "*.bat text eol=crlf" in attrs and "*.sh text eol=lf" in attrs


def test_runtime_requirements_contain_no_test_tools_and_are_constrained():
    reqs = [ln.split(">")[0].split("=")[0].strip().lower() for ln in (ROOT / "requirements.txt").read_text().splitlines()
            if ln.strip() and not ln.startswith("#")]
    assert not {"pytest", "responses", "ruff", "mypy", "pytest-cov"} & set(reqs)
    constraints = (ROOT / "constraints.txt").read_text().lower()
    assert all(f"\n{r.replace('_', '-')}==" in "\n" + constraints for r in reqs)   # chaque dependance est figee
