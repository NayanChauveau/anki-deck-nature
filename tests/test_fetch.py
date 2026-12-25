import io
import urllib.error
from datetime import date
from pathlib import Path

import pytest
import yaml

from nature import fetch as fetch_module
from nature.base.load import load_base
from nature.base.models import (
    Base,
    Catalog,
    Confusion,
    CountryOverrides,
    ObservationPhoto,
    Photo,
    Presence,
    Region,
    Species,
    Taxon,
    Text,
)
from nature.fetch import (
    COMMON_THRESHOLD,
    RELATIVE_SHARE,
    FetchError,
    fetch_catalog,
    load_catalog,
    recountry,
    save_catalog,
)
from nature.sources.http import NetworkError, RecordedTransport

HTTP = Path(__file__).parent / "fixtures" / "http"
FIXTURE_BASE = Path(__file__).parent / "fixtures" / "base"
TODAY = date(2026, 12, 23)
ROBUR = "sp-000001"


class StubTransport:
    """Answers the iNaturalist, Wikidata and TAXREF calls of fetch_catalog from plain dicts."""

    def __init__(self, taxa, counts=None, observations=None, by_id=None, totals=None):
        self.taxa = taxa  # inat id -> raw /taxa result
        self.totals = totals or {}  # place -> research-grade observations, all taxa
        self.by_id = by_id or {}  # observation id -> raw /observations/<id> result
        self.observations = observations or {}  # taxon id -> raw /observations results
        self.counts = counts or {}  # (place, introduced) -> {taxon id: count}
        self.calls = []

    def get_json(self, url, params=None, headers=None, retries=None):
        self.calls.append((url, dict(params or {})))
        if "/taxa/" in url:
            ids = [int(i) for i in url.rsplit("/", 1)[-1].split(",")]
            return {"results": [self.taxa[i] for i in ids]}
        if url.endswith("/v1/observations") and params.get("per_page") == 0:
            assert "taxon_id" not in params
            assert (params["quality_grade"], params["captive"]) == ("research", "false")
            return {"total_results": self.totals.get(params["place_id"], 1_000_000)}
        last = url.rsplit("/", 1)[-1]
        if "/observations/" in url and last.replace(",", "").isdigit():
            ids = [int(i) for i in last.split(",")]
            return {"results": [self.by_id[i] for i in ids if i in self.by_id]}
        if url.endswith("/v1/observations"):
            return {"results": self.observations.get(params["taxon_id"], [])}
        if "species_counts" in url:
            key = (params["place_id"], params.get("introduced") == "true")
            rows = self.counts.get(key, {})
            wanted = {int(i) for i in str(params["taxon_id"]).split(",")}
            return {
                "results": [
                    {"taxon": {"id": i}, "count": n} for i, n in rows.items() if i in wanted
                ]
            }
        if "qlever" in url:
            return {"results": {"bindings": []}}
        raise AssertionError(f"unexpected call {url}")

    def head(self, url):
        return 200


class DownTransport:
    def get_json(self, url, params=None, headers=None, retries=None):
        raise NetworkError(f"{url} : down")

    def head(self, url):
        return 0


def raw_photo(photo_id, license_code):
    return {
        "photo": {
            "id": photo_id,
            "url": f"https://static.inaturalist.org/photos/{photo_id}/square.jpg",
            "license_code": license_code,
            "attribution": f"photo {photo_id}",
        }
    }


def raw_observation(observation_id, *photos, taxon=None):
    """An /observations result; photos are (id, license) pairs; taxon is (id, ancestor ids)."""
    return {
        "id": observation_id,
        "taxon": None if taxon is None else {"id": taxon[0], "ancestor_ids": [*taxon[1], taxon[0]]},
        "photos": [
            {
                "id": pid,
                "url": f"https://static.inaturalist.org/photos/{pid}/square.jpg",
                "license_code": lic,
                "attribution": f"photo {pid}",
            }
            for pid, lic in photos
        ],
    }


def raw_taxon(taxon_id=1, photos=(), **kw):
    data = {
        "id": taxon_id,
        "name": "Genus species",
        "rank": "species",
        "is_active": True,
        "ancestors": [
            {"rank": "order", "name": "Ordo", "id": 9, "preferred_common_name": "Ordo order"},
            {"rank": "family", "name": "Familia", "id": 10, "preferred_common_name": "The family"},
        ],
        "taxon_photos": list(photos),
        "preferred_common_name": "Common",
    }
    return {**data, **kw}


