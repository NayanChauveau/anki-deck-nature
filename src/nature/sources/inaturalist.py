"""Client iNaturalist : taxons (noms, rangs, ancêtres, photos) et comptes d'espèces par lieu."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Protocol

from nature.sources.http import Transport

API = "https://api.inaturalist.org/v1"
ALLOWED_LICENSES = frozenset({"cc0", "cc-by", "cc-by-sa"})
PHOTO_BUCKET = "https://inaturalist-open-data.s3.amazonaws.com/photos"
TAXA_BATCH = 30
COUNTS_BATCH = 100
OBSERVATIONS_BATCH = 30
OBSERVATION_PHOTOS_PER_TAXON = 10


@dataclass(frozen=True)
class InatPhoto:
    id: int
    ext: str
    license: str  # "" quand la photo est tous droits réservés
    attribution: str


@dataclass(frozen=True)
class InatTaxon:
    id: int
    name: str
    rank: str
    is_active: bool
    synonym_ids: tuple[int, ...]
    common_name: str | None
    ancestors: tuple[tuple[str, str, int, str | None], ...]  # (rang, nom latin, id, nom commun)
    photos: tuple[InatPhoto, ...]


@dataclass(frozen=True)
class InatObservation:
    id: int
    taxon_id: int | None
    ancestor_ids: tuple[int, ...]
    photos: tuple[InatPhoto, ...]

    def is_of(self, taxon_id: int) -> bool:
        """The observation is identified as this taxon or one of its descendants."""
        return self.taxon_id == taxon_id or taxon_id in self.ancestor_ids


class PhotoRef(Protocol):
    """Toute photo identifiée par id et extension (InatPhoto ou photo du catalogue)."""

    @property
    def id(self) -> int: ...

    @property
    def ext(self) -> str: ...


def photo_url(photo: PhotoRef, size: str = "medium") -> str:
    return f"{PHOTO_BUCKET}/{photo.id}/{size}.{photo.ext}"


def photo_page(photo: PhotoRef) -> str:
    return f"https://www.inaturalist.org/photos/{photo.id}"


def _photo_ext(url: str) -> str:
    """Extension of the photo URL, case kept (S3 keys respect it); "jpg" when the URL has none."""
    name = url.split("?")[0].rsplit("/", 1)[-1]
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    return ext or "jpg"


def _photo(raw: dict) -> InatPhoto:
    ext = _photo_ext(raw["url"])
    return InatPhoto(
        id=raw["id"],
        ext=ext,
        license=(raw.get("license_code") or "").lower(),
        attribution=" ".join((raw.get("attribution") or "").split()),
    )


def observation_page(observation_id: int) -> str:
    return f"https://www.inaturalist.org/observations/{observation_id}"


def _observation_photos(raw: dict) -> tuple[InatPhoto, ...]:
    return tuple(_photo(p) for p in raw.get("photos") or ())


def _taxon(raw: dict) -> InatTaxon:
    return InatTaxon(
        id=raw["id"],
        name=raw["name"],
        rank=raw["rank"],
        is_active=raw.get("is_active", True),
        synonym_ids=tuple(raw.get("current_synonymous_taxon_ids") or ()),
        common_name=raw.get("preferred_common_name"),
        ancestors=tuple(
            (a["rank"], a["name"], a["id"], a.get("preferred_common_name"))
            for a in raw.get("ancestors") or ()
        ),
        photos=tuple(
            _photo(tp["photo"]) for tp in raw.get("taxon_photos") or () if tp.get("photo")
        ),
    )


def _batches(items: Sequence[int], size: int) -> Iterable[Sequence[int]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


class Inat:
    def __init__(self, transport: Transport):
        self._transport = transport
        self._totals: dict[int, int] = {}

    def country_total(self, place_id: int) -> int:
        """Observations research-grade non captives du lieu, tous taxons : l'effort
        d'observation du pays. Une requête par lieu, mémorisée pour la durée de l'objet."""
        if place_id not in self._totals:
            params: dict[str, str | int] = {
                "place_id": place_id,
                "quality_grade": "research",
                "captive": "false",
                "per_page": 0,
            }
            data = self._transport.get_json(f"{API}/observations", params)
            self._totals[place_id] = data["total_results"]
        return self._totals[place_id]

    def taxa(self, ids: Sequence[int], locale: str) -> dict[int, InatTaxon]:
        found: dict[int, InatTaxon] = {}
        for batch in _batches(list(ids), TAXA_BATCH):
            joined = ",".join(str(i) for i in batch)
            data = self._transport.get_json(f"{API}/taxa/{joined}", {"locale": locale})
            for raw in data["results"]:
                found[raw["id"]] = _taxon(raw)
        return found

    def taxon_observation_photos(self, taxon_id: int) -> list[tuple[int, InatPhoto]]:
        """(observation, photo) : première photo sous licence admise de chaque observation
        research-grade du taxon, les plus votées d'abord. Une seule requête."""
        params: dict[str, str | int] = {
            "taxon_id": taxon_id,
            "quality_grade": "research",
            "photo_license": ",".join(sorted(ALLOWED_LICENSES)),
            "order_by": "votes",
            "per_page": OBSERVATION_PHOTOS_PER_TAXON,
        }
        data = self._transport.get_json(f"{API}/observations", params)
        found: list[tuple[int, InatPhoto]] = []
        for raw in data["results"]:
            usable = [p for p in _observation_photos(raw) if p.license in ALLOWED_LICENSES]
            if usable:
                found.append((raw["id"], usable[0]))
        return found

    def observation_records(self, ids: Sequence[int]) -> dict[int, InatObservation]:
        """Chaque observation encore visible (taxon, photos) ; les absentes manquent."""
        found: dict[int, InatObservation] = {}
        for batch in _batches(list(ids), OBSERVATIONS_BATCH):
            joined = ",".join(str(i) for i in batch)
            data = self._transport.get_json(
                f"{API}/observations/{joined}", {"per_page": OBSERVATIONS_BATCH}
            )
            for raw in data["results"]:
                taxon = raw.get("taxon") or {}
                found[raw["id"]] = InatObservation(
                    id=raw["id"],
                    taxon_id=taxon.get("id"),
                    ancestor_ids=tuple(taxon.get("ancestor_ids") or ()),
                    photos=_observation_photos(raw),
                )
        return found

    def observations(self, ids: Sequence[int]) -> dict[int, tuple[InatPhoto, ...]]:
        """Photos actuelles de chaque observation encore visible ; les absentes manquent."""
        return {i: o.photos for i, o in self.observation_records(ids).items()}

    def species_counts(
        self,
        *,
        place_id: int,
        taxon_ids: Sequence[int],
        introduced: bool | None = None,
        per_page: int = 500,
        ranks: Sequence[str] = ("species",),
    ) -> dict[int, int]:
        """Comptes par taxon, un rang à la fois (`rank=species` écarte les complexes d'espèces)."""
        counts: dict[int, int] = {}
        for rank in ranks:
            for batch in _batches(list(taxon_ids), COUNTS_BATCH):
                params: dict[str, str | int] = {
                    "place_id": place_id,
                    "taxon_id": ",".join(str(i) for i in batch),
                    "quality_grade": "research",
                    "captive": "false",
                    "rank": rank,
                    "per_page": per_page,
                }
                if introduced:
                    params["introduced"] = "true"
                data = self._transport.get_json(f"{API}/observations/species_counts", params)
                for row in data["results"]:
                    counts[row["taxon"]["id"]] = row["count"]
        return counts
