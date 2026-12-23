"""Contrôles de release : ce que disent aujourd'hui iNaturalist, TAXREF et les sources."""

import json
from dataclasses import dataclass
from pathlib import Path

from nature.base.models import Base, Catalog
from nature.fetch import observations
from nature.sources.http import Transport
from nature.sources.inaturalist import ALLOWED_LICENSES, Inat, photo_url
from nature.sources.taxref import french_name

BLOCKING = frozenset(
    {
        "taxon-inactive",
        "taxon-renamed",
        "taxon-rank",
        "photo-missing",
        "photo-license",
        "photo-offline",
        "source-offline",
    }
)
WARNING = frozenset({"countries-changed", "french-name-differs"})
HEAD_REFUSED = (403, 405)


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
    return status


def _source_urls(base: Base) -> dict[str, str]:
    """URL -> première espèce qui la cite (chaque URL n'est contrôlée qu'une fois)."""
    urls: dict[str, str] = {}
    for s in sorted(base.species, key=lambda sp: sp.id):
        for part in (s.habitat, s.toxicity):
            for source in part.sources if part else ():
                urls.setdefault(str(source.url), s.id)
    return urls


def release_check(base: Base, catalog: Catalog, transport: Transport) -> Report:
    inat = Inat(transport)
    species = [s for s in sorted(base.species, key=lambda sp: sp.id) if s.id in catalog.taxa]
    current = inat.taxa([s.inat_taxon for s in species], "fr")
    problems: list[Problem] = []
    photos_checked = 0
    healthy = []  # espèces dont le taxon est valide : les contrôles suivants ont un sens

    for s in species:
        old = catalog.taxa[s.id]
        now = current.get(s.inat_taxon)
        if now is None or not now.is_active or now.synonym_ids:
            replaced = ", ".join(str(i) for i in now.synonym_ids) if now else ""
            problems.append(
                Problem(s.id, "taxon-inactive", f"{old.name} → {replaced or 'aucun taxon'}")
            )
            continue
        if now.name != old.name:
            problems.append(Problem(s.id, "taxon-renamed", f"{old.name} → {now.name}"))
        if now.rank != old.rank:
            problems.append(Problem(s.id, "taxon-rank", f"{old.rank} → {now.rank}"))
        healthy.append(s)

        by_id = {p.id: p for p in now.photos}
        for photo in old.photos:
            photos_checked += 1
            live = by_id.get(photo.id)
            if live is None:
                problems.append(Problem(s.id, "photo-missing", f"photo {photo.id}"))
            elif live.license not in ALLOWED_LICENSES:
                problems.append(
                    Problem(s.id, "photo-license", f"photo {photo.id} : {live.license or 'aucune'}")
                )
            else:
                url = photo_url(photo)
                status = transport.head(url)
                if status != 200:
                    problems.append(Problem(s.id, "photo-offline", f"{url} → {status}"))

    if healthy:
        taxon_of = {s.id: s.inat_taxon for s in base.species}
        _, countries = observations(inat, base, taxon_of)
        for s in healthy:
            detail = _countries_detail(set(catalog.taxa[s.id].countries), set(countries[s.id]))
            if detail:
                problems.append(Problem(s.id, "countries-changed", detail))

    for s in healthy:
        old = catalog.taxa[s.id]
        if old.taxref is None or (s.names or {}).get("fr"):  # nom forcé à la main : rien à comparer
            continue
        name = french_name(transport, old.taxref)
        if name and name != old.names.get("fr"):
            problems.append(Problem(s.id, "french-name-differs", f"{old.names.get('fr')} → {name}"))

    urls = _source_urls(base)
    for url, species_id in urls.items():
        status = _source_status(transport, url)
        if not 200 <= status < 400:
            problems.append(Problem(species_id, "source-offline", f"{url} → {status}"))

    checked = {"species": len(species), "photos": photos_checked, "sources": len(urls)}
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