def one_species_base(**species_kw) -> Base:
    base = load_base(FIXTURE_BASE)
    robur = base.species_by_id()[ROBUR].model_copy(update={"inat_taxon": 1, **species_kw})
    return base.model_copy(update={"species": [robur]})


def test_fetch_builds_entries_with_names_family_photos_countries():
    cat = fetch_catalog(load_base(FIXTURE_BASE), RecordedTransport(HTTP), TODAY)
    assert set(cat.taxa) == {"sp-000001", "sp-000002", "sp-000003"}
    robur = cat.taxa["sp-000001"]
    assert robur.inat_id == 56133 and robur.name == "Quercus robur" and robur.rank == "species"
    assert robur.family == "Fagaceae" and robur.order == "Fagales"
    assert robur.names["fr"] == "Chêne pédonculé" and robur.names["en"] == "English oak"
    assert set(robur.family_names) == {"fr", "en"}
    assert 1 <= len(robur.photos) <= 2
    assert {p.license for p in robur.photos} <= {"cc0", "cc-by", "cc-by-sa"}
    assert robur.taxref == 116759 and robur.wikidata and robur.gbif
    assert robur.europe_observations > 0
    assert "fr" in robur.countries
    assert all(p.observations >= COMMON_THRESHOLD for p in robur.countries.values())
    assert cat.fetched_on == TODAY


def test_each_locale_is_fetched_once_for_all_species():
    spy = StubTransport({1: raw_taxon(), 2: raw_taxon(2)})
    base = load_base(FIXTURE_BASE)
    species = [
        s.model_copy(update={"inat_taxon": i})
        for i, s in zip((1, 2), base.species[:2], strict=True)
    ]
    fetch_catalog(base.model_copy(update={"species": species}), spy, TODAY)
    taxa_calls = [(url, p) for url, p in spy.calls if "/taxa/" in url]
    assert sorted(p["locale"] for _, p in taxa_calls) == ["en", "fr"]
    assert all(url.endswith("/1,2") for url, _ in taxa_calls)


def test_inactive_taxon_stops_fetch():
    stub = StubTransport({1: raw_taxon(is_active=False, current_synonymous_taxon_ids=[999])})
    with pytest.raises(FetchError, match=r"sp-000001.*Genus species.*999"):
        fetch_catalog(one_species_base(), stub, TODAY)


def test_taxon_with_synonyms_stops_fetch_and_lists_every_species():
    stub = StubTransport(
        {
            1: raw_taxon(1, current_synonymous_taxon_ids=[999]),
            2: raw_taxon(2, is_active=False, current_synonymous_taxon_ids=[888]),
        }
    )
    base = load_base(FIXTURE_BASE)
    species = [
        s.model_copy(update={"inat_taxon": i})
        for i, s in zip((1, 2), base.species[:2], strict=True)
    ]
    with pytest.raises(FetchError) as error:
        fetch_catalog(base.model_copy(update={"species": species}), stub, TODAY)
    message = str(error.value)
    assert "sp-000001" in message and "999" in message
    assert "sp-000002" in message and "888" in message
    assert "inactif ou fusionné" in message


def test_no_allowed_photo_gives_empty_list():
    stub = StubTransport({1: raw_taxon(photos=[raw_photo(5, "cc-by-nc"), raw_photo(6, None)])})
    cat = fetch_catalog(one_species_base(), stub, TODAY)
    assert cat.taxa[ROBUR].photos == []


def test_first_two_allowed_photos_are_kept_in_order():
    photos = [
        raw_photo(1, "cc-by-nc"),
        raw_photo(2, "CC-BY"),
        raw_photo(3, "cc0"),
        raw_photo(4, "cc-by-sa"),
        raw_photo(5, "cc0"),
    ]
    cat = fetch_catalog(one_species_base(), StubTransport({1: raw_taxon(photos=photos)}), TODAY)
    assert [(p.id, p.license, p.ext) for p in cat.taxa[ROBUR].photos] == [
        (2, "cc-by", "jpg"),
        (3, "cc0", "jpg"),
    ]


