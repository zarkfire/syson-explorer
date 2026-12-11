"""Extraction en ligne de commande.

  python extract_cli.py --formats csv xlsx json --datasets parts ports connectors exchanges
  python extract_cli.py --scope-kind part --scope-id <id-element>
"""
from __future__ import annotations

import argparse
from pathlib import Path

from api.client import SysonClient
from api.errors import SysonError
from config.settings import Settings
from export.exporters import to_csv_zip, to_excel, to_json
from models.index import ModelIndex
from config.logging_setup import setup_logging
from config.paths import prepare_runtime
from services.extraction import Scope, available_datasets, extract_scope


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url")
    ap.add_argument("--project")
    ap.add_argument("--datasets", nargs="+", default=["parts", "ports", "connectors", "exchanges"],
                    help="parmi : " + ", ".join(available_datasets()) + " ; ou type:<@type> (ex. type:RequirementUsage)")
    ap.add_argument("--formats", nargs="+", default=["csv", "xlsx", "json"],
                    choices=["csv", "xlsx", "json"])
    ap.add_argument("--scope-kind", default="model", choices=["model", "package", "part"])
    ap.add_argument("--scope-id")
    ap.add_argument("--no-descendants", action="store_true")
    ap.add_argument("--out", default=None, help="dossier de sortie (defaut : <exports>/extraction)")
    a = ap.parse_args()
    setup_logging()
    if a.scope_kind != "model" and not a.scope_id:
        ap.error("--scope-id est requis pour un perimetre package/part")

    s = Settings.from_env()
    if a.url:
        s.base_url = a.url
    c = SysonClient(s)
    try:
        projects = c.list_projects()
        proj = next((p for p in projects if p["@id"] == a.project), projects[0]) if projects else None
        if proj is None:
            print("Aucun projet.")
            return 1
        idx = ModelIndex(c.list_elements(proj["@id"]))
    except SysonError as e:
        print(f"Erreur : {e}")
        return 1
    payload = extract_scope(idx, a.datasets, Scope(a.scope_kind, a.scope_id, not a.no_descendants),
                            proj["@id"], proj.get("name") or proj.get("declaredName") or "")
    out = Path(a.out) if a.out else prepare_runtime().exports / "extraction"
    out.mkdir(parents=True, exist_ok=True)
    if "csv" in a.formats:
        (out / "extraction_csv.zip").write_bytes(to_csv_zip(payload["data"]))
    if "xlsx" in a.formats:
        (out / "extraction.xlsx").write_bytes(to_excel(payload))
    if "json" in a.formats:
        (out / "extraction.json").write_bytes(to_json(payload))
    print(payload["metadata"]["scope"], payload["metadata"]["counts"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
