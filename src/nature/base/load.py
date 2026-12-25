"""Read the editorial base from `<root>/data/`."""

from pathlib import Path

import yaml
from pydantic import TypeAdapter, ValidationError

from nature.base.models import (
    Base,
    FamilyNames,
    Group,
    Level,
    Region,
    Species,
    ToxicityReview,
)


class BaseError(ValueError):
    """A base file is unreadable or invalid; the message starts with the file name."""


def _read_yaml(path: Path, label: str):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise BaseError(f"{label}: {exc}") from exc


def _read_mapping(path: Path, label: str) -> dict:
    raw = _read_yaml(path, label)
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise BaseError(f"{label}: expected a mapping at the top level")
    return raw


def _validate[T](adapter: TypeAdapter[T], raw, label: str) -> T:
    try:
        return adapter.validate_python(raw)
    except ValidationError as exc:
        raise BaseError(f"{label}: {exc}") from exc


def _check_country_codes(raw_species, label: str) -> None:
    """YAML lit `no` (Norvège) non quoté comme le booléen faux : message clair, fiche nommée."""
    for entry in raw_species if isinstance(raw_species, list) else ():
        if not isinstance(entry, dict):
            continue
        countries = entry.get("countries")
        lists = {"native_in": entry.get("native_in"), "introduced_in": entry.get("introduced_in")}
        if isinstance(countries, dict):
            lists |= {f"countries.{k}": countries.get(k) for k in ("exclude", "include")}
        for field, codes in lists.items():
            if isinstance(codes, list) and any(isinstance(c, bool) for c in codes):
                raise BaseError(
                    f"{label}: fiche {entry.get('id', '?')}, {field} : un code pays vaut un "
                    'booléen YAML — mettre les codes pays entre guillemets ("no" = Norvège)'
                )


def _read_ids(path: Path) -> frozenset[str]:
    if not path.exists():
        return frozenset()
    lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return frozenset(line for line in lines if line and not line.startswith("#"))


def load_base(root: Path) -> Base:
    data = root / "data"

    def listed(name: str, key: str, model: type):
        raw = _read_mapping(data / f"{name}.yml", f"{name}.yml")
        return _validate(TypeAdapter(list[model]), raw.get(key, []), f"{name}.yml")

    species: list[Species] = []
    for path in sorted((data / "species").glob("*.yml")):
        label = f"species/{path.name}"
        raw = _read_mapping(path, label)
        _check_country_codes(raw.get("species", []), label)
        species.extend(_validate(TypeAdapter(list[Species]), raw.get("species", []), label))

    reviews_raw = _read_mapping(data / "toxicity-reviews.yml", "toxicity-reviews.yml")
    reviews = _validate(TypeAdapter(dict[str, ToxicityReview]), reviews_raw, "toxicity-reviews.yml")

    families_path = data / "families.yml"
    families = (
        _validate(
            TypeAdapter(dict[str, FamilyNames]),
            _read_mapping(families_path, "families.yml"),
            "families.yml",
        )
        if families_path.exists()
        else {}
    )

    return Base(
        levels=listed("levels", "levels", Level),
        regions=listed("regions", "regions", Region),
        groups=listed("groups", "groups", Group),
        species=species,
        toxicity_reviews=reviews,
        retired_species=_read_ids(data / "retired-species.txt"),
        retired_cards=_read_ids(data / "retired-cards.txt"),
        families=families,
    )
