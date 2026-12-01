"""Enregistre les elements d'un projet SysON comme jeu de test reel (optionnellement anonymise).

  python record_fixture.py --name mon_modele                  # anonymise par defaut
  python record_fixture.py --name mon_modele --keep-names     # conserve les noms (ne pas partager)

Le fichier est ecrit dans tests/fixtures/real/<name>.json ; `pytest` le rejoue ensuite automatiquement
(tests/test_real_models.py). L'anonymisation remplace les noms et textes libres par des pseudonymes
stables ; les identifiants, types, champs et references sont conserves tels quels, donc la structure
analysee reste identique.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from api.client import SysonClient
from api.errors import SysonError
from config import schema
from config.logging_setup import setup_logging
from config.settings import Settings

FREE_TEXT_KEYS = ("qualifiedName", "documentation", "description", "body", "comment", "aliasIds")


def anonymize(elements: list[dict]) -> list[dict]:
    """Copie de `elements` ou les noms/textes libres sont remplaces par des pseudonymes stables."""
    keys = set(schema.get("name_keys")) | set(FREE_TEXT_KEYS)
    seen: dict[str, str] = {}
    counters: dict[str, int] = defaultdict(int)

    def pseudo(value: str, type_name: str) -> str:
        if value not in seen:
            counters[type_name] += 1
            seen[value] = f"{type_name}_{counters[type_name]}"
        return seen[value]

    def walk(value: Any, key: str | None, type_name: str) -> Any:
        if isinstance(value, dict):
            return {k: walk(v, k, type_name) for k, v in value.items()}
        if isinstance(value, list):
            return [walk(v, key, type_name) for v in value]
        if isinstance(value, str) and key in keys and value:
            return pseudo(value, type_name)
        return value

    return [walk(e, None, str(e.get("@type", "Element"))) for e in elements]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help="nom du jeu de test (sans extension)")
    ap.add_argument("--url")
    ap.add_argument("--project")
    ap.add_argument("--keep-names", action="store_true", help="ne pas anonymiser")
    ap.add_argument("--out-dir", default="tests/fixtures/real")
    a = ap.parse_args()
    setup_logging()
    s = Settings.from_env()
    if a.url:
        s.base_url = a.url
    c = SysonClient(s)
    try:
        projects = c.list_projects()
        if not projects:
            print("Aucun projet.")
            return 1
        proj = next((p for p in projects if p["@id"] == a.project), projects[0])
        elements = c.list_elements(proj["@id"])
    except SysonError as e:
        print(f"Erreur : {e}")
        return 1
    data = elements if a.keep_names else anonymize(elements)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{a.name}.json"
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{len(data)} element(s) -> {path} ({'noms conserves' if a.keep_names else 'anonymise'})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
