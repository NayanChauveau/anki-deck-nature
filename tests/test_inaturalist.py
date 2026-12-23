from pathlib import Path

from nature.sources.http import RecordedTransport
from nature.sources.inaturalist import (
    ALLOWED_LICENSES,
    Inat,
    InatPhoto,
    photo_page,
    photo_url,
)

FIXTURES = Path(__file__).parent / "fixtures" / "http"
QUERCUS_ROBUR, ERITHACUS_RUBECULA, BELLIS_PERENNIS = 56133, 13094, 55563
EUROPE = 97391

IDS = [QUERCUS_ROBUR, ERITHACUS_RUBECULA, BELLIS_PERENNIS]  # l'appel exact enregistré
inat = Inat(RecordedTransport(FIXTURES))


class SpyTransport:
    def __init__(self):
        self.urls = []

    def get_json(self, url, params=None):
        self.urls.append(url)
        return {"results": []}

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
    assert len(spy.urls) == 3
