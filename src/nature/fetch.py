"""Catalogue importé : iNaturalist, Wikidata et TAXREF réunis dans `data/catalog.yml`."""

import os
import statistics
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import yaml
from pydantic import ValidationError

from nature.base.models import (
    Base,
    Catalog,
    Country,
    CountryOverrides,
    ObservationPhoto,
    Photo,
    Presence,
    Region,
    Species,
    Taxon,
)
from nature.sources.http import Transport
from nature.sources.inaturalist import (
    ALLOWED_LICENSES,
    Inat,
    InatObservation,
    InatPhoto,
    InatTaxon,
)
from nature.sources.taxref import TaxrefMissing, french_name
from nature.sources.wikidata import ExternalIds, external_ids

COMMON_THRESHOLD = 20  # observations minimales pour qu'un pays compte comme lieu de vie courant
# Règle d'effort d'observation (voir docs/classement.md), calibrée sur des cas de référence :
# part de l'espèce dans les observations d'un pays >= RELATIVE_SHARE x part de référence, la
# référence étant la médiane des REFERENCE_TOP meilleures parts parmi les pays dont le total
# (tous taxons) atteint MIN_COUNTRY_TOTAL. Les petits pays sont jugés, jamais pris pour référence.
RELATIVE_SHARE = 0.07
MIN_COUNTRY_TOTAL = 500_000
REFERENCE_TOP = 3
PHOTOS_PER_TAXON = 2
LANGS = ("fr", "en")
HEADER = "# Généré par make fetch le {day}. Ne pas modifier à la main.\n"


class FetchError(ValueError):
    """Le catalogue ne peut pas être construit ou lu ; rien n'a été écrit."""


def is_retired(taxon: InatTaxon) -> bool:
    """Taxon inactif ou fusionné : la base doit pointer vers un autre taxon."""
    return not taxon.is_active or bool(taxon.synonym_ids)


def replaced_by(taxon: InatTaxon) -> str:
    return ", ".join(str(i) for i in taxon.synonym_ids) or "aucun taxon"


def _problems(base: Base, found: dict[int, InatTaxon]) -> list[str]:
    lines = []
    for s in base.species:
        taxon = found.get(s.inat_taxon)
        if taxon is None:
            lines.append(f"{s.id} : taxon {s.inat_taxon} introuvable chez iNaturalist")
        elif is_retired(taxon):
            lines.append(
                f"{s.id} ({taxon.name}) : taxon {taxon.id} inactif ou fusionné, "
                f"remplacé par {replaced_by(taxon)}"
            )
    return lines


def _usable(photos: Sequence[InatPhoto]) -> list[InatPhoto]:
    return [p for p in photos if p.license in ALLOWED_LICENSES]


def _pinned(
    species: Species, taxon: InatTaxon, choice: ObservationPhoto, record: InatObservation | None
) -> tuple[InatPhoto, int]:
    """La photo d'une observation désignée : rattachée, sous licence admise, du bon taxon."""
    where = f"{species.id} : observation {choice.observation}, photo {choice.photo}"
    if record is None:
        raise FetchError(f"{where} : observation introuvable chez iNaturalist")
    photo = next((p for p in record.photos if p.id == choice.photo), None)
    if photo is None:
        raise FetchError(f"{where} : la photo n'est pas attachée à cette observation")
    if photo.license not in ALLOWED_LICENSES:
        raise FetchError(f"{where} : licence non admise ({photo.license or 'aucune'})")
    if not record.is_of(taxon.id):
        raise FetchError(f"{where} : l'observation montre un autre taxon que {taxon.name}")
    return photo, choice.observation