def test_photo_override_picks_given_ids_in_given_order():
    photos = [raw_photo(1, "cc0"), raw_photo(2, "cc0"), raw_photo(3, "cc-by")]
    stub = StubTransport({1: raw_taxon(photos=photos)})
    cat = fetch_catalog(one_species_base(photos=[3, 1]), stub, TODAY)
    assert [p.id for p in cat.taxa[ROBUR].photos] == [3, 1]


def test_photo_override_must_exist():
    stub = StubTransport({1: raw_taxon(photos=[raw_photo(1, "cc0")])})
    with pytest.raises(FetchError, match="123456789"):
        fetch_catalog(one_species_base(photos=[123456789]), stub, TODAY)


def test_photo_override_must_have_an_allowed_license():
    stub = StubTransport({1: raw_taxon(photos=[raw_photo(1, "cc-by-nc")])})
    with pytest.raises(FetchError, match="sp-000001"):
        fetch_catalog(one_species_base(photos=[1]), stub, TODAY)


def test_name_override_wins_and_missing_names_are_absent():
    stub = StubTransport({1: raw_taxon(preferred_common_name=None)})
    cat = fetch_catalog(one_species_base(names={"en": "Custom oak"}), stub, TODAY)
    assert cat.taxa[ROBUR].names == {"en": "Custom oak"}


def test_french_name_falls_back_to_inat_common_name_without_taxref():
    cat = fetch_catalog(one_species_base(), StubTransport({1: raw_taxon()}), TODAY)
    assert cat.taxa[ROBUR].names == {"fr": "Common", "en": "Common"}
    assert cat.taxa[ROBUR].taxref is None  # no TAXREF id, so no TAXREF call was made


def test_countries_keep_only_common_ones_and_flag_introduced():
    counts = {
        (97391, False): {1: 500},
        (6753, False): {1: 100},
        (7008, False): {1: COMMON_THRESHOLD - 1},
        (6753, True): {1: 80},
    }
    cat = fetch_catalog(one_species_base(), StubTransport({1: raw_taxon()}, counts), TODAY)
    taxon = cat.taxa[ROBUR]
    assert taxon.europe_observations == 500
    assert taxon.countries == {"fr": Presence(observations=100, introduced=True)}


def test_reference_takes_the_region_of_the_deck_species_citing_it():
    base = load_base(FIXTURE_BASE)
    north = Region(
        id="north",
        name=base.regions[0].name,
        inat_place_id=555,
        countries=base.regions[0].countries,
    )
    deck = base.species_by_id()[ROBUR].model_copy(
        update={
            "inat_taxon": 1,
            "region": "north",
            "confusions": [Confusion(with_="sp-000002", criterion=Text(fr="a", en="b"))],
        }
    )
    ref = Species(id="sp-000002", inat_taxon=2, role="reference")
    base = base.model_copy(update={"species": [deck, ref], "regions": [base.regions[0], north]})
    counts = {(555, False): {1: 7, 2: 9}, (97391, False): {1: 1, 2: 1}}
    stub = StubTransport({1: raw_taxon(), 2: raw_taxon(2)}, counts)
    cat = fetch_catalog(base, stub, TODAY)
    assert cat.taxa["sp-000002"].europe_observations == 9
    places = {p["place_id"] for url, p in stub.calls if "species_counts" in url}
    assert places == {555, 6753, 7008}  # europe (97391) is never queried


def sample_catalog() -> Catalog:
    taxon = Taxon(
        inat_id=1,
        name="Quercus robur",
        rank="species",
        family="Fagaceae",
        family_names={"fr": "Fagacées"},
        order="Fagales",
        names={"fr": "Chêne pédonculé"},
        photos=[Photo(id=7, ext="JPG", license="cc0", attribution="(c) Léa")],
        wikidata="Q165145",
        gbif=None,
        taxref=116759,
        europe_observations=10,
        countries={"fr": Presence(observations=30, introduced=False)},
    )
    return Catalog(fetched_on=TODAY, taxa={"sp-000002": taxon, "sp-000001": taxon})


def test_save_load_round_trip(tmp_path):
    path = tmp_path / "catalog.yml"
    catalog = sample_catalog()
    save_catalog(catalog, path)
    assert load_catalog(path) == catalog
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# Généré par make fetch le 2026-12-23. Ne pas modifier à la main.\n")
    assert text.index("sp-000001") < text.index("sp-000002")
    assert "Chêne pédonculé" in text and "ext: JPG" in text
    assert not path.with_suffix(".tmp").exists()


