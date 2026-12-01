import io
import json
import zipfile
from pathlib import Path

import pytest
from openpyxl import load_workbook

from export.exporters import to_csv, to_csv_zip, to_excel, to_json
from models.index import ModelIndex
from services.extraction import Scope, extract_scope

FIX = Path(__file__).parent / "fixtures" / "sample_model_synthetic.json"


@pytest.fixture(scope="module")
def idx():
    return ModelIndex(json.loads(FIX.read_text()))


def names(rows):
    return {r["name"] for r in rows}


def test_model_scope_counts(idx):
    p = extract_scope(idx, ["parts", "ports", "connectors", "exchanges", "packages"])
    c = p["metadata"]["counts"]
    assert c["connectors"] == 3 and c["exchanges"] == 1 and c["packages"] == 1
    assert p["metadata"]["unresolved_connectors"] == 1      # c2 a une extremite non resolue


def test_package_scope(idx):
    p = extract_scope(idx, ["parts", "connectors"], Scope("package", "pkg"))
    assert {"system", "sensor1", "ctrl"} <= names(p["data"]["parts"])
    assert "Sensor" not in names(p["data"]["parts"])        # la definition est hors du package (fixture)


def test_part_scope_with_and_without_descendants(idx):
    full = extract_scope(idx, ["parts", "ports"], Scope("part", "sensor1"))
    assert names(full["data"]["parts"]) == {"sensor1"}
    assert {r["name"] for r in full["data"]["ports"]} == {"dataOut"}
    sysd = extract_scope(idx, ["parts"], Scope("part", "sys", True))
    assert {"system", "sensor1", "ctrl"} == names(sysd["data"]["parts"])
    # sans descendants : seuls les elements directement contenus dans le package
    direct = extract_scope(idx, ["parts"], Scope("package", "pkg", False))
    assert names(direct["data"]["parts"]) == {"system"}


def test_connector_in_part_scope_via_endpoint(idx):
    p = extract_scope(idx, ["connectors", "exchanges"], Scope("part", "sensor1"))
    assert {"c1", "flow1"} <= names(p["data"]["connectors"])


def test_unknown_dataset_rejected(idx):
    with pytest.raises(ValueError):
        extract_scope(idx, ["nope"])


def test_csv_bom_and_flattening():
    raw = to_csv([{"a": ["x", "y"], "b": {"k": 1}, "c": None}])
    assert raw.startswith(b"\xef\xbb\xbf") and b"x; y" in raw


def test_csv_zip_and_json(idx):
    p = extract_scope(idx, ["parts", "ports"])
    z = zipfile.ZipFile(io.BytesIO(to_csv_zip(p["data"])))
    assert sorted(z.namelist()) == ["parts.csv", "ports.csv"]
    assert json.loads(to_json(p))["metadata"]["scope"] == "modele complet"


def test_excel_sheets_and_content(idx):
    p = extract_scope(idx, ["parts", "connectors", "exchanges"])
    wb = load_workbook(io.BytesIO(to_excel(p)))
    assert wb.sheetnames == ["Metadonnees", "Parts", "Connecteurs", "Echanges"]
    ws = wb["Echanges"]
    header = [c.value for c in ws[1]]
    assert "source_port_name" in header and ws.freeze_panes == "A2"
    assert ws.max_row == 2                                   # en-tete + 1 echange resolu
