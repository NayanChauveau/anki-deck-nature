import csv

import pytest

from nature.base.models import Base, Country, Group, Region, Species, Text
from nature.fetch import COMMON_THRESHOLD
from nature.propose import HEADER, propose, score, write_proposals

REGION_PLACE = 1
COUNTRIES = {f"c{n}": 100 + n for n in range(10)}
WIDE, LOCAL = 11, 22


def txt(s):
    return Text(fr=s, en=s)


def make_base(species=()):
    countries = [
        Country(code=f"a{chr(97 + n)}", name=txt(f"P{n}"), inat_place_id=100 + n) for n in range(10)
    ]
    return Base(
        levels=[],
        regions=[
            Region(id="europe", name=txt("Europe"), inat_place_id=REGION_PLACE, countries=countries)
        ],
        groups=[Group(id="arbres", name=txt("Arbres"), inat_taxa=[47126])],
        species=list(species),
        toxicity_reviews={},
        retired_species=frozenset(),
        retired_cards=frozenset(),
    )


SOUTH = 33
COMPLEX = 44  # observed as a species complex: only a rank=complex query returns it


class StubTransport:
    def __init__(self):
        self.calls = []
        self.counts = {REGION_PLACE: {WIDE: 1000, LOCAL: 100_000}}
        for n in range(10):
            self.counts[100 + n] = {WIDE: 100}
        self.counts[100][LOCAL] = 100_000
        self.totals = {}  # place -> all research-grade observations; default: same everywhere
        self.names = {
            WIDE: ("Quercus robur", "Chêne pédonculé"),
            LOCAL: ("Pinus local", None),
            SOUTH: ("Quercus ilex", "Chêne vert"),
            COMPLEX: ("Ranunculus acris", "Renoncule âcre"),
        }
        self.complexes = {COMPLEX}

    def get_json(self, url, params=None, headers=None, retries=None):
        self.calls.append((url, params))
        if url.endswith("/v1/observations") and params["per_page"] == 0:
            return {"total_results": self.totals.get(params["place_id"], 1_000_000)}
        if "species_counts" in url:
            wanted = {int(i) for i in str(params["taxon_id"]).split(",")}
            rows = {
                i: n
                for i, n in self.counts[params["place_id"]].items()
                if (i in self.complexes) == (params["rank"] == "complex")
            }
            ranked = sorted(rows.items(), key=lambda kv: -kv[1])  # like iNaturalist: by count
            return {
                "results": [
                    {"taxon": {"id": i}, "count": n}
                    for i, n in ranked
                    if wanted == {47126} or i in wanted
                ][: params["per_page"]]
            }
        if "/taxa/" in url:
            ids = [int(i) for i in url.rsplit("/", 1)[-1].split(",")]
            return {
                "results": [
                    {
                        "id": i,
                        "name": self.names[i][0],
                        "rank": "complex" if i in self.complexes else "species",
                        "preferred_common_name": self.names[i][1],
                    }
                    for i in ids
                ]
            }
        raise AssertionError(url)


def with_complex(stub):
    stub.counts[REGION_PLACE][COMPLEX] = 5000
    for n in range(10):
        stub.counts[100 + n][COMPLEX] = 100
    return stub


def test_complexes_are_dropped_by_default():
    result = propose(make_base(), with_complex(StubTransport()), "europe", "arbres")
    assert COMPLEX not in [c.inat_id for c in result]


def test_include_complexes_keeps_them_marked_as_complex():
    result = propose(
        make_base(), with_complex(StubTransport()), "europe", "arbres", include_complexes=True
    )
    by_id = {c.inat_id: c for c in result}
    assert by_id[COMPLEX].rank == "complex" and by_id[WIDE].rank == "species"
    assert by_id[COMPLEX].common_countries == 10  # counted per country with the complex rank too


def test_complex_rank_is_written_in_the_csv(tmp_path):
    result = propose(
        make_base(), with_complex(StubTransport()), "europe", "arbres", include_complexes=True
    )
    write_proposals(result, tmp_path / "p.csv")
    rows = list(csv.reader((tmp_path / "p.csv").read_text(encoding="utf-8").splitlines()))
    assert rows[0][-1] == "rang taxonomique"
    assert {r[2]: r[-1] for r in rows[1:]}["Ranunculus acris"] == "complex"