def test_save_is_atomic(tmp_path, monkeypatch):
    path = tmp_path / "catalog.yml"
    save_catalog(sample_catalog(), path)
    before = path.read_bytes()

    def boom(*args, **kwargs):
        args[1].write("fetched_on: ")  # half-written output
        raise RuntimeError("disk full")

    monkeypatch.setattr(fetch_module.yaml, "safe_dump", boom)
    other = sample_catalog().model_copy(update={"fetched_on": date(2027, 1, 1)})
    with pytest.raises(RuntimeError):
        save_catalog(other, path)
    assert path.read_bytes() == before
    assert not path.with_suffix(".tmp").exists()


def test_network_failure_leaves_catalog_untouched(tmp_path):
    path = tmp_path / "catalog.yml"
    save_catalog(sample_catalog(), path)
    before = path.read_bytes()
    with pytest.raises(NetworkError):
        save_catalog(fetch_catalog(load_base(FIXTURE_BASE), DownTransport(), TODAY), path)
    assert path.read_bytes() == before
    assert not path.with_suffix(".tmp").exists()


def test_network_failure_writes_nothing_when_no_catalog_exists(tmp_path):
    path = tmp_path / "catalog.yml"
    with pytest.raises(NetworkError):
        save_catalog(fetch_catalog(load_base(FIXTURE_BASE), DownTransport(), TODAY), path)
    assert list(tmp_path.iterdir()) == []


def test_load_catalog_rejects_invalid_files(tmp_path):
    path = tmp_path / "catalog.yml"
    path.write_text(yaml.safe_dump({"fetched_on": "2026-12-23", "taxa": {"sp-000001": {}}}))
    with pytest.raises(FetchError, match="catalog.yml"):
        load_catalog(path)


def test_taxref_id_unknown_to_taxref_falls_back_to_the_inat_name():
    class StaleTaxref(StubTransport):
        def get_json(self, url, params=None, headers=None, retries=None):
            if "qlever" in url:
                row = {
                    "item": {"value": "http://www.wikidata.org/entity/Q1"},
                    "inat": {"value": "1"},
                    "taxref": {"value": "116744"},
                }
                return {"results": {"bindings": [row]}}
            if "taxref" in url:
                cause = urllib.error.HTTPError(url, 404, "Not Found", {}, io.BytesIO(b""))
                raise NetworkError(f"{url} : 404") from cause
            return super().get_json(url, params, headers, retries)

    cat = fetch_catalog(one_species_base(), StaleTaxref({1: raw_taxon()}), TODAY)
    assert cat.taxa[ROBUR].names["fr"] == "Common"
    assert cat.taxa[ROBUR].taxref == 116744  # gardé : release-check le signale


def observation_calls(stub):
    return [
        params
        for url, params in stub.calls
        if url.endswith("/v1/observations") and params.get("per_page") != 0
    ]


def test_observation_photos_complete_missing_taxon_photos():
    stub = StubTransport(
        {1: raw_taxon(photos=[raw_photo(1, "cc0")])},
        observations={
            1: [
                raw_observation(100, (50, "cc-by-nc"), (51, "cc-by")),
                raw_observation(101, (1, "cc0")),  # already a taxon photo
                raw_observation(102, (52, "cc0"), (53, "cc0")),
            ]
        },
    )
    photos = fetch_catalog(one_species_base(), stub, TODAY).taxa[ROBUR].photos
    assert [(p.id, p.observation) for p in photos] == [(1, None), (51, 100)]
    assert observation_calls(stub) == [
        {
            "taxon_id": 1,
            "quality_grade": "research",
            "photo_license": "cc-by,cc-by-sa,cc0",
            "order_by": "votes",
            "per_page": 10,
        }
    ]


def test_observation_photos_give_a_photo_to_a_taxon_without_free_photos():
    stub = StubTransport(
        {1: raw_taxon(photos=[raw_photo(5, "cc-by-nc")])},
        observations={1: [raw_observation(7, (70, "cc0")), raw_observation(8, (80, "cc-by-sa"))]},
    )
    photos = fetch_catalog(one_species_base(), stub, TODAY).taxa[ROBUR].photos
    assert [(p.id, p.observation) for p in photos] == [(70, 7), (80, 8)]


