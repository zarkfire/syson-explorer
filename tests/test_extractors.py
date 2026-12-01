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
    assert (c1["end1_part_name"], c1["end1_port_name"]) == ("sensor1", "dataOut")
    assert (c1["end2_part_name"], c1["end2_port_name"]) == ("ctrl", "dataIn")
    assert c1["item"] == "Temperature" and c1["directed"] is False


def test_unresolved_end_is_flagged_not_invented(idx):
    c2 = by_name(ConnectorExtractor().extract(idx), "c2")
    assert c2["directed"] is True
    assert c2["end1_part_name"] == "ctrl"           # port direct, part = parent reel
    assert c2["end2_resolved"] is False and "introuvable" in c2["end2_note"]
    assert c2["item"] == "non renseigne"


def test_exchanges_between_parts(idx):
    ids = {r["name"]: r["id"] for r in PartExtractor().extract(idx)}
    ab = exchanges_between(idx, ids["sensor1"], ids["ctrl"])
    # c1 est une ConnectionUsage : aucun sens defini -> on n'affiche pas de sens
    assert [r["name"] for r in ab] == ["c1"] and ab[0]["orientation"] == "non oriente"
    ba = exchanges_between(idx, ids["ctrl"], ids["sensor1"])
    assert ba[0]["orientation"] == "non oriente"
    assert exchanges_between(idx, ids["sensor1"], ids["sensor1"]) == []


def test_descendants_matching(idx):
    ids = {r["name"]: r["id"] for r in PartExtractor().extract(idx)}
    # system contient sensor1 : l'echange sensor1<->ctrl est interne a system
    assert len(connectors_of_part(idx, ids["system"], include_descendants=True)) >= 1
    assert connectors_of_part(idx, ids["system"], include_descendants=False) == []
