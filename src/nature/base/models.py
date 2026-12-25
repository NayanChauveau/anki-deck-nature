"""Editorial models of the naturalist base (species fiches, levels, groups, regions)."""

from collections.abc import Iterable
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, TypeAdapter, field_validator

LANGS = ("fr", "en")
HABITATS = (
    "broadleaf-forest",
    "conifer-forest",
    "hedges-edges",
    "scrub",
    "grassland",
    "farmland",
    "wetland",
    "fresh-water",
    "coast",
    "mountain",
    "towns-gardens",
)

Severity = Literal["irritant", "toxic", "very-toxic", "deadly"]
Target = Literal["humans", "children", "dogs", "cats", "horses", "livestock"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Text(Strict):
    fr: str
    en: str

    @field_validator("fr", "en")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("text must not be empty")
        return value


class Source(Strict):
    title: str
    url: HttpUrl


class Habitat(Strict):
    milieus: list[Literal[*HABITATS]] = Field(min_length=1)
    text: Text
    sources: list[Source] = Field(min_length=1)


class Toxicity(Strict):
    parts: Text
    targets: list[Target] = Field(min_length=1)
    severity: Severity
    text: Text
    sources: list[Source] = Field(min_length=1)


class Confusion(Strict):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    with_: str = Field(alias="with")
    criterion: Text
    # Which catalog photo (1 or 2) the pair card shows for the citing species / the other one.
    photo: int = Field(default=1, ge=1, le=2)
    other_photo: int = Field(default=1, ge=1, le=2)
    # Optional references backing the criterion (shown on the pair card, checked at release).
    sources: list[Source] = Field(default_factory=list)


class ObservationPhoto(Strict):
    """A photo pinned to the observation it comes from: stable, unlike a ranking of votes."""

    observation: int
    photo: int


PhotoChoice = int | ObservationPhoto


def photo_choice_id(choice: PhotoChoice) -> int:
    return choice.photo if isinstance(choice, ObservationPhoto) else choice


CountryCode = Annotated[str, Field(pattern=r"^[a-z]{2}$")]


class CountryOverrides(Strict):
    """Editorial correction of the computed common countries of a species."""

    exclude: list[CountryCode] = Field(default_factory=list)
    include: list[CountryCode] = Field(default_factory=list)

    def apply(self, computed: Iterable[str]) -> set[str]:
        return (set(computed) - set(self.exclude)) | set(self.include)


class Species(Strict):
    id: str = Field(pattern=r"^sp-\d{6}$")
    inat_taxon: int
    role: Literal["deck", "reference"] = "deck"
    level: int | None = None
    region: str | None = None
    group: str | None = None
    status: Literal["draft", "reviewed"] = "draft"
    note: Text | None = None  # "à retenir": 2 or 3 clues, one sentence per line
    habitat: Habitat | None = None
    toxicity: Toxicity | None = None
    confusions: list[Confusion] = Field(default_factory=list)
    photos: list[PhotoChoice] | None = None  # int: taxon photo; else pinned to an observation
    names: dict[str, str] | None = None
    # countries where the species is never shown as introduced, whatever iNaturalist's flags say
    native_in: list[CountryCode] | None = None
    # countries where the species is always shown as introduced, whatever iNaturalist's flags say
    introduced_in: list[CountryCode] | None = None
    # countries removed from / added to the computed common countries (see docs/classement.md)
    countries: CountryOverrides | None = None


class Country(Strict):
    code: str = Field(pattern=r"^[a-z]{2}$")
    name: Text
    inat_place_id: int


class Region(Strict):
    id: str
    name: Text
    inat_place_id: int
    countries: list[Country]


class Group(Strict):
    id: str
    name: Text
    inat_taxa: list[int] = Field(min_length=1)


class Level(Strict):
    number: int
    name: Text


class ToxicityReview(Strict):
    by: str
    on: date
    hash: str


class FamilyNames(Strict):
    """Editorial vernacular names of a botanical/zoological family."""

    fr: str = Field(min_length=1)
    en: str = Field(min_length=1)


class Base(Strict):
    levels: list[Level]
    regions: list[Region]
    groups: list[Group]
    species: list[Species]
    toxicity_reviews: dict[str, ToxicityReview]
    retired_species: frozenset[str]
    retired_cards: frozenset[str]
    families: dict[str, FamilyNames] = {}  # latin family -> vernacular names (optional file)

    def species_by_id(self) -> dict[str, Species]:
        return {s.id: s for s in self.species}


class Photo(Strict):
    id: int
    ext: str
    license: Literal["cc0", "cc-by", "cc-by-sa"]
    attribution: str
    observation: int | None = None  # set when the photo comes from an observation, not the taxon


class Presence(Strict):
    observations: int
    introduced: bool


class Taxon(Strict):
    inat_id: int
    name: str
    rank: str
    family: str
    family_names: dict[str, str]
    order: str
    names: dict[str, str]
    photos: list[Photo]
    wikidata: str | None
    gbif: int | None
    taxref: int | None
    europe_observations: int
    countries: dict[str, Presence]


class Catalog(Strict):
    fetched_on: date
    taxa: dict[str, Taxon]


def base_json_schema() -> dict:
    """JSON Schema of the hand-edited files, keyed by file, for editors."""
    parts = {
        "levels": TypeAdapter(list[Level]).json_schema(),
        "regions": TypeAdapter(list[Region]).json_schema(),
        "groups": TypeAdapter(list[Group]).json_schema(),
        "species": TypeAdapter(list[Species]).json_schema(),
        "toxicity-reviews": TypeAdapter(dict[str, ToxicityReview]).json_schema(),
        "families": TypeAdapter(dict[str, FamilyNames]).json_schema(),
    }
    defs: dict = {}
    for part in parts.values():
        defs.update(part.pop("$defs", {}))  # refs are root-relative: hoist to the root
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Nature base",
        "type": "object",
        "properties": parts,
        "$defs": defs,
    }