def test_observations_are_not_requested_when_the_taxon_has_enough_photos():
    stub = StubTransport({1: raw_taxon(photos=[raw_photo(1, "cc0"), raw_photo(2, "cc0")])})
    cat = fetch_catalog(one_species_base(), stub, TODAY)
    assert [p.observation for p in cat.taxa[ROBUR].photos] == [None, None]
    assert observation_calls(stub) == []


def test_override_found_in_taxon_photos_needs_no_observation_request():
    stub = StubTransport({1: raw_taxon(photos=[raw_photo(1, "cc0")])})
    fetch_catalog(one_species_base(photos=[1]), stub, TODAY)
    assert observation_calls(stub) == []


def test_photo_override_may_name_an_observation_photo():
    stub = StubTransport(
        {1: raw_taxon(photos=[raw_photo(1, "cc0")])},
        observations={1: [raw_observation(7, (70, "cc0"))]},
    )
    cat = fetch_catalog(one_species_base(photos=[70, 1]), stub, TODAY)
    assert [(p.id, p.observation) for p in cat.taxa[ROBUR].photos] == [(70, 7), (1, None)]
    assert len(observation_calls(stub)) == 1


def test_photo_override_absent_from_both_sources_is_an_error():
    stub = StubTransport(
        {1: raw_taxon(photos=[raw_photo(1, "cc0")])},
        observations={1: [raw_observation(7, (70, "cc0"))]},
    )
    with pytest.raises(FetchError, match="999"):
        fetch_catalog(one_species_base(photos=[999]), stub, TODAY)


def test_observation_field_is_saved_only_when_set(tmp_path):
    stub = StubTransport(
        {1: raw_taxon(photos=[raw_photo(1, "cc0")])},
        observations={1: [raw_observation(7, (70, "cc0"))]},
    )
    cat = fetch_catalog(one_species_base(), stub, TODAY)
    path = tmp_path / "catalog.yml"
    save_catalog(cat, path)
    text = path.read_text(encoding="utf-8")
    assert text.count("observation:") == 1
    assert load_catalog(path) == cat


def pinned(observation, photo):
    return ObservationPhoto(observation=observation, photo=photo)


def pinned_stub(raw, **kw):
    """Taxon 1 has one taxon photo (1); observation 7 is the pinned one, as `raw`."""
    return StubTransport(
        {1: raw_taxon(photos=[raw_photo(1, "cc0")])}, by_id={7: raw} if raw else {}, **kw
    )


def test_pinned_observation_photo_is_read_from_its_observation_not_the_top_votes():
    stub = pinned_stub(raw_observation(7, (70, "cc-by"), taxon=(1, [])))
    cat = fetch_catalog(one_species_base(photos=[pinned(7, 70), 1]), stub, TODAY)
    assert [(p.id, p.observation, p.license) for p in cat.taxa[ROBUR].photos] == [
        (70, 7, "cc-by"),
        (1, None, "cc0"),
    ]
    assert observation_calls(stub) == []  # the votes ranking is never consulted
    assert [u for u, _ in stub.calls if u.endswith("/observations/7")]


def test_pinned_observations_are_read_in_one_call_per_thirty():
    raws = {n: raw_observation(n, (n * 10, "cc0"), taxon=(1, [])) for n in range(1, 32)}
    stub = StubTransport({1: raw_taxon()}, by_id=raws)
    refs = [pinned(n, n * 10) for n in range(1, 32)]
    fetch_catalog(one_species_base(photos=refs), stub, TODAY)
    urls = [u for u, _ in stub.calls if "/observations/" in u and "species_counts" not in u]
    assert [u.rsplit("/", 1)[-1].count(",") + 1 for u in urls] == [30, 1]


