"""Sonde, CLI d'extraction et enregistrement de fixtures, testes contre un faux serveur HTTP."""
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest
from openpyxl import load_workbook

import extract_cli
import probe_api
import record_fixture


def run(main, monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["prog", *args])
    return main()


def test_probe_writes_raw_json(fake_syson, monkeypatch, tmp_path, capsys):
    out = tmp_path / "probe"
    assert run(probe_api.main, monkeypatch, "--url", fake_syson, "--out", str(out)) == 0
    assert {"projects.json", "commits.json", "type_counts.json", "sample_PartUsage.json",
            "sample_ConnectionUsage.json"} <= {p.name for p in out.iterdir()}
    assert json.loads((out / "type_counts.json").read_text())["PartUsage"] == 3
    assert "KO" in capsys.readouterr().out          # /roots absent du faux serveur : signale, pas fatal


def test_extract_cli_writes_all_formats(fake_syson, monkeypatch, tmp_path):
    out = tmp_path / "x"
    assert run(extract_cli.main, monkeypatch, "--url", fake_syson, "--out", str(out),
               "--datasets", "parts", "exchanges", "type:ItemDefinition") == 0
    names = zipfile.ZipFile(out / "extraction_csv.zip").namelist()
    assert sorted(names) == ["exchanges.csv", "parts.csv", "type_ItemDefinition.csv"]
    assert "Echanges" in load_workbook(io.BytesIO((out / "extraction.xlsx").read_bytes())).sheetnames
    payload = json.loads((out / "extraction.json").read_text(encoding="utf-8"))
    assert payload["metadata"]["counts"]["parts"] == 4


def test_extract_cli_part_scope(fake_syson, monkeypatch, tmp_path):
    out = tmp_path / "x"
    run(extract_cli.main, monkeypatch, "--url", fake_syson, "--out", str(out), "--formats", "json",
        "--datasets", "parts", "--scope-kind", "part", "--scope-id", "sensor1")
    names = [r["name"] for r in json.loads((out / "extraction.json").read_text())["data"]["parts"]]
    assert names == ["sensor1"]


@pytest.mark.parametrize("main,extra", [(probe_api.main, []), (extract_cli.main, []),
                                        (record_fixture.main, ["--name", "x"])])
def test_tools_fail_cleanly_when_server_is_down(main, extra, monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("SYSON_RETRIES", "0")
    monkeypatch.chdir(tmp_path)                       # les defauts ecrivent dans le dossier courant
    assert run(main, monkeypatch, "--url", "http://127.0.0.1:1", *extra) == 1
    assert "Erreur" in capsys.readouterr().out
    assert not [p for p in tmp_path.iterdir() if p.name != "logs"]     # aucun dossier de sortie parasite


def test_record_fixture_anonymizes_and_replays(fake_syson, monkeypatch, tmp_path):
    out = tmp_path / "real"
    assert run(record_fixture.main, monkeypatch, "--url", fake_syson, "--name", "demo",
               "--out-dir", str(out)) == 0
    text = (out / "demo.json").read_text(encoding="utf-8")
    for secret in ("sensor1", "ctrl", "Temperature", "dataOut"):
        assert secret not in text.replace('"@id": "' + secret + '"', "")   # les @id sont conserves
    from extractors.base import cached_rows
    from models.index import ModelIndex
    original = ModelIndex(json.loads(
        (Path(__file__).parent / "fixtures" / "sample_model_synthetic.json").read_text()))
    anon = ModelIndex(json.loads(text))
    for key in ("parts", "ports", "connectors"):                       # meme structure analysee
        assert len(cached_rows(anon, key)) == len(cached_rows(original, key))


def test_record_fixture_keep_names(fake_syson, monkeypatch, tmp_path):
    run(record_fixture.main, monkeypatch, "--url", fake_syson, "--name", "demo", "--keep-names",
        "--out-dir", str(tmp_path))
    assert "sensor1" in (tmp_path / "demo.json").read_text(encoding="utf-8")


def test_anonymize_is_stable_and_keeps_references():
    els = [{"@id": "a", "@type": "PartUsage", "declaredName": "Secret", "owner": {"@id": "b"}},
           {"@id": "b", "@type": "PartUsage", "declaredName": "Secret", "qualifiedName": "X::Secret"}]
    out = record_fixture.anonymize(els)
    assert out[0]["declaredName"] == out[1]["declaredName"] == "PartUsage_1"
    assert out[0]["owner"] == {"@id": "b"} and out[0]["@id"] == "a" and els[0]["declaredName"] == "Secret"
