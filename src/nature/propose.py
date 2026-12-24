"""Proposition de classement : candidats d'un groupe, triés par étendue en Europe."""

import csv
import math
from dataclasses import dataclass
from pathlib import Path

from nature.base.models import Base
from nature.fetch import common_countries
from nature.sources.http import Transport
from nature.sources.inaturalist import Inat

HEADER = [
    "rang",
    "score",
    "nom latin",
    "inat_id",
    "nom français",
    "observations europe",
    "pays courants",
    "id existant",
    "rang taxonomique",
]


@dataclass(frozen=True)
class Candidate:
    inat_id: int
    name: str
    common_name_fr: str | None
    europe_observations: int
    common_countries: int
    score: float
    species_id: str | None  # déjà dans la base
    rank: str = "species"  # "complex" : complexe d'espèces, pas une espèce du deck


def score(europe_observations: int, common_countries: int) -> float:
    return common_countries * math.log10(1 + europe_observations)


def propose(
    base: Base,
    transport: Transport,
    region_id: str,
    group_id: str,
    limit: int = 200,
    per_country: int = 30,
    include_complexes: bool = False,
) -> list[Candidate]:
    """Candidats = top `limit` de la région + top `per_country` de chaque pays de la région.

    Le haut de la région seul écarte les espèces très communes dans le sud mais moins
    photographiées au total (biais nord-ouest) ; les hauts par pays les remettent dans le lot.
    """
    region = next(r for r in base.regions if r.id == region_id)
    group = next(g for g in base.groups if g.id == group_id)
    inat = Inat(transport)
    ranks = ("species", "complex") if include_complexes else ("species",)
    europe = inat.species_counts(
        place_id=region.inat_place_id, taxon_ids=group.inat_taxa, per_page=limit, ranks=ranks
    )
    pool = sorted(europe, key=lambda i: -europe[i])[:limit]
    europe = {i: europe[i] for i in pool}
    extra: set[int] = set()
    for country in region.countries if per_country > 0 else ():
        tops = inat.species_counts(
            place_id=country.inat_place_id,
            taxon_ids=group.inat_taxa,
            per_page=per_country,
            ranks=ranks,
        )
        extra.update(sorted(tops, key=lambda i: -tops[i])[:per_country])
    missing = sorted(extra - europe.keys())
    if missing:  # une requête groupée pour les totaux Europe des espèces ajoutées
        counts = inat.species_counts(place_id=region.inat_place_id, taxon_ids=missing, ranks=ranks)
        europe.update({i: counts.get(i, 0) for i in missing})
    top = pool + missing
    common = {
        i: len(countries) for i, countries in common_countries(inat, region, top, ranks).items()
    }
    taxa = inat.taxa(top, "fr")
    known = {s.inat_taxon: s.id for s in base.species}
    candidates = [
        Candidate(
            inat_id=i,
            name=taxa[i].name if i in taxa else str(i),
            common_name_fr=taxa[i].common_name if i in taxa else None,
            europe_observations=europe[i],
            common_countries=common[i],
            score=score(europe[i], common[i]),
            species_id=known.get(i),
            rank=taxa[i].rank if i in taxa else "species",
        )
        for i in top
    ]
    return sorted(candidates, key=lambda c: (-c.score, c.name))


def write_proposals(candidates: list[Candidate], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(HEADER)
        for rank, c in enumerate(candidates, start=1):
            writer.writerow(
                [
                    rank,
                    f"{c.score:.2f}",
                    c.name,
                    c.inat_id,
                    c.common_name_fr or "",
                    c.europe_observations,
                    c.common_countries,
                    c.species_id or "",
                    c.rank,
                ]
            )
