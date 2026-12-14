import pytest
import responses

from api.client import SysonClient
from api.errors import SysonConnectionError, SysonHttpError
from config.settings import Settings

BASE = "http://syson.test"
API = BASE + "/api/rest"


@pytest.fixture
def client():
    c = SysonClient(Settings(base_url=BASE, timeout=2))
    c._sleep = lambda _s: None          # pas d'attente reelle entre les nouvelles tentatives
    return c


@responses.activate
def test_list_projects(client):
    responses.get(API + "/projects", json=[{"@id": "p1", "name": "Batmobile"}])
    assert client.list_projects()[0]["name"] == "Batmobile"


@responses.activate
def test_cache_avoids_second_call(client):
    responses.get(API + "/projects", json=[])
    client.list_projects()
    client.list_projects()
    assert len(responses.calls) == 1
    client.clear_cache()
    client.list_projects()
    assert len(responses.calls) == 2


@responses.activate
def test_pagination_follows_link_header(client):
    responses.get(API + "/projects", json=[{"@id": "a"}],
                  headers={"Link": f'<{API}/projects?page=2>; rel="next"'})
    responses.get(API + "/projects?page=2", json=[{"@id": "b"}])
    assert [p["@id"] for p in client.list_projects()] == ["a", "b"]


@responses.activate
def test_elements_use_commit_from_api(client):
    responses.get(API + "/projects/p1/commits", json=[{"@id": "c1"}])
    responses.get(API + "/projects/p1/commits/c1/elements", json=[{"@id": "e1", "@type": "PartUsage"}])
    assert client.list_elements("p1")[0]["@type"] == "PartUsage"


@responses.activate
def test_http_error_is_explicit(client):
    responses.get(API + "/projects", status=404)
    with pytest.raises(SysonHttpError) as ei:
        client.list_projects()
    assert "404" in str(ei.value)


@responses.activate
def test_connection_error(client):
    import requests
    responses.get(API + "/projects", body=requests.ConnectionError())
    with pytest.raises(SysonConnectionError):
        client.list_projects()


def test_bearer_header():
    c = SysonClient(Settings(base_url=BASE, auth_mode="bearer", token="abc"))
    assert c.session.headers["Authorization"] == "Bearer abc"


@responses.activate
def test_pagination_refuses_foreign_origin_without_leaking_credentials():
    responses.get(API + "/projects", json=[{"@id": "a"}],
                  headers={"Link": '<http://evil.test/steal>; rel="next"'})
    c = SysonClient(Settings(base_url=BASE, timeout=2, auth_mode="bearer", token="SECRET"))
    with pytest.raises(SysonConnectionError):
        c.list_projects()
    assert len(responses.calls) == 1


@responses.activate
def test_pagination_refuses_link_outside_api_path():
    responses.get(API + "/projects", json=[{"@id": "a"}],
                  headers={"Link": f'<{BASE}/autre/projects?page=2>; rel="next"'})
    with pytest.raises(SysonConnectionError):
        SysonClient(Settings(base_url=BASE, timeout=2)).list_projects()
    assert len(responses.calls) == 1


@responses.activate
def test_pagination_accepts_relative_link_on_same_api(client):
    responses.get(API + "/projects", json=[{"@id": "a"}],
                  headers={"Link": '</api/rest/projects?page=2>; rel="next"'})
    responses.get(API + "/projects?page=2", json=[{"@id": "b"}])
    assert [p["@id"] for p in client.list_projects()] == ["a", "b"]
