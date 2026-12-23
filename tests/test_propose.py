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


class StubTransport:
    def __init__(self):
        self.counts = {REGION_PLACE: {WIDE: 1000, LOCAL: 100_000}}
        for n in range(10):
            self.counts[100 + n] = {WIDE: 100}
        self.counts[100][LOCAL] = 100_000
        self.names = {WIDE: ("Quercus robur", "Chêne pédonculé"), LOCAL: ("Pinus local", None)}

    def get_json(self, url, params=None, headers=None, retries=None):
        if "species_counts" in url:
            wanted = {int(i) for i in str(params["taxon_id"]).split(",")}
            rows = self.counts[params["place_id"]]
            return {
                "results": [
                    {"taxon": {"id": i}, "count": n}
                    for i, n in rows.items()
                    if wanted == {47126} or i in wanted
                ]
            }
        if "/taxa/" in url:
            ids = [int(i) for i in url.rsplit("/", 1)[-1].split(",")]
            return {
                "results": [
                    {
                        "id": i,
                        "name": self.names[i][0],
                        "rank": "species",
                        "preferred_common_name": self.names[i][1],
                    }
                    for i in ids
                ]
            }
        raise AssertionError(url)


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


def test_species_id_filled_when_already_in_base():
    species = Species(id="sp-000001", inat_taxon=WIDE)
    result = {
        c.inat_id: c for c in propose(make_base([species]), StubTransport(), "europe", "arbres")
    }
    assert result[WIDE].species_id == "sp-000001"
    assert result[LOCAL].species_id is None


def test_limit_keeps_most_observed():
    result = propose(make_base(), StubTransport(), "europe", "arbres", limit=1)
    assert [c.inat_id for c in result] == [LOCAL]


def test_write_proposals_csv(tmp_path):
    result = propose(make_base(), StubTransport(), "europe", "arbres")
    path = tmp_path / "out" / "p.csv"
    write_proposals(result, path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert (
        lines[0]
        == "rang,score,nom latin,inat_id,nom français,observations europe,pays courants,id existant"
    )
    rows = list(csv.reader(lines))
    assert rows[0] == HEADER
    assert rows[1][0] == "1" and rows[1][2] == "Quercus robur" and rows[1][3] == str(WIDE)
    assert rows[1][4] == "Chêne pédonculé"
    assert rows[2][4] == ""