def _photos(
    species: Species,
    taxon: InatTaxon,
    inat: Inat,
    pinned: dict[int, InatObservation] | None = None,
) -> list[Photo]:
    """Photos du taxon d'abord ; observations research-grade seulement si elles manquent."""
    observed: list[tuple[int, InatPhoto]] | None = None

    def from_observations() -> list[tuple[int, InatPhoto]]:
        nonlocal observed
        if observed is None:  # une seule requête par espèce
            observed = inat.taxon_observation_photos(taxon.id)
        return observed

    chosen: list[tuple[InatPhoto, int | None]] = []
    if species.photos is not None:
        by_id = {p.id: p for p in taxon.photos}
        for choice in species.photos:
            if isinstance(choice, ObservationPhoto):
                chosen.append(
                    _pinned(species, taxon, choice, (pinned or {}).get(choice.observation))
                )
                continue
            photo_id = choice
            found: tuple[InatPhoto, int | None] | None = None
            if photo_id in by_id:
                found = (by_id[photo_id], None)
            else:
                found = next(((p, o) for o, p in from_observations() if p.id == photo_id), None)
            if found is None or found[0].license not in ALLOWED_LICENSES:
                raise FetchError(
                    f"{species.id} : photo {photo_id} absente de {taxon.name} "
                    "ou sous une licence non admise"
                )
            chosen.append(found)
    else:
        chosen = [(p, None) for p in _usable(taxon.photos)[:PHOTOS_PER_TAXON]]
        if len(chosen) < PHOTOS_PER_TAXON:
            have = {p.id for p, _ in chosen}
            for observation, photo in from_observations():
                if len(chosen) == PHOTOS_PER_TAXON:
                    break
                if photo.id not in have:
                    have.add(photo.id)
                    chosen.append((photo, observation))
    return [
        Photo(id=p.id, ext=p.ext, license=p.license, attribution=p.attribution, observation=obs)
        for p, obs in chosen
    ]


def _ancestor(taxon: InatTaxon, rank: str) -> tuple[str, str | None]:
    for ancestor_rank, latin, _, common in taxon.ancestors:
        if ancestor_rank == rank:
            return latin, common
    return "", None


def _names(
    species: Species, by_lang: dict[str, InatTaxon], taxref: int | None, transport: Transport
) -> dict[str, str]:
    overrides = species.names or {}
    names: dict[str, str] = {}
    for lang in LANGS:
        name = overrides.get(lang)
        if not name and lang == "fr" and taxref is not None:
            try:
                name = french_name(transport, taxref)
            except TaxrefMissing:  # id périmé côté Wikidata : nom iNaturalist, signalé en release
                name = None
        name = name or by_lang[lang].common_name
        if name:
            names[lang] = name
    return names


def _regions_of(base: Base) -> dict[str, list[Region]]:
    """Régions de chaque espèce ; une référence prend celle de la première fiche qui la cite."""
    regions = {r.id: r for r in base.regions}
    cited_by: dict[str, str] = {}
    for s in base.species:
        if s.role == "deck" and s.region in regions:
            for confusion in s.confusions:
                cited_by.setdefault(confusion.with_, s.region)
    result: dict[str, list[Region]] = {}
    for s in base.species:
        region_id = s.region if s.role == "deck" else cited_by.get(s.id)
        result[s.id] = [regions[region_id]] if region_id in regions else list(base.regions)
    return result


def select_common(
    seen: dict[str, dict[int, int]], totals: dict[str, int], taxon_ids: Sequence[int]
) -> dict[int, dict[str, int]]:
    """La règle, sans réseau : {taxon: {code du pays: observations}} des pays courants.

    `seen[code][taxon]` : observations du taxon dans le pays ; `totals[code]` : observations
    research-grade non captives du pays, tous taxons."""
    found: dict[int, dict[str, int]] = {}
    for taxon_id in taxon_ids:
        shares = {
            code: seen[code].get(taxon_id, 0) / total for code, total in totals.items() if total > 0
        }
        big = [
            shares[c] for c, total in totals.items() if c in shares and total >= MIN_COUNTRY_TOTAL
        ]
        top = sorted(big or shares.values(), reverse=True)[:REFERENCE_TOP]
        reference = statistics.median(top) if top else 0.0
        found[taxon_id] = {
            code: seen[code][taxon_id]
            for code, share in shares.items()
            if seen[code].get(taxon_id, 0) >= COMMON_THRESHOLD
            and share >= RELATIVE_SHARE * reference
        }
    return found


