"""Editorial rules of the base that the schema alone cannot express."""

import re
from collections import Counter
from dataclasses import dataclass

from nature.base.models import (
    Base,
    Catalog,
    CountryOverrides,
    ObservationPhoto,
    Species,
    Taxon,
    Text,
    photo_choice_id,
)
from nature.base.review import toxicity_state

FORBIDDEN_WORDS = ("comestible", "sans danger", "inoffensi", "edible", "safe to eat", "harmless")
REFERENCE_FORBIDDEN_FIELDS = ("level", "region", "group", "note", "habitat", "toxicity")


def forbidden_in(text: str) -> list[str]:
    """Forbidden words found in a text (casefolded, any whitespace incl. NBSP collapsed)."""
    folded = re.sub(r"\s+", " ", text.casefold())
    return [word for word in FORBIDDEN_WORDS if word in folded]


@dataclass(frozen=True)
class Issue:
    path: str
    message: str


def _texts(species: Species) -> list[tuple[str, Text]]:
    found: list[tuple[str, Text]] = []
    if species.note:
        found.append(("note", species.note))
    if species.habitat:
        found.append(("habitat.text", species.habitat.text))
    if species.toxicity:
        found.append(("toxicity.parts", species.toxicity.parts))
        found.append(("toxicity.text", species.toxicity.text))
    for i, confusion in enumerate(species.confusions):
        found.append((f"confusions[{i}].criterion", confusion.criterion))
    return found


def _unique_and_retired(base: Base) -> list[Issue]:
    issues: list[Issue] = []
    ids = Counter(s.id for s in base.species)
    taxa = Counter(s.inat_taxon for s in base.species)
    for s in base.species:
        if ids[s.id] > 1:
            issues.append(Issue(s.id, "identifiant d'espèce en double"))
        if s.id in base.retired_species:
            issues.append(
                Issue(s.id, "identifiant retiré (retired-species.txt), jamais réutilisable")
            )
        if taxa[s.inat_taxon] > 1:
            issues.append(Issue(s.id, f"taxon iNaturalist {s.inat_taxon} en double"))
    return issues


def _role(base: Base, s: Species) -> list[Issue]:
    issues: list[Issue] = []
    if s.role == "reference":
        for field in REFERENCE_FORBIDDEN_FIELDS:
            if getattr(s, field) is not None:
                issues.append(Issue(f"{s.id}.{field}", "interdit pour une espèce de référence"))
        return issues
    if s.level is None:
        issues.append(Issue(f"{s.id}.level", "niveau manquant"))
    elif s.level not in {lv.number for lv in base.levels}:
        issues.append(Issue(f"{s.id}.level", f"niveau inconnu : {s.level}"))
    if s.region is None:
        issues.append(Issue(f"{s.id}.region", "région manquante"))
    elif s.region not in {r.id for r in base.regions}:
        issues.append(Issue(f"{s.id}.region", f"région inconnue : {s.region}"))
    if s.group is None:
        issues.append(Issue(f"{s.id}.group", "groupe manquant"))
    elif s.group not in {g.id for g in base.groups}:
        issues.append(Issue(f"{s.id}.group", f"groupe inconnu : {s.group}"))
    return issues


def _native_in(base: Base, s: Species) -> list[Issue]:
    """`native_in` / `introduced_in` name countries of the species' region (any region for a
    reference), and never the same country."""
    regions = [r for r in base.regions if s.role == "reference" or r.id == s.region]
    known = {c.code for r in regions for c in r.countries}
    issues = [
        Issue(f"{s.id}.{field}", f"pays inconnu dans la région : {code}")
        for field, codes in (("native_in", s.native_in), ("introduced_in", s.introduced_in))
        for code in codes or ()
        if code not in known
    ]
    both = sorted(set(s.native_in or ()) & set(s.introduced_in or ()))
    if both:
        issues.append(
            Issue(f"{s.id}.introduced_in", f"pays aussi dans native_in : {', '.join(both)}")
        )
    return issues


def _country_overrides(base: Base, s: Species) -> list[Issue]:
    """`countries` names countries of the region, and never both excludes and includes one."""
    if not s.countries:
        return []
    regions = [r for r in base.regions if s.role == "reference" or r.id == s.region]
    known = {c.code for r in regions for c in r.countries}
    issues = [
        Issue(f"{s.id}.countries.{kind}", f"pays inconnu dans la région : {code}")
        for kind in ("exclude", "include")
        for code in getattr(s.countries, kind)
        if code not in known
    ]
    both = sorted(set(s.countries.exclude) & set(s.countries.include))
    if both:
        issues.append(
            Issue(f"{s.id}.countries", f"pays à la fois exclu et inclus : {', '.join(both)}")
        )
    return issues


def _reviewed(base: Base, s: Species) -> list[Issue]:
    issues: list[Issue] = []
    if s.role != "deck" or s.status != "reviewed":
        return issues
    if s.note is None:
        issues.append(Issue(f"{s.id}.note", "note manquante pour une fiche relue"))
    if s.habitat is None:
        issues.append(Issue(f"{s.id}.habitat", "habitat manquant pour une fiche relue"))
    if s.toxicity is not None and toxicity_state(base, s) != "approved":
        issues.append(
            Issue(f"{s.id}.toxicity", "toxicité en attente de la validation de Nayan (make review)")
        )
    return issues


