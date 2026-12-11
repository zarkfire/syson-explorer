"""La documentation doit decrire le comportement REEL : liens valides, variables lues, messages cites existants."""
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
COMPOSE_ONLY = {"SYSON_EXPLORER_VERSION", "SYSON_EXPLORER_PORT"}


def plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def code_corpus() -> str:
    files = [p for p in ROOT.rglob("*.py") if not {"tests", ".venv", ".git"} & set(p.relative_to(ROOT).parts)]
    files += [ROOT / "run.bat", ROOT / "run.sh"]                       # messages des scripts de lancement
    return plain("\n".join(p.read_text(encoding="utf-8") for p in files))


def test_internal_links_resolve():
    broken = []
    for f in DOCS:
        for m in re.finditer(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", f.read_text(encoding="utf-8")):
            target = m.group(1)
            if target.startswith(("http", "mailto")) or "releases" in target or "issues" in target:
                continue
            if not (f.parent / target).resolve().exists():
                broken.append((f.name, target))
    assert broken == []


def test_every_documented_environment_variable_is_really_used():
    corpus = (ROOT / "docker-compose.yml").read_text() + (ROOT / "Dockerfile").read_text()
    code = code_corpus().upper()
    used = set()
    for f in [*DOCS, ROOT / ".env.example"]:
        used |= set(re.findall(r"\bSYSON_[A-Z_]+\b", f.read_text(encoding="utf-8")))
    missing = [v for v in sorted(used) if v not in COMPOSE_ONLY and v not in code and v not in corpus.upper()]
    assert missing == [], f"variables documentees mais jamais lues par le code : {missing}"
    assert all(v in corpus for v in COMPOSE_ONLY & used)


def test_quoted_error_messages_in_the_troubleshooting_guide_exist_in_the_code():
    """Les phrases entre guillemets francais « … » de la 1re colonne doivent exister (hors messages d'outils tiers)."""
    third_party = ("microsoft", "python", "http 4", "http 5")
    corpus = code_corpus()
    missing = []
    for line in (ROOT / "docs" / "depannage.md").read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cell = line.split("|")[1]
        for phrase in re.findall(r"\u00ab\s*([^\u00bb]+?)\s*\u00bb", cell):
            for frag in re.split(r"\u2026|\.\.\.", phrase):
                frag = plain(frag).strip(" .,:;*")
                if len(frag) >= 12 and not frag.startswith(third_party) and frag not in corpus:
                    missing.append(frag)
    assert missing == [], f"messages cites par la documentation mais absents du code : {missing}"
