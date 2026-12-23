"""Enregistre les réponses réelles des API dans tests/fixtures/http/ (`make record`).

Seul endroit (avec fetch/propose/release-check) qui touche le réseau. Chaque tâche ajoute
sa fonction d'enregistrement à STEPS ; ne jamais écrire de fausses réponses à la main.
"""

import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path

from nature.base.load import load_base
from nature.base.models import Base, Source
from nature.fetch import fetch_catalog
from nature.release_check import release_check
from nature.sources.http import LiveTransport, MissingFixture, RecordedTransport, RecordingTransport
from nature.sources.inaturalist import Inat
from nature.sources.taxref import french_name
from nature.sources.wikidata import external_ids

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "http"
FIXTURE_BASE = ROOT / "tests" / "fixtures" / "base"

QUERCUS_ROBUR = 56133
ERITHACUS_RUBECULA = 13094
BELLIS_PERENNIS = 55563
EUROPE_PLACE = 97391


def record_inat(transport: RecordingTransport) -> None:
    """Tâche 4 : /taxa (fr, en) et species_counts pour trois espèces témoins."""
    inat = Inat(transport)
    ids = [QUERCUS_ROBUR, ERITHACUS_RUBECULA, BELLIS_PERENNIS]
    # Un seul appel groupé : la réponse /taxa/<ids> contient bien `ancestors` (vérifié).
    inat.taxa(ids, "fr")
    inat.taxa(ids, "en")
    inat.species_counts(place_id=EUROPE_PLACE, taxon_ids=ids)


def record_wikidata_taxref(transport: RecordingTransport) -> None:
    """Tâche 5 : correspondances Wikidata/GBIF/TAXREF et nom français TAXREF de Quercus robur."""
    ids = external_ids(transport, [QUERCUS_ROBUR, ERITHACUS_RUBECULA, BELLIS_PERENNIS])
    taxref = ids[QUERCUS_ROBUR].taxref
    assert taxref is not None, "Wikidata ne donne pas de TAXREF pour Quercus robur"
    french_name(transport, taxref)


def record_fetch(transport: RecordingTransport) -> None:
    """Tâche 6 : tout ce que `fetch_catalog` demande pour la base de test (fr 6753, be 7008)."""
    fetch_catalog(load_base(FIXTURE_BASE), transport, date(2026, 12, 23))


class ReplayFirst:
    """Rejoue ce qui est déjà enregistré ; ne va sur le réseau que pour le reste."""

    def __init__(self, recorded: RecordedTransport, recording: RecordingTransport):
        self._recorded, self._recording = recorded, recording

    def _either(self, method: str, *args):
        try:
            return getattr(self._recorded, method)(*args)
        except MissingFixture:
            return getattr(self._recording, method)(*args)

    def get_json(self, url, params=None, headers=None):
        return self._either("get_json", url, params, headers)

    def head(self, url):
        return self._either("head", url)

    def get_status(self, url):
        return self._either("get_status", url)


def reachable_sources(base: Base) -> Base:
    """Les URL d'exemple de la base de test sont remplacées par une page qui existe."""
    sources = [Source(title="Exemple", url="https://www.inaturalist.org/")]
    species = []
    for s in base.species:
        update = {
            part: getattr(s, part).model_copy(update={"sources": sources})
            for part in ("habitat", "toxicity")
            if getattr(s, part)
        }
        species.append(s.model_copy(update=update))
    return base.model_copy(update={"species": species})


def record_release_check(transport: RecordingTransport) -> None:
    """Tâche 11 : photos (HEAD) et source de la base de test ; le reste est déjà enregistré."""
    base = reachable_sources(load_base(FIXTURE_BASE))
    replay = ReplayFirst(RecordedTransport(FIXTURES), transport)
    catalog = fetch_catalog(base, replay, date(2026, 12, 23))
    report = release_check(base, catalog, replay)
    print(f"  {len(report.problems)} problème(s) : {[p.kind for p in report.problems]}")


STEPS: dict[str, Callable[[RecordingTransport], None]] = {
    "inat": record_inat,
    "wikidata_taxref": record_wikidata_taxref,
    "fetch": record_fetch,
    "release_check": record_release_check,
}


def main(names: list[str]) -> None:
    transport = RecordingTransport(LiveTransport(), FIXTURES)
    for name in names or STEPS:
        print(f"enregistrement : {name}")
        STEPS[name](transport)


if __name__ == "__main__":
    main(sys.argv[1:])
