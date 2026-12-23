from pathlib import Path

from nature.sources.http import RecordedTransport
from nature.sources.taxref import french_name
from nature.sources.wikidata import ExternalIds, external_ids

FIXTURES = Path(__file__).parent / "fixtures" / "http"
QUERCUS_ROBUR, ERITHACUS_RUBECULA, BELLIS_PERENNIS = 56133, 13094, 55563
IDS = [QUERCUS_ROBUR, ERITHACUS_RUBECULA, BELLIS_PERENNIS]  # l'appel exact enregistré
ROBUR_TAXREF = 116759


class SpyTransport:
    def __init__(self, bindings=None, payload=None):
        self.calls = []
        self._bindings = bindings or []
        self._payload = payload

    def get_json(self, url, params=None, headers=None):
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