def test_score_is_zero_without_observations():
    assert score(0, 5) == 0


def test_score_formula():
    assert score(999, 2) == pytest.approx(6.0)


def test_widespread_species_beats_local_one_with_more_observations():
    result = propose(make_base(), StubTransport(), "europe", "arbres")
    assert [c.inat_id for c in result] == [WIDE, LOCAL]
    assert result[0].common_countries == 10 and result[1].common_countries == 1
    assert result[0].name == "Quercus robur"
    assert result[0].common_name_fr == "Chêne pédonculé"
    assert result[1].common_name_fr is None


def test_threshold_decides_common_countries():
    stub = StubTransport()
    stub.counts[100][WIDE] = COMMON_THRESHOLD - 1
    result = propose(make_base(), stub, "europe", "arbres")
    assert result[0].common_countries == 9


def test_country_with_a_tiny_share_of_the_species_is_not_common():
    stub = StubTransport()
    stub.totals = {105: 1_000_000_000}  # WIDE: 100 of 1e9 there (1e-7), 100 of 1e6 elsewhere (1e-4)
    result = {c.inat_id: c for c in propose(make_base(), stub, "europe", "arbres")}
    assert result[WIDE].common_countries == 9


def test_country_totals_are_requested_once_per_country():
    stub = StubTransport()
    propose(make_base(), stub, "europe", "arbres", per_country=5)
    totals = [p["place_id"] for u, p in stub.calls if p.get("per_page") == 0]
    assert sorted(totals) == list(range(100, 110))


def test_species_id_filled_when_already_in_base():
    species = Species(id="sp-000001", inat_taxon=WIDE)
    result = {
        c.inat_id: c for c in propose(make_base([species]), StubTransport(), "europe", "arbres")
    }
    assert result[WIDE].species_id == "sp-000001"
    assert result[LOCAL].species_id is None


def test_limit_keeps_most_observed():
    result = propose(make_base(), StubTransport(), "europe", "arbres", limit=1, per_country=0)
    assert [c.inat_id for c in result] == [LOCAL]


def test_limit_alone_does_not_hide_the_countries_top():
    result = propose(make_base(), StubTransport(), "europe", "arbres", limit=1, per_country=5)
    assert {c.inat_id for c in result} == {LOCAL, WIDE}


def test_species_in_a_country_top_but_not_in_the_region_top_is_proposed():
    stub = StubTransport()
    stub.counts[REGION_PLACE][SOUTH] = 400
    stub.counts[105][SOUTH] = 300  # abundant in one country, absent from the region's top 2
    result = propose(make_base(), stub, "europe", "arbres", limit=2, per_country=2)
    by_id = {c.inat_id: c for c in result}
    assert SOUTH in by_id
    assert by_id[SOUTH].europe_observations == 400  # Europe count fetched for the extra species
    assert by_id[SOUTH].common_countries == 1


def test_country_tops_are_one_bounded_request_per_country():
    stub = StubTransport()
    propose(make_base(), stub, "europe", "arbres", limit=2, per_country=2)
    tops = [p for _, p in stub.calls if p and p.get("taxon_id") == "47126" and p["per_page"] == 2]
    assert sorted(p["place_id"] for p in tops if p["place_id"] != REGION_PLACE) == list(
        range(100, 110)
    )


def test_a_species_is_proposed_once_even_if_in_both_pools():
    result = propose(make_base(), StubTransport(), "europe", "arbres", per_country=5)
    ids = [c.inat_id for c in result]
    assert len(ids) == len(set(ids))


def test_write_proposals_csv(tmp_path):
    result = propose(make_base(), StubTransport(), "europe", "arbres")
    path = tmp_path / "out" / "p.csv"
    write_proposals(result, path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert (
        lines[0] == "rang,score,nom latin,inat_id,nom français,observations europe,pays courants,"
        "id existant,rang taxonomique"
    )
    rows = list(csv.reader(lines))
    assert rows[0] == HEADER
    assert rows[1][0] == "1" and rows[1][2] == "Quercus robur" and rows[1][3] == str(WIDE)
    assert rows[1][4] == "Chêne pédonculé"
    assert rows[2][4] == ""
