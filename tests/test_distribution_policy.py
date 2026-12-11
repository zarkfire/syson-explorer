"""Garde-fous de distribution : empechent le retour des defauts releves a l'audit (donnees perdues, exposition reseau...)."""
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

import scripts.release_tools as rt  # noqa: I001

ROOT = Path(__file__).resolve().parents[1]
compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
svc = compose["services"]["syson-explorer"]
dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")


# ------------------------------------------------------------------ Docker
def test_published_port_is_bound_to_localhost_only():
    ports = [str(p) for p in svc["ports"]]
    assert ports and all(p.startswith("127.0.0.1:") for p in ports), ports


def test_user_data_lives_in_a_named_volume_mounted_on_data():
    assert any(str(v).endswith(":/data") and not str(v).startswith(("./", "/", ".")) for v in svc["volumes"])
    assert "syson-data" in compose["volumes"]
    assert "SYSON_HOME=/data" in dockerfile.replace(" ", "").replace("\\\n", "") or "SYSON_HOME=/data" in dockerfile


def test_env_file_is_optional_so_first_start_needs_no_file():
    entry = svc["env_file"][0]
    assert isinstance(entry, dict) and entry["path"] == ".env" and entry["required"] is False


def test_image_runs_as_non_root_with_data_owned_before_the_volume_declaration():
    assert "USER appuser" in dockerfile and "HEALTHCHECK" in dockerfile
    assert dockerfile.index("chown appuser:appuser /data") < dockerfile.index("VOLUME")
    assert dockerfile.index("USER appuser") < dockerfile.index("CMD")
    assert "-c constraints.txt" in dockerfile                                  # build reproductible
    assert "pytest" not in dockerfile


def test_compose_hardening_and_version_pinning():
    assert "no-new-privileges:true" in svc["security_opt"] and svc["cap_drop"] == ["ALL"]
    assert "SYSON_EXPLORER_VERSION" in svc["image"]                            # retour a une version precise possible


def test_dockerignore_keeps_local_data_secrets_and_dev_files_out_of_the_image():
    ignored = (ROOT / ".dockerignore").read_text().splitlines()
    for must in ("local_data/", ".env", ".git", ".idea", "tests/", "*.sqlite3", "portable-data/"):
        assert must in ignored, must


# ------------------------------------------------------------------ depot
def test_gitignore_protects_user_data_secrets_and_ide_files():
    ignored = (ROOT / ".gitignore").read_text().splitlines()
    for must in (".idea/", ".env", "local_data/", "*.sqlite3", "*.log", "logs/", "portable-data/", ".mypy_cache/"):
        assert must in ignored, must
    assert "!.env.example" in ignored


@pytest.mark.skipif(not (ROOT / ".git").exists() or shutil.which("git") is None, reason="pas un depot Git")
def test_no_ide_files_data_or_secrets_are_tracked():
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
    bad = [f for f in tracked if f.startswith((".idea/", "local_data/", "logs/")) or f == ".env"
           or f.endswith((".sqlite3", ".sqlite3.bak", ".log"))]
    assert bad == []


def test_env_example_holds_no_secret_and_documents_the_safe_way():
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    active = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]
    assert not any(ln.split("=")[0] in ("SYSON_TOKEN", "SYSON_PASSWORD", "SYSON_USERNAME") for ln in active)
    assert "JAMAIS" in text and "SYSON_VERIFY_SSL=true" in text
    assert "http://localhost:8080" in text                                      # defaut valable hors Docker


def test_streamlit_defaults_are_private_and_local():
    cfg = (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert 'address = "127.0.0.1"' in cfg and "gatherUsageStats = false" in cfg and "enableXsrfProtection = true" in cfg


# ------------------------------------------------------------------ CI et publication
def _wf(name):
    return yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8"))


def test_latest_tag_is_only_published_for_version_tags_after_tests():
    wf = _wf("publish.yml")
    assert wf["jobs"]["publish"]["needs"] == "test"
    meta = next(s for s in wf["jobs"]["publish"]["steps"] if s.get("id") == "meta")["with"]["tags"]
    assert "value=edge,enable={{is_default_branch}}" in meta
    assert "value=latest,enable=${{ startsWith(github.ref, 'refs/tags/v') }}" in meta
    assert "value=latest,enable={{is_default_branch}}" not in meta


def test_ci_covers_windows_docker_persistence_and_real_startup():
    jobs = _wf("ci.yml")["jobs"]
    assert {"quality", "tests", "windows-smoke", "docker"} <= set(jobs)
    assert "windows-latest" in jobs["tests"]["strategy"]["matrix"]["os"]
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
    assert "donnees perdues" in text and "launcher.py" in text and "--stop" in text


def test_release_workflow_checks_consistency_and_publishes_checksums():
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text()
    assert "release_tools.py check" in text and "SHA256SUMS" in text and "gh release create" in text


# ------------------------------------------------------------------ outils de publication
def test_release_tools_check_tag_version_and_notes(tmp_path):
    (tmp_path / "VERSION").write_text("1.4.0\n")
    (tmp_path / "CHANGELOG.md").write_text("# Changelog\n## 1.4.0 (en preparation)\n- a\n## 1.3\n- b\n")
    assert rt.check("v1.4.0", tmp_path) == []
    assert any("VERSION" in p for p in rt.check("v1.5.0", tmp_path))
    assert any("forme" in p for p in rt.check("v1.4", tmp_path))
    (tmp_path / "CHANGELOG.md").write_text("# Changelog\n## 1.3\n- b\n")
    assert any("CHANGELOG" in p for p in rt.check("v1.4.0", tmp_path))


def test_release_notes_extraction_is_tolerant_and_bounded():
    log = "# Changelog\n## 1.4.0 (en preparation)\n- a\n### Sous\n- x\n## 1.3\n- b\n## 1.2\n- c\n"
    assert rt.changelog_section(log, "1.4.0") == "## 1.4.0 (en preparation)\n- a\n### Sous\n- x\n"
    assert rt.changelog_section(log, "1.3.0") == "## 1.3\n- b\n"               # 1.3 accepte pour 1.3.0
    assert rt.changelog_section(log, "9.9.9") is None


def test_current_version_has_release_notes():
    assert rt.check(f"v{(ROOT / 'VERSION').read_text().strip()}") == []