def common_countries(
    inat: Inat, region: Region, taxon_ids: Sequence[int], ranks: Sequence[str] = ("species",)
) -> dict[int, dict[str, int]]:
    """Pays courants de chaque taxon : {taxon: {code du pays: observations}}.

    Règle unique, partagée par fetch, propose et release-check (voir `select_common`) ; les
    totaux des pays sont demandés une fois par `Inat`."""
    seen = {
        c.code: inat.species_counts(place_id=c.inat_place_id, taxon_ids=taxon_ids, ranks=ranks)
        for c in region.countries
    }
    totals = {c.code: inat.country_total(c.inat_place_id) for c in region.countries}
    return select_common(seen, totals, taxon_ids)


def observations(
    inat: Inat, base: Base, taxon_of: dict[str, int]
) -> tuple[dict[str, int], dict[str, dict[str, Presence]]]:
    """Total sur la région (première région de l'espèce) et présence par pays."""
    regions_of = _regions_of(base)
    europe: dict[str, int] = {}
    countries: dict[str, dict[str, Presence]] = {s.id: {} for s in base.species}
    native = {s.id: set(s.native_in or ()) for s in base.species}
    alien = {s.id: set(s.introduced_in or ()) for s in base.species}
    overrides = {s.id: s.countries for s in base.species if s.countries}
    for region in base.regions:
        members = [sp for sp, rs in regions_of.items() if region in rs]
        if not members:
            continue
        ids = [taxon_of[sp] for sp in members]
        totals = inat.species_counts(place_id=region.inat_place_id, taxon_ids=ids)
        for sp in members:
            if sp not in europe:  # première région de l'espèce
                europe[sp] = totals.get(taxon_of[sp], 0)
        common = common_countries(inat, region, ids)
        for country in region.countries:
            present = [
                sp
                for sp in members
                if _is_present(country.code, common[taxon_of[sp]], overrides.get(sp))
            ]
            found = _presence(inat, country, present, taxon_of, common, native, alien)
            for sp, presence in found.items():
                countries[sp][country.code] = presence
    return europe, countries


def _is_present(code: str, common: dict[str, int], overrides: CountryOverrides | None) -> bool:
    """Computed common countries, with the editorial `countries` overrides applied."""
    return code in (overrides.apply(common) if overrides else common)


def _presence(
    inat: Inat,
    country: Country,
    present: list[str],
    taxon_of: dict[str, int],
    common: dict[int, dict[str, int]],
    native: dict[str, set[str]],
    alien: dict[str, set[str]],
) -> dict[str, Presence]:
    if not present:
        return {}
    ids = [taxon_of[sp] for sp in present]
    introduced = inat.species_counts(place_id=country.inat_place_id, taxon_ids=ids, introduced=True)
    found = {}
    for sp in present:
        total = common[taxon_of[sp]].get(country.code, 0)  # 0 for an included country
        # « introduite » : plus de la moitié des observations du pays le sont, sauf si la fiche
        # déclare l'espèce indigène (`native_in`) : l'éditorial l'emporte sur les drapeaux d'iNat.
        flagged = introduced.get(taxon_of[sp], 0) * 2 > total
        # `introduced_in` force l'inverse : introduite dans ce pays, quels que soient les drapeaux.
        is_alien = country.code in alien[sp] or (flagged and country.code not in native[sp])
        found[sp] = Presence(observations=total, introduced=is_alien)
    return found


