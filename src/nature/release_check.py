"""Contrôles de release : ce que disent aujourd'hui iNaturalist, TAXREF et les sources."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from nature.base.models import Base, Catalog, Species
from nature.fetch import is_retired, observations, replaced_by
from nature.sources.http import NetworkError, Transport
from nature.sources.inaturalist import (
    ALLOWED_LICENSES,
    OBSERVATIONS_BATCH,
    TAXA_BATCH,
    Inat,
    InatPhoto,
    photo_url,
)
from nature.sources.taxref import TaxrefMissing, french_name

BLOCKING = frozenset(
    {
        "taxon-inactive",
        "taxon-renamed",
        "taxon-rank",
        "photo-missing",
        "photo-license",
        "photo-offline",
        "source-offline",
        "check-failed",
    }
)
# taxref-missing : l'id TAXREF donné par Wikidata n'existe plus (404) ; le nom français vient
# alors d'iNaturalist. À corriger dans Wikidata ou par un `names.fr` dans la fiche.
# taxref-unreachable : l'API TAXREF ne répond pas (elle refuse par exemple les machines de la CI
# GitHub) ; seul le nom français n'est pas recontrôlé, il reste celui du catalogue.
# source-forbidden : le site refuse les robots (403) ; la page peut exister, à vérifier à la main.
# source-unreachable : le site ne répond pas du tout (DNS, délai, connexion coupée), souvent parce
# qu'il refuse les machines de la CI ; une page qui répond 404 ou 5xx reste bloquante.
WARNING = frozenset(
    {
        "countries-changed",
        "french-name-differs",
        "taxref-missing",
        "taxref-unreachable",
        "source-forbidden",
        "source-unreachable",
    }
)
# Certains sites gèrent mal HEAD (Naturalis : 404 à HEAD, 200 à GET) : on confirme par un GET.
HEAD_REFUSED = (403, 404, 405)
SOURCES_PER_LINE = 10


@dataclass(frozen=True)
class Problem:
    species_id: str
    kind: str
    detail: str

    @property
    def blocking(self) -> bool:
        return self.kind in BLOCKING


@dataclass(frozen=True)
class Report:
    problems: tuple[Problem, ...]
    checked: dict[str, int]

    def blocking(self) -> list[Problem]:
        return [p for p in self.problems if p.blocking]

    def warnings(self) -> list[Problem]:
        return [p for p in self.problems if not p.blocking]


def _countries_detail(old: set[str], new: set[str]) -> str:
    gained = [f"+{code}" for code in sorted(new - old)]
    lost = [f"-{code}" for code in sorted(old - new)]
    return " ".join(gained + lost)


def _source_status(transport: Transport, url: str) -> int:
    status = transport.head(url)
    if status in HEAD_REFUSED:
        status = transport.get_status(url)
    if status == 404:
        # 404 intermittent de certains CDN (environnement.public.lu) : on redemande une fois.
        status = transport.get_status(url)
    return status


def _source_urls(base: Base) -> dict[str, str]:
    """URL -> première espèce qui la cite (chaque URL n'est contrôlée qu'une fois)."""
    urls: dict[str, str] = {}
    for s in sorted(base.species, key=lambda sp: sp.id):
        for part in (s.habitat, s.toxicity):
            for source in part.sources if part else ():
                urls.setdefault(str(source.url), s.id)
        for confusion in s.confusions:
            for source in confusion.sources:
                urls.setdefault(str(source.url), s.id)
    return urls


def _failed(species_id: str, error: NetworkError) -> Problem:
    return Problem(species_id, "check-failed", str(error))


def _observation_photos(
    inat: Inat, batch: list[Species], catalog: Catalog
) -> tuple[dict[int, tuple[InatPhoto, ...]], dict[str, str]]:
    """Photos actuelles des observations citées par le catalogue ; échecs par espèce."""
    wanted: dict[int, list[str]] = {}
    for s in batch:
        for photo in catalog.taxa[s.id].photos:
            if photo.observation is not None:
                wanted.setdefault(photo.observation, []).append(s.id)
    found: dict[int, tuple[InatPhoto, ...]] = {}
    failed: dict[str, str] = {}
    ids = list(wanted)
    for start in range(0, len(ids), OBSERVATIONS_BATCH):
        chunk = ids[start : start + OBSERVATIONS_BATCH]
        try:
            found.update(inat.observations(chunk))
        except NetworkError as error:
            for observation in chunk:
                for species_id in wanted[observation]:
                    failed.setdefault(species_id, str(error))
    return found, failed


def release_check(
    base: Base,
    catalog: Catalog,
    transport: Transport,
    progress: Callable[[str], None] = lambda line: None,
) -> Report:
    """Contrôle chaque espèce ; une panne d'une source donne `check-failed`, jamais un arrêt.

    `progress` reçoit une ligne par lot de taxons, de photos et de sources."""
    absent = sorted(s.id for s in base.species if s.id not in catalog.taxa)
    if absent:
        raise ValueError(f"{', '.join(absent)} : absente du catalogue, lancer make fetch")
    inat = Inat(transport)
    species = sorted(base.species, key=lambda sp: sp.id)
    problems: list[Problem] = []
    photos_checked = 0
    sources_checked = 0
    failed: set[str] = set()  # espèces dont un contrôle propre n'a pas abouti
    healthy = []  # espèces dont le taxon est valide : les contrôles suivants ont un sens
    photos_total = sum(len(catalog.taxa[s.id].photos) for s in species)

    def taxa_progress(start: int) -> None:
        progress(f"taxons {min(start + TAXA_BATCH, len(species))}/{len(species)}…")
        progress(f"photos {photos_checked}/{photos_total}…")

    for start in range(0, len(species), TAXA_BATCH):
        batch = species[start : start + TAXA_BATCH]
        try:
            current = inat.taxa([s.inat_taxon for s in batch], "fr")
        except NetworkError as error:
            problems += [_failed(s.id, error) for s in batch]
            failed.update(s.id for s in batch)
            taxa_progress(start)
            continue
        observation_photos, observation_failed = _observation_photos(inat, batch, catalog)
        for s in batch:
            old = catalog.taxa[s.id]
            now = current.get(s.inat_taxon)
            if now is None or is_retired(now):
                replaced = replaced_by(now) if now else "aucun taxon"
                problems.append(Problem(s.id, "taxon-inactive", f"{old.name} → {replaced}"))
                continue
            if now.name != old.name:
                problems.append(Problem(s.id, "taxon-renamed", f"{old.name} → {now.name}"))
            if now.rank != old.rank:
                problems.append(Problem(s.id, "taxon-rank", f"{old.rank} → {now.rank}"))
            healthy.append(s)

            by_id = {p.id: p for p in now.photos}
            head_errors: list[str] = []
            if s.id in observation_failed:
                problems.append(Problem(s.id, "check-failed", observation_failed[s.id]))
                failed.add(s.id)
            for photo in old.photos:
                if photo.observation is not None:
                    if s.id in observation_failed:
                        continue
                    live = {p.id: p for p in observation_photos.get(photo.observation, ())}.get(
                        photo.id
                    )
                else:
                    live = by_id.get(photo.id)
                if live is None:
                    problems.append(Problem(s.id, "photo-missing", f"photo {photo.id}"))
                elif live.license not in ALLOWED_LICENSES:
                    detail = f"photo {photo.id} : {live.license or 'aucune'}"
                    problems.append(Problem(s.id, "photo-license", detail))
                else:
                    url = photo_url(photo)
                    try:
                        status = transport.head(url)
                    except NetworkError as error:
                        head_errors.append(str(error))
                        continue
                    if status != 200:
                        problems.append(Problem(s.id, "photo-offline", f"{url} → {status}"))
                photos_checked += 1
            if head_errors:
                problems.append(Problem(s.id, "check-failed", " ; ".join(head_errors)))
                failed.add(s.id)
        taxa_progress(start)

    if healthy:
        taxon_of = {s.id: s.inat_taxon for s in base.species}
        try:
            _, countries = observations(inat, base, taxon_of)
        except NetworkError as error:
            problems += [_failed(s.id, error) for s in healthy]
            failed.update(s.id for s in healthy)
        else:
            for s in healthy:
                detail = _countries_detail(set(catalog.taxa[s.id].countries), set(countries[s.id]))
                if detail:
                    problems.append(Problem(s.id, "countries-changed", detail))

    for s in healthy:
        old = catalog.taxa[s.id]
        if old.taxref is None or (s.names or {}).get("fr"):  # nom forcé à la main : rien à comparer
            continue
        try:
            name = french_name(transport, old.taxref)
        except TaxrefMissing as missing:
            problems.append(Problem(s.id, "taxref-missing", str(missing)))
            continue
        except NetworkError as error:
            problems.append(Problem(s.id, "taxref-unreachable", str(error)))
            continue
        if name and name != old.names.get("fr"):
            problems.append(Problem(s.id, "french-name-differs", f"{old.names.get('fr')} → {name}"))

    urls = _source_urls(base)
    for number, (url, species_id) in enumerate(urls.items(), 1):
        try:
            status = _source_status(transport, url)
        except NetworkError as error:
            problems.append(_failed(species_id, error))
        else:
            sources_checked += 1
            if status == 403:
                problems.append(Problem(species_id, "source-forbidden", f"{url} → 403"))
            elif status == 0:
                problems.append(Problem(species_id, "source-unreachable", f"{url} → 0"))
            elif not 200 <= status < 400:
                problems.append(Problem(species_id, "source-offline", f"{url} → {status}"))
        if number % SOURCES_PER_LINE == 0 or number == len(urls):
            progress(f"sources {number}/{len(urls)}…")

    checked = {
        "species": len(species) - len(failed),
        "photos": photos_checked,
        "sources": sources_checked,
    }
    return Report(problems=tuple(problems), checked=checked)


def _markdown(report: Report) -> str:
    def section(title: str, items: list[Problem]) -> list[str]:
        lines = [f"# {title} ({len(items)})", ""]
        lines += [f"- {p.species_id} · {p.kind} · {p.detail}" for p in items] or ["Aucun."]
        return lines + [""]

    lines = section("Problèmes bloquants", report.blocking())
    lines += section("Avertissements", report.warnings())
    lines += ["# Compteurs", ""]
    lines += [f"- {name} : {count}" for name, count in report.checked.items()]
    return "\n".join(lines) + "\n"


def write_report(report: Report, out: Path) -> tuple[Path, Path]:
    """Écrit `release-report.json` et `release-report.md` dans le dossier `out`."""
    out.mkdir(parents=True, exist_ok=True)
    data = {
        "problems": [
            {
                "species_id": p.species_id,
                "kind": p.kind,
                "detail": p.detail,
                "blocking": p.blocking,
            }
            for p in report.problems
        ],
        "checked": report.checked,
    }
    json_path, md_path = out / "release-report.json", out / "release-report.md"
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    md_path.write_text(_markdown(report), encoding="utf-8")
    return json_path, md_path
