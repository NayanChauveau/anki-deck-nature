"""Enregistre les réponses réelles des API dans tests/fixtures/http/ (`make record`).

Seul endroit (avec fetch/propose/release-check) qui touche le réseau. Chaque tâche ajoute
sa fonction d'enregistrement à STEPS ; ne jamais écrire de fausses réponses à la main.
"""

import sys
from collections.abc import Callable
from pathlib import Path

from nature.sources.http import LiveTransport, RecordingTransport
from nature.sources.inaturalist import Inat

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "http"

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


STEPS: dict[str, Callable[[RecordingTransport], None]] = {
    "inat": record_inat,
}


def main(names: list[str]) -> None:
    transport = RecordingTransport(LiveTransport(), FIXTURES)
    for name in names or STEPS:
        print(f"enregistrement : {name}")
        STEPS[name](transport)


if __name__ == "__main__":
    main(sys.argv[1:])