def _forbidden_words(s: Species) -> list[Issue]:
    issues: list[Issue] = []
    for path, text in _texts(s):
        for lang in ("fr", "en"):
            for word in forbidden_in(getattr(text, lang)):
                issues.append(Issue(f"{s.id}.{path}", f"mot interdit « {word} » ({lang})"))
    for lang, name in (s.names or {}).items():
        for word in forbidden_in(name):
            issues.append(Issue(f"{s.id}.names.{lang}", f"mot interdit « {word} » ({lang})"))
    return issues


def _confusions(base: Base, s: Species) -> list[Issue]:
    issues: list[Issue] = []
    known = {sp.id for sp in base.species}
    for i, confusion in enumerate(s.confusions):
        path = f"{s.id}.confusions[{i}].with"
        if confusion.with_ == s.id:
            issues.append(Issue(path, "une espèce ne peut pas être confondue avec elle-même"))
        elif confusion.with_ not in known:
            issues.append(Issue(path, f"espèce inconnue : {confusion.with_}"))
    return issues


def _family_names_missing(base: Base, s: Species, taxon: Taxon) -> bool:
    """The family card of a kept species needs a name in both languages."""
    if s.role != "deck" or s.status != "reviewed" or not taxon.family:
        return False
    editorial = base.families.get(taxon.family)
    return not editorial and not all(taxon.family_names.get(lang) for lang in ("fr", "en"))


def _catalog_issues(base: Base, catalog: Catalog) -> list[Issue]:
    issues: list[Issue] = []
    asked: set[str] = set()
    for s in base.species:
        taxon = catalog.taxa.get(s.id)
        if taxon is None:
            issues.append(Issue(s.id, "absente du catalogue, lancer make fetch"))
            continue
        if s.role == "deck" and taxon.rank != "species":
            issues.append(Issue(s.id, f"le rang doit être « species », pas « {taxon.rank} »"))
        if s.role == "deck" and s.status == "reviewed" and not taxon.photos:
            issues.append(Issue(s.id, "aucune photo utilisable"))
        if _family_names_missing(base, s, taxon) and taxon.family not in asked:
            asked.add(taxon.family)
            issues.append(Issue(s.id, f"ajouter {taxon.family} à data/families.yml (fr et en)"))
        if any(not p.ext for p in taxon.photos):
            issues.append(Issue(s.id, "catalogue périmé, lancer make fetch"))
        issues += _confusion_photos(base, catalog, s)
        issues += _drift(s, taxon)
    return issues


def _confusion_photos(base: Base, catalog: Catalog, s: Species) -> list[Issue]:
    """A chosen pair photo must exist in the catalog of each reviewed species."""
    by_id = base.species_by_id()
    issues: list[Issue] = []
    for i, confusion in enumerate(s.confusions):
        other = by_id.get(confusion.with_)
        for owner, field, index in (
            (s, "photo", confusion.photo),
            (other, "other_photo", confusion.other_photo),
        ):
            if owner is None or owner.role != "deck" or owner.status != "reviewed":
                continue
            taxon = catalog.taxa.get(owner.id)
            if taxon is not None and len(taxon.photos) < index:
                issues.append(
                    Issue(
                        f"{s.id}.confusions[{i}].{field}",
                        f"{owner.id} n'a pas de photo {index} dans le catalogue",
                    )
                )
    return issues


def _photos_match(wanted: list, taxon: Taxon) -> bool:
    """Same photos in the same order; a pinned photo must also come from its observation."""
    if [photo_choice_id(c) for c in wanted] != [p.id for p in taxon.photos]:
        return False
    return all(
        c.observation == p.observation
        for c, p in zip(wanted, taxon.photos, strict=True)
        if isinstance(c, ObservationPhoto)
    )


def _countries_match(overrides: CountryOverrides, taxon: Taxon) -> bool:
    """What the catalog can show of the overrides: excluded are gone, included are there."""
    have = set(taxon.countries)
    return not (have & set(overrides.exclude)) and set(overrides.include) <= have


def _drift(s: Species, taxon: Taxon) -> list[Issue]:
    """The catalog no longer matches what the species file asks for."""
    stale = Issue(s.id, "catalogue périmé, lancer make fetch")
    if taxon.inat_id != s.inat_taxon:
        return [stale]
    if s.photos is not None and not _photos_match(s.photos, taxon):
        return [stale]
    if any(
        taxon.countries[code].introduced for code in s.native_in or () if code in taxon.countries
    ):
        return [stale]
    if any(
        not taxon.countries[code].introduced
        for code in s.introduced_in or ()
        if code in taxon.countries
    ):
        return [stale]
    if s.countries and not _countries_match(s.countries, taxon):
        return [stale]
    if any(taxon.names.get(lang) != name for lang, name in (s.names or {}).items()):
        return [stale]
    return []


def validate(base: Base, catalog: Catalog | None = None) -> list[Issue]:
    """All rule violations of the base, plus the catalog rules when a catalog is given."""
    issues = _unique_and_retired(base)
    for s in base.species:
        issues += _role(base, s)
        issues += _native_in(base, s)
        issues += _country_overrides(base, s)
        issues += _reviewed(base, s)
        issues += _forbidden_words(s)
        issues += _confusions(base, s)
    known = {s.id for s in base.species}
    for sp_id in base.toxicity_reviews:
        if sp_id not in known:
            issues.append(Issue(sp_id, "validation de toxicité pour une espèce inconnue"))
    if catalog is not None:
        issues += _catalog_issues(base, catalog)
    return issues
