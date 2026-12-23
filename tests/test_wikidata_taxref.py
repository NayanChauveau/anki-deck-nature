import io
import urllib.error
from pathlib import Path

import pytest

from nature.sources.http import NetworkError, RecordedTransport
from nature.sources.taxref import TaxrefMissing, french_name
from nature.sources.wikidata import ENDPOINT, FALLBACK, ExternalIds, external_ids

FIXTURES = Path(__file__).parent / "fixtures" / "http"
QUERCUS_ROBUR, ERITHACUS_RUBECULA, BELLIS_PERENNIS = 56133, 13094, 55563
IDS = [QUERCUS_ROBUR, ERITHACUS_RUBECULA, BELLIS_PERENNIS]  # l'appel exact enregistré
ROBUR_TAXREF = 116759


class SpyTransport:
    def __init__(self, bindings=None, payload=None):
        self.calls = []
        self._bindings = bindings or []
        self._payload = payload

    def get_json(self, url, params=None, headers=None, retries=None):
        self.calls.append((url, dict(params or {}), dict(headers or {})))
        if self._payload is not None:
            return self._payload
        return {"results": {"bindings": self._bindings}}

    def head(self, url):
        return 200


def binding(inat, item, gbif=None, taxref=None):
    row = {
        "item": {"value": f"http://www.wikidata.org/entity/{item}"},
        "inat": {"value": str(inat)},
    }
    if gbif is not None:
        row["gbif"] = {"value": str(gbif)}
    if taxref is not None:
        row["taxref"] = {"value": str(taxref)}
    return row


def test_external_ids_recorded_gives_integer_gbif_and_taxref():
    ids = external_ids(RecordedTransport(FIXTURES), IDS)
    robur = ids[QUERCUS_ROBUR]
    assert robur.wikidata == "Q165145"
    assert isinstance(robur.gbif, int) and isinstance(robur.taxref, int)
    assert robur.taxref == ROBUR_TAXREF
    assert set(ids) == set(IDS)


def test_french_name_recorded_takes_first_name():
    assert french_name(RecordedTransport(FIXTURES), ROBUR_TAXREF) == "Chêne pédonculé"


def test_unknown_inat_id_gives_empty_external_ids():
    assert external_ids(SpyTransport(), [999]) == {999: ExternalIds(None, None, None)}


def test_external_ids_sends_sparql_get_with_accept_header():
    spy = SpyTransport()
    external_ids(spy, [5, 7])
    url, params, headers = spy.calls[0]
    assert url == "https://qlever.dev/api/wikidata"
    assert "P3151" in params["query"] and "P846" in params["query"] and "P3186" in params["query"]
    assert '"5"' in params["query"] and '"7"' in params["query"]
    assert headers["Accept"] == "application/sparql-results+json"


def test_external_ids_batches_by_200():
    spy = SpyTransport()
    external_ids(spy, list(range(1, 451)))
    assert len(spy.calls) == 3


def test_duplicate_items_prefer_the_one_with_gbif():
    spy = SpyTransport([binding(5, "Q1", taxref=10), binding(5, "Q9", gbif=77, taxref=11)])
    assert external_ids(spy, [5])[5] == ExternalIds("Q9", 77, 11)


def test_duplicate_items_without_gbif_take_smallest_qid_numerically():
    spy = SpyTransport([binding(5, "Q100"), binding(5, "Q20")])
    assert external_ids(spy, [5])[5].wikidata == "Q20"


def test_item_with_several_values_keeps_smallest():
    spy = SpyTransport([binding(5, "Q1", gbif=30, taxref=9), binding(5, "Q1", gbif=20, taxref=12)])
    assert external_ids(spy, [5])[5] == ExternalIds("Q1", 20, 9)


def test_french_name_requests_hal_json_and_handles_missing_field():
    spy = SpyTransport(payload={"id": 1, "frenchVernacularName": None})
    assert french_name(spy, 1) is None
    url, _, headers = spy.calls[0]
    assert url == "https://taxref.mnhn.fr/api/taxa/1"
    assert headers["Accept"] == "application/hal+json;version=1"
    assert french_name(SpyTransport(payload={"id": 1}), 1) is None


def http_error(code):
    cause = urllib.error.HTTPError("https://x", code, "err", {}, io.BytesIO(b""))
    error = NetworkError(f"https://x : {code}")
    error.__cause__ = cause
    return error


class FailingFirst(SpyTransport):
    """Le premier point d'accès échoue (après les reprises du transport)."""

    def __init__(self, failure, bindings=None):
        super().__init__(bindings)
        self.failure = failure

    def get_json(self, url, params=None, headers=None, retries=None):
        if url == ENDPOINT:
            self.calls.append((url, dict(params or {}), dict(headers or {})))
            raise self.failure
        return super().get_json(url, params, headers, retries)


@pytest.mark.parametrize("code", [429, 503])
def test_external_ids_fall_back_to_wikidata_query_service(code):
    spy = FailingFirst(http_error(code), [binding(5, "Q1", gbif=2, taxref=3)])
    assert external_ids(spy, [5])[5] == ExternalIds("Q1", 2, 3)
    (first, _, _), (second, params, headers) = spy.calls
    assert first == ENDPOINT and second == FALLBACK == "https://query.wikidata.org/sparql"
    assert spy.calls[0][1] == params  # même requête
    assert headers["Accept"] == "application/sparql-results+json"


def test_qlever_is_tried_with_at_most_one_retry_and_the_fallback_with_the_default():
    seen = {}

    class Recording(SpyTransport):
        def get_json(self, url, params=None, headers=None, retries=None):
            seen[url] = retries
            if url == ENDPOINT:
                raise http_error(429)
            return super().get_json(url, params, headers, retries)

    external_ids(Recording(), [5])
    assert seen[ENDPOINT] == 1
    assert seen[FALLBACK] is None


def test_external_ids_fall_back_when_qlever_is_unreachable():
    spy = FailingFirst(NetworkError("https://qlever.dev : timed out"))
    assert external_ids(spy, [5]) == {5: ExternalIds(None, None, None)}
    assert [url for url, _, _ in spy.calls] == [ENDPOINT, FALLBACK]


def test_external_ids_raise_when_both_endpoints_fail():
    class Down(SpyTransport):
        def get_json(self, url, params=None, headers=None, retries=None):
            raise http_error(429)

    with pytest.raises(NetworkError):
        external_ids(Down(), [5])


def test_french_name_of_an_id_unknown_to_taxref_raises_taxref_missing():
    class Gone(SpyTransport):
        def get_json(self, url, params=None, headers=None, retries=None):
            raise http_error(404)

    with pytest.raises(TaxrefMissing, match="116744"):
        french_name(Gone(), 116744)


def test_french_name_lets_other_failures_through():
    class Down(SpyTransport):
        def get_json(self, url, params=None, headers=None, retries=None):
            raise http_error(503)

    with pytest.raises(NetworkError) as raised:
        french_name(Down(), 1)
    assert not isinstance(raised.value, TaxrefMissing)
