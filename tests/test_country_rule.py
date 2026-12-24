"""The country rule against real iNaturalist counts (tests/fixtures/country_effort.json)."""

import json
from pathlib import Path

import pytest

from nature.fetch import MIN_COUNTRY_TOTAL, RELATIVE_SHARE, select_common

DATA = json.loads((Path(__file__).parent / "fixtures" / "country_effort.json").read_text())
SEEN = {
    code: {int(taxon): n for taxon, n in counts.items()} for code, counts in DATA["counts"].items()
}

# Ground truth: (species, countries where it must be common, countries where it must not be)
CASES = [
    ("Corvus cornix", "de pl dk se fi it cz sk hu", "fr es pt nl"),
    ("Upupa epops", "es fr it pt gr", "gb dk fi"),
    ("Ciconia ciconia", "es pt pl de fr", "fi"),
    ("Erithacus rubecula", "gb fr de es it pl se", ""),
    ("Quercus robur", "fr de gb pl nl be", ""),
]


@pytest.mark.parametrize(("species", "inside", "outside"), CASES)
def test_ground_truth_countries(species, inside, outside):
    taxon = DATA["taxa"][species]
    common = set(select_common(SEEN, DATA["totals"], [taxon])[taxon])
    assert set(inside.split()) <= common
    assert not set(outside.split()) & common


def test_constants_sit_inside_the_calibrated_range():
    # Feasible RELATIVE_SHARE at MIN_COUNTRY_TOTAL = 500 000 was 0.04 to 0.11 on these cases.
    assert MIN_COUNTRY_TOTAL == 500_000 and RELATIVE_SHARE == 0.07
