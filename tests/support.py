"""Aides communes aux tests et à scripts/record_fixtures.py."""

from nature.base.models import Base, Source
from nature.sources.http import MissingFixture, RecordedTransport

OBSERVATIONS = "https://api.inaturalist.org/v1/observations"


class RecordedWithoutObservations(RecordedTransport):
    """Recorded responses; the observation-photo fallback (not yet recorded by `make record`)
    answers "no observation" so that the recorded species keep the photos of their taxon."""

    def get_json(self, url, params=None, headers=None, retries=None):
        try:
            return super().get_json(url, params, headers, retries)
        except MissingFixture:
            if url == OBSERVATIONS:
                return {"results": []}
            raise


def with_reachable_sources(base: Base, url: str) -> Base:
    """Les URL d'exemple de la base de test ne sont pas de vraies pages : on les remplace."""
    sources = [Source(title="Exemple", url=url)]
    species = []
    for s in base.species:
        update = {
            part: getattr(s, part).model_copy(update={"sources": sources})
            for part in ("habitat", "toxicity")
            if getattr(s, part)
        }
        species.append(s.model_copy(update=update))
    return base.model_copy(update={"species": species})
