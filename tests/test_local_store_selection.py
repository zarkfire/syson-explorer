import json

import pytest

from services.local_store import DEFAULT_SET, LocalStore
from services.selection import OPERATIONS, difference, intersection, members, symmetric_difference, union


def test_set_operations_keep_order_and_drop_duplicates():
    a, b = ["1", "2", "2", "3"], ["3", "4", "1"]
    assert union(a, b) == ["1", "2", "3", "4"]
    assert intersection(a, b) == ["1", "3"]
    assert difference(a, b) == ["2"]
    assert symmetric_difference(a, b) == ["2", "4"]
    assert set(OPERATIONS) == {"union", "intersection", "difference (A sans B)", "difference symetrique"}


def test_store_persists_between_sessions(tmp_path):
    s = LocalStore("p1", tmp_path)
    assert s.add_to_set(DEFAULT_SET, ["a", "b", "a"]) == 2 and s.add_to_set(DEFAULT_SET, ["b", "c"]) == 1
    s.annotate("a", "anomalie", ["urgent", " urgent ", ""], "  a revoir ")
    s.save_query("q", {"criteria": []})
    again = LocalStore("p1", tmp_path)
    assert again.set_ids(DEFAULT_SET) == ["a", "b", "c"]
    assert again.annotation("a")["tags"] == ["urgent"] and again.annotation("a")["comment"] == "a revoir"
    assert again.queries["q"] == {"criteria": []}
    assert LocalStore("autre", tmp_path).sets == {}                     # un dossier par projet


def test_remove_and_delete(tmp_path):
    s = LocalStore("p", tmp_path)
    s.put_set("x", ["a", "b"]); s.remove_from_set("x", ["a"]); assert s.set_ids("x") == ["b"]
    s.delete_set("x"); assert "x" not in LocalStore("p", tmp_path).sets
    s.annotate("e", "valide"); s.annotate("e", "", [], "")              # annotation vide = suppression
    assert s.annotation("e") is None


def test_validation_errors(tmp_path):
    s = LocalStore("p", tmp_path)
    with pytest.raises(ValueError):
        s.annotate("e", "statut-bidon")
    with pytest.raises(ValueError):
        s.put_set("  ", [])
    with pytest.raises(ValueError):
        s.save_query("", {})


def test_corrupted_file_is_set_aside_not_fatal(tmp_path):
    s = LocalStore("p", tmp_path)
    s.put_set("x", ["a"])
    (tmp_path / "p" / "sets.json").write_text("{pas du json", encoding="utf-8")
    again = LocalStore("p", tmp_path)
    assert again.sets == {} and (tmp_path / "p" / "sets.corrupt").exists()


@pytest.mark.parametrize("pid", ["../../etc/passwd", "..", ".", "a/b\\c", "", "/abs/olu"])
def test_dangerous_project_id_cannot_escape_directory(tmp_path, pid):
    s = LocalStore(pid, tmp_path)
    s.put_set("x", ["a"])
    assert s.dir.parent == tmp_path and s.dir.name not in ("", ".", "..")
    assert (s.dir / "sets.json").is_file()


def test_members_flag_missing_elements():
    from models.index import ModelIndex
    idx = ModelIndex([{"@id": "a", "@type": "PartUsage", "declaredName": "A"}])
    rows = members(idx, ["a", "zzz"])
    assert rows[0]["present"] and rows[0]["nom"] == "A"
    assert not rows[1]["present"] and rows[1]["nom"] == "(absent du modele)"


def test_in_memory_store_writes_nothing(tmp_path):
    s = LocalStore("p", tmp_path, persist=False)
    s.put_set("x", ["a"]); s.annotate("a", "valide")
    assert not (tmp_path / "p").exists()
    assert json.dumps(s.sets)
