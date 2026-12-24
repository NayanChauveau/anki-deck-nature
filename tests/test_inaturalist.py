from pathlib import Path

from nature.sources.http import RecordedTransport
from nature.sources.inaturalist import (
    ALLOWED_LICENSES,
    API,
    Inat,
    InatPhoto,
    _photo,
    _taxon,
    photo_page,
    photo_url,
)

FIXTURES = Path(__file__).parent / "fixtures" / "http"
QUERCUS_ROBUR, ERITHACUS_RUBECULA, BELLIS_PERENNIS = 56133, 13094, 55563
EUROPE = 97391

IDS = [QUERCUS_ROBUR, ERITHACUS_RUBECULA, BELLIS_PERENNIS]  # l'appel exact enregistré
inat = Inat(RecordedTransport(FIXTURES))


class SpyTransport:
    def __init__(self, results=None):
        self.calls = []
        self._results = results or (lambda url, params: [])

    @property
    def urls(self):
        return [url for url, _ in self.calls]

    def get_json(self, url, params=None, headers=None, retries=None):
        self.calls.append((url, dict(params or {})))
        return {"results": self._results(url, params)}

    def head(self, url):
        return 200


def test_taxa_parses_name_rank_family_and_french_name():
    robur = inat.taxa(IDS, "fr")[QUERCUS_ROBUR]
    assert robur.name == "Quercus robur" and robur.rank == "species" and robur.is_active
    assert ("family", "Fagaceae") in [(r, n) for r, n, _, _ in robur.ancestors]
    assert robur.common_name == "chêne pédonculé"
    assert robur.synonym_ids == ()


def test_taxa_ancestors_carry_id_and_common_name():
    robin = inat.taxa(IDS, "en")[ERITHACUS_RUBECULA]
    classes = [a for a in robin.ancestors if a[0] == "class"]
    assert classes == [("class", "Aves", classes[0][2], "Birds")]
    assert isinstance(classes[0][2], int)


def test_taxa_returns_every_requested_taxon():
    names = {t.id: t.name for t in inat.taxa(IDS, "en").values()}
    assert names == {
        QUERCUS_ROBUR: "Quercus robur",
        ERITHACUS_RUBECULA: "Erithacus rubecula",
        BELLIS_PERENNIS: "Bellis perennis",
    }


def test_taxa_keeps_photo_licenses():
    photos = inat.taxa(IDS, "en")[QUERCUS_ROBUR].photos
    assert photos and all(p.license == p.license.lower() for p in photos)
    assert any(p.license in ALLOWED_LICENSES for p in photos)
    assert any(p.license not in ALLOWED_LICENSES for p in photos)  # NC et tous droits réservés
    assert all(p.id and p.ext and p.attribution for p in photos)


def test_photo_url_uses_open_data_bucket():
    photo = InatPhoto(1, "jpg", "cc-by", "a")
    assert photo_url(photo) == "https://inaturalist-open-data.s3.amazonaws.com/photos/1/medium.jpg"
    assert photo_url(photo, "original").endswith("/photos/1/original.jpg")
    assert photo_page(photo) == "https://www.inaturalist.org/photos/1"


def test_species_counts_in_europe():
    counts = inat.species_counts(place_id=EUROPE, taxon_ids=IDS)
    assert counts[ERITHACUS_RUBECULA] > 1000


def test_taxa_batches_by_30():
    spy = SpyTransport()
    Inat(spy).taxa(range(1, 62), "fr")
    sizes = [len(url.rsplit("/", 1)[1].split(",")) for url in spy.urls]
    assert sizes == [30, 30, 1]
    assert spy.calls[0][0] == f"{API}/taxa/" + ",".join(str(i) for i in range(1, 31))
    assert all(params == {"locale": "fr"} for _, params in spy.calls)


def _count_rows(url, params):
    return [{"taxon": {"id": int(i)}, "count": int(i) * 2} for i in params["taxon_id"].split(",")]


def test_species_counts_sends_the_fixed_params_and_omits_introduced():
    spy = SpyTransport(_count_rows)
    Inat(spy).species_counts(place_id=7, taxon_ids=[1, 2])
    assert spy.calls == [
        (
            f"{API}/observations/species_counts",
            {
                "place_id": 7,
                "taxon_id": "1,2",
                "quality_grade": "research",
                "captive": "false",
                "rank": "species",
                "per_page": 500,
            },
        )
    ]


