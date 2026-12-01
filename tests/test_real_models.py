"""Rejoue des invariants sur chaque export reel depose dans tests/fixtures/real/*.json (s'il y en a)."""
import io
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from export.exporters import to_csv_zip, to_excel, to_json
from extractors.base import cached_rows
from models.index import ModelIndex
from services.diagnostics import diagnose
from services.extraction import available_datasets, extract_scope

REAL = sorted((Path(__file__).parent / "fixtures" / "real").glob("*.json"))


@pytest.fixture(params=REAL or [None], ids=lambda p: p.stem if p else "aucun-export-reel")
def model(request):
    if request.param is None:
        pytest.skip("aucun export reel dans tests/fixtures/real/ (voir record_fixture.py)")
    return ModelIndex(json.loads(request.param.read_text(encoding="utf-8")))


def test_every_dataset_extracts_without_error(model):
    payload = extract_scope(model, available_datasets())
    assert all(isinstance(rows, list) for rows in payload["data"].values())


def test_connector_rows_are_consistent(model):
    for r in cached_rows(model, "connectors"):
        assert isinstance(r["end1_resolved"], bool) if "end1_resolved" in r else r["n_ends"] < 1
        for side in ("end1", "end2"):
            if r.get(f"{side}_resolved"):
                assert r.get(f"{side}_part_id") in model.by_id        # jamais un id invente
        assert r["sens"] in ("non defini",) or r["directed"]


def test_hierarchy_has_no_dangling_owner(model):
    for r in cached_rows(model, "parts"):
        assert r["owner_id"] is None or r["owner_id"] in model.by_id


def test_diagnostic_and_exports_work(model):
    rep = diagnose(model)
    assert rep["n_elements"] == len(model.elements) and rep["findings"]
    payload = extract_scope(model, ["parts", "ports", "connectors", "exchanges"])
    assert load_workbook(io.BytesIO(to_excel(payload))).sheetnames[0] == "Metadonnees"
    assert to_csv_zip(payload["data"]) and json.loads(to_json(payload))["metadata"]