def recountry(base: Base, catalog: Catalog) -> Catalog:
    """Réapplique `countries` et `native_in` des fiches au catalogue, sans réseau.

    Le catalogue ne garde que les pays retenus : un pays exclu disparaît, un pays inclus absent
    entre avec Presence(0, False) (un `fetch` complet lira ses vrais drapeaux). Retirer une
    exclusion d'une fiche exige un `make fetch` : la donnée du pays n'est plus stockée.
    `native_in` passe à faux le drapeau « introduite », `introduced_in` le passe à vrai ;
    en retirer un exige aussi un `make fetch`."""
    order = {c.code: i for r in base.regions for i, c in enumerate(r.countries)}
    taxa = dict(catalog.taxa)
    for s in base.species:
        taxon = taxa.get(s.id)
        if taxon is None or not (s.countries or s.native_in or s.introduced_in):
            continue
        wanted = s.countries.apply(taxon.countries) if s.countries else set(taxon.countries)
        countries = {c: p for c, p in taxon.countries.items() if c in wanted}
        for code in wanted - set(countries):
            countries[code] = Presence(observations=0, introduced=False)
        for code in s.native_in or ():  # l'éditorial l'emporte sur les drapeaux d'iNat
            if code in countries and countries[code].introduced:
                countries[code] = countries[code].model_copy(update={"introduced": False})
        for code in s.introduced_in or ():
            if code in countries and not countries[code].introduced:
                countries[code] = countries[code].model_copy(update={"introduced": True})
        countries = dict(sorted(countries.items(), key=lambda kv: order.get(kv[0], len(order))))
        taxa[s.id] = taxon.model_copy(update={"countries": countries})
    return catalog.model_copy(update={"taxa": taxa})


def fetch_catalog(base: Base, transport: Transport, today: date) -> Catalog:
    """Interroge les sources ; lève FetchError ou NetworkError avant toute écriture."""
    inat = Inat(transport)
    ids = [s.inat_taxon for s in base.species]
    by_lang = {lang: inat.taxa(ids, lang) for lang in LANGS}
    problems = _problems(base, by_lang["fr"])
    if problems:
        raise FetchError("\n".join(problems))
    externals: dict[int, ExternalIds] = external_ids(transport, ids)
    pinned = inat.observation_records(
        sorted(
            {
                c.observation
                for s in base.species
                for c in s.photos or ()
                if isinstance(c, ObservationPhoto)
            }
        )
    )
    taxon_of = {s.id: s.inat_taxon for s in base.species}
    europe, countries = observations(inat, base, taxon_of)

    taxa: dict[str, Taxon] = {}
    for s in sorted(base.species, key=lambda sp: sp.id):
        fr = by_lang["fr"][s.inat_taxon]
        ext = externals[s.inat_taxon]
        family, _ = _ancestor(fr, "family")
        order, _ = _ancestor(fr, "order")
        family_names = {}
        for lang in LANGS:
            _, common = _ancestor(by_lang[lang][s.inat_taxon], "family")
            if common:
                family_names[lang] = common
        taxa[s.id] = Taxon(
            inat_id=fr.id,
            name=fr.name,
            rank=fr.rank,
            family=family,
            family_names=family_names,
            order=order,
            names=_names(
                s, {lang: by_lang[lang][s.inat_taxon] for lang in LANGS}, ext.taxref, transport
            ),
            photos=_photos(s, fr, inat, pinned),
            wikidata=ext.wikidata,
            gbif=ext.gbif,
            taxref=ext.taxref,
            europe_observations=europe.get(s.id, 0),
            countries=countries[s.id],
        )
    return Catalog(fetched_on=today, taxa=taxa)


def save_catalog(catalog: Catalog, path: Path) -> None:
    """Écriture atomique : un fichier temporaire, puis remplacement."""
    data = catalog.model_dump(mode="json")
    data["taxa"] = dict(sorted(data["taxa"].items()))
    for taxon in data["taxa"].values():
        for photo in taxon["photos"]:
            if photo["observation"] is None:  # absent from the file unless it applies
                del photo["observation"]
    tmp = path.with_suffix(".tmp")
    try:
        with tmp.open("w", encoding="utf-8") as out:
            out.write(HEADER.format(day=catalog.fetched_on.isoformat()))
            yaml.safe_dump(data, out, allow_unicode=True, sort_keys=False)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def load_catalog(path: Path) -> Catalog:
    try:
        return Catalog.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise FetchError(f"{path.name} : {exc}") from exc
