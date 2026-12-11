"""Outils de publication : coherence tag/version et notes de version extraites de CHANGELOG.md.

  python scripts/release_tools.py check v1.4.0    # echoue si le tag != VERSION ou si les notes manquent
  python scripts/release_tools.py notes v1.4.0    # affiche la section du CHANGELOG
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def normalize(tag: str) -> str:
    return tag[1:] if tag.startswith("v") else tag


def changelog_section(text: str, version: str) -> str | None:
    """Section « ## <version> » (tolere « 1.4 » pour « 1.4.0 », et un suffixe entre parentheses)."""
    short = re.sub(r"\.0$", "", version)
    heads = [m for m in re.finditer(r"^## +(\d+(?:\.\d+)*)\b.*$", text, flags=re.M)]
    for i, m in enumerate(heads):
        if m.group(1) in (version, short):
            end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
            return text[m.start():end].strip() + "\n"
    return None


def check(tag: str, root: Path = ROOT) -> list[str]:
    problems: list[str] = []
    version = normalize(tag)
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        problems.append(f"Le tag « {tag} » n'a pas la forme vX.Y.Z.")
    file_version = (root / "VERSION").read_text(encoding="utf-8").strip()
    if file_version != version:
        problems.append(f"Le fichier VERSION indique {file_version} mais le tag est {version} : mettez-les d'accord.")
    log = root / "CHANGELOG.md"
    if not log.exists() or changelog_section(log.read_text(encoding="utf-8"), version) is None:
        problems.append(f"CHANGELOG.md ne contient pas de section « ## {version} » : ecrivez les notes de version.")
    return problems


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in ("check", "notes"):
        print(__doc__)
        return 2
    cmd, tag = argv
    if cmd == "check":
        problems = check(tag)
        for p in problems:
            print(f"ERREUR : {p}")
        return 1 if problems else 0
    section = changelog_section((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), normalize(tag))
    if section is None:
        print("Notes introuvables.", file=sys.stderr)
        return 1
    print(section)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
