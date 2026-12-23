"""Correspondance iNaturalist -> Wikidata, GBIF, TAXREF via une requête SPARQL (QLever)."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from nature.sources.http import Transport

ENDPOINT = "https://qlever.dev/api/wikidata"
BATCH = 200
HEADERS = {"Accept": "application/sparql-results+json"}

QUERY = """PREFIX wdt: <http://www.wikidata.org/prop/direct/>
SELECT ?item ?inat ?gbif ?taxref WHERE {{
  VALUES ?inat {{ {values} }}
  ?item wdt:P3151 ?inat .
  OPTIONAL {{ ?item wdt:P846 ?gbif }}
  OPTIONAL {{ ?item wdt:P3186 ?taxref }}
}}"""


@dataclass(frozen=True)
class ExternalIds:
    wikidata: str | None
    gbif: int | None
    taxref: int | None


def _qid_number(qid: str) -> int:
    return int(qid[1:])


def _smallest(values: set[int]) -> int | None:
    return min(values) if values else None


def external_ids(transport: Transport, inat_ids: Sequence[int]) -> dict[int, ExternalIds]:
    result = {inat_id: ExternalIds(None, None, None) for inat_id in inat_ids}
    for start in range(0, len(inat_ids), BATCH):
        batch = inat_ids[start : start + BATCH]
        query = QUERY.format(values=" ".join(f'"{inat_id}"' for inat_id in batch))
        data = transport.get_json(ENDPOINT, {"query": query}, HEADERS)
        # inat -> Q-id -> (gbif possibles, taxref possibles)
        items: dict[int, dict[str, tuple[set[int], set[int]]]] = defaultdict(dict)
        for row in data["results"]["bindings"]:
            qid = row["item"]["value"].rsplit("/", 1)[-1]
            gbifs, taxrefs = items[int(row["inat"]["value"])].setdefault(qid, (set(), set()))
            if "gbif" in row:
                gbifs.add(int(row["gbif"]["value"]))
            if "taxref" in row:
                taxrefs.add(int(row["taxref"]["value"]))
        for inat_id, candidates in items.items():
            # Un élément avec GBIF d'abord, puis le plus petit Q-id.
            qid = min(candidates, key=lambda q: (not candidates[q][0], _qid_number(q)))
            gbifs, taxrefs = candidates[qid]
            result[inat_id] = ExternalIds(qid, _smallest(gbifs), _smallest(taxrefs))
    return result