def test_pinned_photo_of_a_descendant_taxon_is_accepted():
    stub = pinned_stub(raw_observation(7, (70, "cc0"), taxon=(99, [1])))
    cat = fetch_catalog(one_species_base(photos=[pinned(7, 70)]), stub, TODAY)
    assert cat.taxa[ROBUR].photos[0].observation == 7


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        (None, "introuvable"),
        (raw_observation(7, (71, "cc0"), taxon=(1, [])), "n'est pas attachée"),
        (raw_observation(7, (70, "cc-by-nc"), taxon=(1, [])), "licence"),
        (raw_observation(7, (70, "cc0"), taxon=(2, [3])), "autre taxon"),
        (raw_observation(7, (70, "cc0")), "autre taxon"),
    ],
)
def test_pinned_photo_problems_name_the_fiche(raw, reason):
    stub = pinned_stub(raw)
    with pytest.raises(FetchError, match=rf"sp-000001.*observation 7.*{reason}"):
        fetch_catalog(one_species_base(photos=[pinned(7, 70)]), stub, TODAY)


def test_country_totals_are_one_bounded_request_per_country_and_cached():
    counts = {(97391, False): {1: 500}, (6753, False): {1: 100}, (7008, False): {1: 100}}
    stub = StubTransport({1: raw_taxon()}, counts)
    fetch_catalog(one_species_base(), stub, TODAY)
    totals = [p for u, p in stub.calls if u.endswith("/v1/observations") and p["per_page"] == 0]
    assert sorted(p["place_id"] for p in totals) == [6753, 7008]


def test_a_heavily_observed_species_with_a_tiny_share_is_not_tagged_in_that_country():
    # 2000 of France's 600000 observations vs 25 of Belgium's 10 million: far under 7 % of France
    counts = {(97391, False): {1: 2025}, (6753, False): {1: 2000}, (7008, False): {1: 25}}
    stub = StubTransport({1: raw_taxon()}, counts, totals={6753: 600_000, 7008: 10_000_000})
    taxon = fetch_catalog(one_species_base(), stub, TODAY).taxa[ROBUR]
    assert set(taxon.countries) == {"fr"}


def test_a_species_common_everywhere_stays_tagged_in_a_low_effort_country():
    counts = {(97391, False): {1: 3030}, (6753, False): {1: 3000}, (7008, False): {1: 30}}
    stub = StubTransport({1: raw_taxon()}, counts, totals={6753: 1_000_000, 7008: 5_000})
    taxon = fetch_catalog(one_species_base(), stub, TODAY).taxa[ROBUR]
    assert set(taxon.countries) == {"fr", "be"}


def test_the_relative_share_threshold_is_seven_percent_of_the_reference():
    assert RELATIVE_SHARE == 0.07
    # France (1 000 000 observations, so a reference) holds 1000 of them: 0.001. Belgium is small
    # (400 000, never a reference) and needs a share of 0.00007, i.e. 28 observations.
    totals = {6753: 1_000_000, 7008: 400_000}
    for belgium, expected in ((30, {"fr", "be"}), (25, {"fr"})):
        counts = {(97391, False): {1: 1000 + belgium}, (6753, False): {1: 1000}}
        counts[(7008, False)] = {1: belgium}
        stub = StubTransport({1: raw_taxon()}, counts, totals=totals)
        taxon = fetch_catalog(one_species_base(), stub, TODAY).taxa[ROBUR]
        assert set(taxon.countries) == expected


def test_a_small_country_never_sets_the_reference():
    # Belgium's 0.5 share would make France (0.001) look negligible if it counted.
    counts = {(97391, False): {1: 1500}, (6753, False): {1: 1000}, (7008, False): {1: 500}}
    stub = StubTransport({1: raw_taxon()}, counts, totals={6753: 1_000_000, 7008: 1_000})
    assert set(fetch_catalog(one_species_base(), stub, TODAY).taxa[ROBUR].countries) == {"fr", "be"}


def test_a_country_without_observations_is_never_common():
    counts = {(97391, False): {1: 100}, (6753, False): {1: 100}, (7008, False): {1: 50}}
    stub = StubTransport({1: raw_taxon()}, counts, totals={7008: 0})
    assert set(fetch_catalog(one_species_base(), stub, TODAY).taxa[ROBUR].countries) == {"fr"}


def test_native_in_overrides_inat_introduced_flag_for_those_countries_only():
    counts = {
        (97391, False): {1: 500},
        (6753, False): {1: 100},
        (7008, False): {1: 100},
        (6753, True): {1: 90},
        (7008, True): {1: 90},
    }
    stub = StubTransport({1: raw_taxon()}, counts)
    cat = fetch_catalog(one_species_base(native_in=["fr"]), stub, TODAY)
    countries = cat.taxa[ROBUR].countries
    assert countries["fr"].introduced is False and countries["be"].introduced is True


