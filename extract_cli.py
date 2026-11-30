"""Extraction en ligne de commande : parts, ports, connecteurs -> CSV dans ./extract_output."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

import extractors.connectors, extractors.parts, extractors.ports  # noqa: F401  (enregistrement)
from api.client import SysonClient
from config.settings import Settings
from extractors.base import REGISTRY
from models.index import ModelIndex


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url")
    ap.add_argument("--project")
    ap.add_argument("--out", default="extract_output")
    a = ap.parse_args()
    s = Settings.from_env()
    if a.url:
        s.base_url = a.url
    c = SysonClient(s)
    pid = a.project or c.list_projects()[0]["@id"]
    idx = ModelIndex(c.list_elements(pid))
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    for key, ex in REGISTRY.items():
        rows = ex.extract(idx)
        pd.DataFrame(rows).to_csv(out / f"{key}.csv", index=False, encoding="utf-8-sig")
        print(f"{key}: {len(rows)} ligne(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
