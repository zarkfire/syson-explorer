import json
from pathlib import Path

import pytest

from extractors.connectors import ConnectorExtractor
from extractors.parts import PartExtractor
from extractors.ports import PortExtractor
from models.index import ModelIndex
from services.exchanges import connectors_of_part, exchanges_between

FIX = Path(__file__).parent / "fixtures" / "sample_model_synthetic.json"


@pytest.fixture(scope="module")
def idx():
    return ModelIndex(json.loads(FIX.read_text()))


def by_name(rows, name):
    return next(r for r in rows if r["name"] == name)


def test_parts_usage_vs_definition(idx):
    rows = PartExtractor().extract(idx)
    assert by_name(rows, "Sensor")["kind"] == "definition"
    s1 = by_name(rows, "sensor1")
    assert s1["kind"] == "usage" and s1["typed_by"] == "Sensor"
    assert s1["owner_name"] == "system"          # le Membership est transparent
    assert s1["path"].endswith("system::sensor1")
    # A typing relationship points to a classifier; it does not own it.
    assert idx.real_parent("sensorDef") is None
    assert all(c["@id"] != "sensorDef" for c in idx.children("sensor1"))


def test_ports_own_and_inherited(idx):
    rows = PortExtractor().extract(idx)
    inh = [r for r in rows if r["owner_name"] == "sensor1"]
    assert inh and inh[0]["origin"] == "definition:Sensor" and inh[0]["direction"] == "out"
    di = [r for r in rows if r["name"] == "dataIn"][0]
    assert di["conjugated"] is True
    assert inh[0]["port_type"] == "DataPort"
    assert inh[0]["conjugated"] == "non renseigne"   # jamais invente


def test_connector_chain_resolution(idx):
    c1 = by_name(ConnectorExtractor().extract(idx), "c1")
    assert (c1["source_part_name"], c1["source_port_name"]) == ("sensor1", "dataOut")
    assert (c1["target_part_name"], c1["target_port_name"]) == ("ctrl", "dataIn")
    assert c1["item"] == "Temperature" and c1["directed"] is False
    assert c1["semantic_kind"] == "connection" and len(c1["ends"]) == 2


def test_unresolved_end_is_flagged_not_invented(idx):
    c2 = by_name(ConnectorExtractor().extract(idx), "c2")
    assert c2["directed"] is True
    assert c2["source_part_name"] == "ctrl"           # port direct, part = parent reel
    assert c2["target_resolved"] is False and "introuvable" in c2["target_note"]
    assert c2["item"] == "non renseigne"


def test_exchanges_between_parts(idx):
    ids = {r["name"]: r["id"] for r in PartExtractor().extract(idx)}
    ab = exchanges_between(idx, ids["sensor1"], ids["ctrl"])
    assert [r["name"] for r in ab] == ["flow1"] and ab[0]["orientation"] == "A->B"
    ba = exchanges_between(idx, ids["ctrl"], ids["sensor1"])
    assert ba[0]["orientation"] == "B->A"
    assert exchanges_between(idx, ids["sensor1"], ids["sensor1"]) == []


def test_structural_connection_is_not_reported_as_exchange(idx):
    ids = {r["name"]: r["id"] for r in PartExtractor().extract(idx)}
    assert exchanges_between(idx, ids["sensor1"], ids["ctrl"])[0]["name"] != "c1"


def test_nary_connector_keeps_all_ends_without_fake_binary_exchange(idx):
    import copy
    from extractors.connectors import ConnectorExtractor

    elements = copy.deepcopy(idx.elements)
    elements.append({"@id": "nary", "@type": "ConnectionUsage", "connectorEnd": [
        {"@id": "c1e1"}, {"@id": "c1e2"}, {"@id": "c2e1"}]})
    row = next(r for r in ConnectorExtractor().extract(ModelIndex(elements)) if r["id"] == "nary")
    assert row["n_ends"] == 3 and len(row["ends"]) == 3
    assert "source_part_id" not in row and "target_part_id" not in row


def test_descendants_matching(idx):
    ids = {r["name"]: r["id"] for r in PartExtractor().extract(idx)}
    # system contient sensor1 : l'echange sensor1<->ctrl est interne a system
    assert len(connectors_of_part(idx, ids["system"], include_descendants=True)) >= 1
    assert connectors_of_part(idx, ids["system"], include_descendants=False) == []