def _three_countries_counts():
    return {
        (97391, False): {1: 500},
        (6753, False): {1: 100},
        (7008, False): {1: 100},
        (6753, True): {1: 90},
        (7008, True): {1: 90},
    }


def test_countries_exclude_removes_a_common_country():
    stub = StubTransport({1: raw_taxon()}, _three_countries_counts())
    base = one_species_base(countries=CountryOverrides(exclude=["be"]))
    assert set(fetch_catalog(base, stub, TODAY).taxa[ROBUR].countries) == {"fr"}


def test_countries_include_adds_a_country_without_presence():
    counts = {(97391, False): {1: 500}, (6753, False): {1: 100}}
    stub = StubTransport({1: raw_taxon()}, counts)
    base = one_species_base(countries=CountryOverrides(include=["be"]))
    countries = fetch_catalog(base, stub, TODAY).taxa[ROBUR].countries
    assert set(countries) == {"fr", "be"}
    assert countries["be"] == Presence(observations=0, introduced=False)


def test_countries_include_keeps_the_real_count_of_a_common_country():
    stub = StubTransport({1: raw_taxon()}, _three_countries_counts())
    base = one_species_base(countries=CountryOverrides(include=["be"]))
    assert fetch_catalog(base, stub, TODAY).taxa[ROBUR].countries["be"].observations == 100


def test_countries_include_takes_introduced_from_the_data_but_native_in_wins():
    counts = {(97391, False): {1: 500}, (6753, False): {1: 100}, (7008, True): {1: 5}}
    stub = StubTransport({1: raw_taxon()}, counts)
    base = one_species_base(countries=CountryOverrides(include=["be"]))
    be = fetch_catalog(base, stub, TODAY).taxa[ROBUR].countries["be"]
    assert be == Presence(observations=0, introduced=True)
    base = one_species_base(countries=CountryOverrides(include=["be"]), native_in=["be"])
    be = fetch_catalog(base, stub, TODAY).taxa[ROBUR].countries["be"]
    assert be.introduced is False


def test_countries_exclude_does_not_change_other_species_of_the_region():
    stub = StubTransport({1: raw_taxon()}, _three_countries_counts())
    cat = fetch_catalog(one_species_base(), stub, TODAY)
    assert set(cat.taxa[ROBUR].countries) == {"fr", "be"}


def test_recountry_applies_native_in_to_introduced_flags():
    stub = StubTransport({1: raw_taxon()}, _three_countries_counts())
    catalog = fetch_catalog(one_species_base(), stub, TODAY)
    flagged = {
        code: Presence(observations=p.observations, introduced=True)
        for code, p in catalog.taxa[ROBUR].countries.items()
    }
    catalog = catalog.model_copy(
        update={"taxa": {ROBUR: catalog.taxa[ROBUR].model_copy(update={"countries": flagged})}}
    )
    updated = recountry(one_species_base(native_in=["fr"]), catalog)
    countries = updated.taxa[ROBUR].countries
    assert countries["fr"].introduced is False and countries["fr"].observations > 0
    assert countries["be"].introduced is True  # not listed in native_in: untouched
    assert recountry(one_species_base(native_in=["fr"]), updated) == updated


def test_introduced_in_forces_the_introduced_flag_for_those_countries_only():
    counts = {(97391, False): {1: 500}, (6753, False): {1: 100}, (7008, False): {1: 100}}
    stub = StubTransport({1: raw_taxon()}, counts)
    cat = fetch_catalog(one_species_base(introduced_in=["fr"]), stub, TODAY)
    countries = cat.taxa[ROBUR].countries
    assert countries["fr"].introduced is True and countries["be"].introduced is False


def test_recountry_applies_introduced_in():
    stub = StubTransport({1: raw_taxon()}, {(97391, False): {1: 500}, (6753, False): {1: 100}})
    catalog = fetch_catalog(one_species_base(), stub, TODAY)
    assert catalog.taxa[ROBUR].countries["fr"].introduced is False
    updated = recountry(one_species_base(introduced_in=["fr"]), catalog)
    assert updated.taxa[ROBUR].countries["fr"].introduced is True
    assert recountry(one_species_base(introduced_in=["fr"]), updated) == updated