def test_species_counts_introduced_and_per_page():
    spy = SpyTransport(_count_rows)
    Inat(spy).species_counts(place_id=7, taxon_ids=[1], introduced=True, per_page=50)
    params = spy.calls[0][1]
    assert params["introduced"] == "true" and params["per_page"] == 50
    Inat(spy).species_counts(place_id=7, taxon_ids=[1], introduced=False)
    assert "introduced" not in spy.calls[1][1]


def test_species_counts_batches_by_100_and_merges():
    spy = SpyTransport(_count_rows)
    counts = Inat(spy).species_counts(place_id=7, taxon_ids=range(1, 251))
    assert [len(p["taxon_id"].split(",")) for _, p in spy.calls] == [100, 100, 50]
    assert counts == {i: i * 2 for i in range(1, 251)}


def test_taxon_parser_reads_inactive_taxon_with_synonyms():
    taxon = _taxon(
        {
            "id": 5,
            "name": "Old name",
            "rank": "species",
            "is_active": False,
            "current_synonymous_taxon_ids": [999, 1000],
        }
    )
    assert taxon.is_active is False
    assert taxon.synonym_ids == (999, 1000)
    assert taxon.ancestors == () and taxon.photos == () and taxon.common_name is None


def _raw_observation(oid, *photos):
    return {
        "id": oid,
        "photos": [
            {"id": pid, "url": f"https://x/{pid}/square.JPG", "license_code": lic}
            for pid, lic in photos
        ],
    }


def test_taxon_observation_photos_take_the_first_allowed_photo_of_each_observation():
    spy = SpyTransport(
        lambda url, params: [
            _raw_observation(1, (10, "cc-by-nc"), (11, "CC-BY")),
            _raw_observation(2, (20, None)),
            _raw_observation(3, (30, "cc0")),
        ]
    )
    found = Inat(spy).taxon_observation_photos(42)
    assert [(o, p.id, p.license, p.ext) for o, p in found] == [
        (1, 11, "cc-by", "JPG"),
        (3, 30, "cc0", "JPG"),
    ]
    assert len(spy.calls) == 1 and spy.calls[0][0] == f"{API}/observations"


def test_observations_are_read_by_batches_of_thirty():
    spy = SpyTransport(
        lambda url, params: [
            _raw_observation(int(i), (int(i) * 10, "cc0"))
            for i in url.rsplit("/", 1)[-1].split(",")
        ]
    )
    found = Inat(spy).observations(list(range(1, 32)))
    assert len(spy.calls) == 2 and len(found) == 31
    assert found[5][0].id == 50


def test_photo_attribution_whitespace_is_normalised():
    raw_attr = " (c) A\n  B,\t\nC "
    raw = {"id": 1, "url": "x/square.jpg", "license_code": "cc-by", "attribution": raw_attr}
    assert _photo(raw).attribution == "(c) A B, C"


def test_country_total_is_one_cached_request_without_taxon_filter():
    class Totals(SpyTransport):
        def get_json(self, url, params=None, headers=None, retries=None):
            self.calls.append((url, dict(params or {})))
            return {"total_results": 1234, "results": []}

    spy = Totals()
    client = Inat(spy)
    assert client.country_total(6753) == 1234 and client.country_total(6753) == 1234
    assert spy.calls == [
        (
            "https://api.inaturalist.org/v1/observations",
            {"place_id": 6753, "quality_grade": "research", "captive": "false", "per_page": 0},
        )
    ]


def test_photo_extension_comes_from_the_url_and_defaults_to_jpg():
    from nature.sources.inaturalist import _photo

    def ext(url):
        return _photo({"id": 1, "url": url})

    assert ext("https://static.inaturalist.org/photos/1/square.JPG?1234").ext == "JPG"
    assert ext("https://static.inaturalist.org/photos/1/square.png").ext == "png"
    assert ext("https://static.inaturalist.org/photos/1/square.").ext == "jpg"
    assert ext("https://static.inaturalist.org/photos/1/square").ext == "jpg"
    assert ext("https://static.inaturalist.org/photos/1/square?9").ext == "jpg"
