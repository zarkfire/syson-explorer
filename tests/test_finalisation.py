import io
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from config import schema
from export.exporters import safe_name, to_csv_zip, to_excel
from extractors.base import cached_rows
from extractors.connectors import ConnectorExtractor
from models.index import ModelIndex
from services.diagnostics import diagnose
from services.extraction import extract_scope

FIX = Path(__file__).parent / "fixtures" / "sample_model_synthetic.json"


@pytest.fixture
def elements():
    return json.loads(FIX.read_text())


@pytest.fixture(autouse=True)
def _reset_schema():
    yield
    schema.reload()           # revient aux valeurs par defaut apres chaque test


def test_schema_override_renames_fields(elements, tmp_path):
    for e in elements:                                   # le serveur "reel" appelle le champ autrement
        if "connectorEnd" in e:
            e["ends"] = e.pop("connectorEnd")
    assert all(r["n_ends"] == 0 for r in ConnectorExtractor().extract(ModelIndex(elements)))
    f = tmp_path / "ov.json"
    f.write_text(json.dumps({"+connector_end_keys": ["ends"]}))
    schema.reload(f)
    rows = ConnectorExtractor().extract(ModelIndex(elements))
    assert {r["name"]: r["end1_part_name"] for r in rows}["c1"] == "sensor1"


def test_schema_plus_extends_dict(tmp_path):
    f = tmp_path / "ov.json"
    f.write_text(json.dumps({"+generic_datasets": {"verifs": ["VerificationCaseUsage"]},
                             "+connector_types": ["MyConn"]}))
    schema.reload(f)
    assert "verifs" in schema.get("generic_datasets") and "requirements" in schema.get("generic_datasets")
    assert "MyConn" in schema.get("connector_types") and "ConnectionUsage" in schema.get("connector_types")


def test_diagnose_reports_dangling_and_unresolved(elements):
    rep = diagnose(ModelIndex(elements))
    msgs = " | ".join(f["message"] for f in rep["findings"])
    assert any(d["field"] == "referencedFeature" and d["count"] == 1 for d in rep["dangling_references"])
    assert "entierement resolu" in msgs and "non resolue" in msgs
    assert rep["type_counts"]["PartUsage"] == 3
    assert "connectorEnd" in rep["keys_by_type"]["ConnectionUsage"]
    assert "samples" not in rep
    assert {s["@type"] for s in diagnose(ModelIndex(elements), True)["samples"]} >= {"PartUsage", "ConnectionUsage"}


def test_diagnose_detects_unknown_connector_type_and_empty(elements):
    for e in elements:
        if e["@type"] in ("ConnectionUsage", "FlowConnectionUsage"):
            e["@type"] = "MysteryConnectionUsage"
    msgs = " ".join(f["message"] for f in diagnose(ModelIndex(elements))["findings"])
    assert "MysteryConnectionUsage" in msgs
    assert diagnose(ModelIndex([]))["findings"][0]["level"] == "error"


def test_generic_and_free_type_datasets(elements):
    elements.append({"@id": "r1", "@type": "RequirementUsage", "declaredName": "REQ-1"})
    idx = ModelIndex(elements)
    p = extract_scope(idx, ["requirements", "type:ItemDefinition"])
    assert [r["name"] for r in p["data"]["requirements"]] == ["REQ-1"]
    assert [r["name"] for r in p["data"]["type:ItemDefinition"]] == ["Temperature"]


def test_excel_and_zip_handle_free_type_names(elements):
    idx = ModelIndex(elements)
    p = extract_scope(idx, ["type:PortDefinition", "type:ItemDefinition", "parts"])
    wb = load_workbook(io.BytesIO(to_excel(p)))
    assert all(":" not in n for n in wb.sheetnames) and len(set(wb.sheetnames)) == len(wb.sheetnames)
    import zipfile
    names = zipfile.ZipFile(io.BytesIO(to_csv_zip(p["data"]))).namelist()
    assert "type_PortDefinition.csv" in names


def test_safe_name_and_unique_sheets():
    assert safe_name('a:b/c\\d?e*f[g]h') == "a_b_c_d_e_f_g_h"


def test_cached_rows_is_memoized(elements):
    idx = ModelIndex(elements)
    assert cached_rows(idx, "parts") is cached_rows(idx, "parts")


def test_unknown_dataset_still_rejected(elements):
    with pytest.raises(ValueError):
        extract_scope(ModelIndex(elements), ["nope"])


def test_n2_matrix(elements):
    from services.exchanges import n2_matrix
    m = n2_matrix(cached_rows(ModelIndex(elements), "connectors"))
    # c1 n'est pas oriente : compte dans les deux sens ; c2 (non resolu) est exclu
    assert m.loc["sensor1", "ctrl"] == 1 and m.loc["ctrl", "sensor1"] == 1
    assert n2_matrix([]).empty


def test_selection_scope_and_annotations(elements):
    from services.extraction import Scope
    idx = ModelIndex(elements)
    sel = extract_scope(idx, ["parts", "ports"], Scope("selection", element_ids=("sensor1", "ctrl")))
    assert {r["name"] for r in sel["data"]["parts"]} == {"sensor1", "ctrl"}
    assert sel["metadata"]["scope"] == "selection de 2 element(s)"
    direct = extract_scope(idx, ["parts"], Scope("selection", element_ids=("sys",), include_descendants=False))
    assert {r["name"] for r in direct["data"]["parts"]} == {"system", "sensor1", "ctrl"}
    empty = extract_scope(idx, ["parts"], Scope("selection", element_ids=()))
    assert empty["data"]["parts"] == []                                   # jamais "tout" par erreur

    ann = {"sensor1": {"status": "anomalie", "tags": ["a", "b"], "comment": "voir"}}
    p = extract_scope(idx, ["parts"], annotations=ann)
    row = next(r for r in p["data"]["parts"] if r["id"] == "sensor1")
    assert (row["annotation_status"], row["annotation_tags"], row["annotation_comment"]) == ("anomalie", "a; b", "voir")
    assert next(r for r in p["data"]["parts"] if r["id"] == "ctrl")["annotation_status"] == ""
    assert p["metadata"]["local_annotations_included"] is True
    assert "annotation_status" not in cached_rows(idx, "parts")[0]          # cache non pollue
    assert "annotation_status" not in extract_scope(idx, ["parts"])["data"]["parts"][0]
