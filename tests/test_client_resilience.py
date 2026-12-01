"""Resilience reseau : nouvelles tentatives, timeouts, reponses non JSON, progression."""
import pytest
import requests
import responses

from api.client import SysonClient
from api.errors import SysonConnectionError, SysonHttpError
from config.settings import Settings

BASE = "http://syson.test"
API = BASE + "/api/rest"


def make(**kw) -> tuple[SysonClient, list[float]]:
    c = SysonClient(Settings(base_url=BASE, timeout=2, **kw))
    waits: list[float] = []
    c._sleep = waits.append
    return c, waits


@responses.activate
def test_retries_transient_5xx_then_succeeds():
    c, waits = make(retries=3, backoff=0.5)
    responses.get(API + "/projects", status=503)
    responses.get(API + "/projects", status=502)
    responses.get(API + "/projects", json=[{"@id": "p1"}])
    assert c.list_projects() == [{"@id": "p1"}]
    assert waits == [0.5, 1.0]                      # backoff exponentiel
    assert c.network_calls == 3


@responses.activate
def test_gives_up_after_retries_with_http_error():
    c, waits = make(retries=2)
    responses.get(API + "/projects", status=503)
    with pytest.raises(SysonHttpError) as e:
        c.list_projects()
    assert e.value.status == 503 and len(responses.calls) == 3 and len(waits) == 2


@responses.activate
@pytest.mark.parametrize("status", [400, 401, 403, 404, 500])
def test_non_transient_errors_are_not_retried(status):
    c, waits = make(retries=3)
    responses.get(API + "/projects", status=status)
    with pytest.raises(SysonHttpError):
        c.list_projects()
    assert len(responses.calls) == 1 and waits == []


@responses.activate
def test_retry_after_header_is_honoured_and_capped():
    c, waits = make(retries=2)
    responses.get(API + "/projects", status=429, headers={"Retry-After": "7"})
    responses.get(API + "/projects", status=503, headers={"Retry-After": "9999"})
    responses.get(API + "/projects", json=[])
    c.list_projects()
    assert waits == [7.0, 30.0]


@responses.activate
def test_timeout_and_connection_errors_are_retried():
    c, waits = make(retries=2)
    responses.get(API + "/projects", body=requests.Timeout())
    responses.get(API + "/projects", body=requests.ConnectionError())
    responses.get(API + "/projects", json=[{"@id": "ok"}])
    assert c.list_projects()[0]["@id"] == "ok" and len(waits) == 2


@responses.activate
def test_timeout_error_message_mentions_attempts():
    c, _ = make(retries=1)
    responses.get(API + "/projects", body=requests.Timeout())
    with pytest.raises(SysonConnectionError, match="2 tentative"):
        c.list_projects()


@responses.activate
def test_availability_check_fails_fast_without_retry():
    c, waits = make(retries=3)
    responses.get(API + "/projects", body=requests.ConnectionError())
    with pytest.raises(SysonConnectionError):
        c.check_availability()
    assert len(responses.calls) == 1 and waits == []


@responses.activate
def test_non_json_response_gives_clear_error():
    c, _ = make()
    responses.get(API + "/projects", body="<html>Please log in</html>", content_type="text/html")
    with pytest.raises(SysonConnectionError, match="non JSON"):
        c.list_projects()


@responses.activate
def test_bulk_loading_uses_long_read_timeout_and_reports_progress():
    c, _ = make(bulk_timeout=90)
    seen: list[int] = []
    responses.get(API + "/projects/p1/commits", json=[{"@id": "p1"}])
    responses.get(API + "/projects/p1/commits/p1/elements", json=[{"@id": "a"}, {"@id": "b"}],
                  headers={"Link": f'<{API}/projects/p1/commits/p1/elements?page=2>; rel="next"'})
    responses.get(API + "/projects/p1/commits/p1/elements?page=2", json=[{"@id": "c"}])
    assert len(c.list_elements("p1", on_page=seen.append)) == 3
    assert seen == [2, 3]
    assert responses.calls[1].request.req_kwargs["timeout"] == (2, 90)      # (connexion, lecture)
    assert responses.calls[0].request.req_kwargs["timeout"] == (2, 2)       # petits appels : court


def test_settings_from_env(monkeypatch):
    for k, v in {"SYSON_RETRIES": "5", "SYSON_BACKOFF": "0.1", "SYSON_BULK_TIMEOUT": "300",
                 "SYSON_CACHE_TTL": "60"}.items():
        monkeypatch.setenv(k, v)
    s = Settings.from_env()
    assert (s.retries, s.backoff, s.bulk_timeout, s.cache_ttl) == (5, 0.1, 300.0, 60.0)
