"""Sonde l'API SysON et sauvegarde le JSON brut pour valider les hypotheses.

Usage :
  python probe_api.py                       # utilise .env
  python probe_api.py --url http://host:8080 --project <uuid>
Sortie : ./probe_output/*.json  (a me transmettre pour l'etape 3)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from api.client import SysonClient
from api.errors import SysonError
from config.logging_setup import setup_logging
from config.paths import prepare_runtime
from config.settings import Settings
from models.element import type_counts

# Types dont on veut un echantillon brut (noms issus du metamodele SysML v2 :
# a confirmer sur les donnees reelles, d'ou le comptage de tous les types).
SAMPLE_TYPES = ["PartDefinition", "PartUsage", "PortDefinition", "PortUsage",
                "ConnectionUsage", "ConnectorAsUsage", "ItemFlow", "FlowConnectionUsage",
                "InterfaceUsage", "ItemDefinition", "Membership", "OwningMembership"]


def dump(out: Path, name: str, data) -> None:
    out.mkdir(parents=True, exist_ok=True)       # cree seulement quand on ecrit vraiment
    (out / name).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  -> {out / name}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url")
    ap.add_argument("--project")
    ap.add_argument("--samples", type=int, default=3, help="echantillons par type")
    ap.add_argument("--out", default=None, help="dossier de sortie (defaut : <exports>/probe)")
    args = ap.parse_args()
    setup_logging()

    settings = Settings.from_env()
    if args.url:
        settings.base_url = args.url
    client = SysonClient(settings)
    out = Path(args.out) if args.out else prepare_runtime().exports / "probe"

    try:
        projects = client.list_projects(use_cache=False)
        print(f"{len(projects)} projet(s) trouve(s)")
        dump(out, "projects.json", projects)
        if not projects:
            return 0
        pid = args.project or projects[0]["@id"]
        commits = client.list_commits(pid)
        dump(out, "commits.json", commits)
        elements = client.list_elements(pid, use_cache=False)
        print(f"{len(elements)} element(s) dans le projet {pid}")
        counts = type_counts(elements)
        dump(out, "type_counts.json", dict(counts.most_common()))
        for t in SAMPLE_TYPES:
            sample = [e for e in elements if e.get("@type") == t][: args.samples]
            if sample:
                dump(out, f"sample_{t}.json", sample)
        # Test des endpoints "incertains" (reponse = info utile meme si 404)
        for tag, path in (("projet", f"/projects/{pid}/roots"),
                          ("commit", f"/projects/{pid}/commits/{pid}/roots")):
            try:
                dump(out, f"roots_{tag}.json", client.get(path))
                print(f"  OK  {path}")
            except SysonError as e:
                print(f"  KO  {path} : {e}")
    except SysonError as e:
        print(f"Erreur : {e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
