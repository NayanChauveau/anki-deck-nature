"""Nayan's review state of toxicity blocks: a review is only valid for the exact block he saw."""

import hashlib
import json
import os
from datetime import date
from html import escape
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import yaml

from nature.base.load import load_base
from nature.base.models import Base, Catalog, Source, Species, Toxicity
from nature.deck.texts import TEXTS
from nature.sources.inaturalist import photo_url

ToxicityState = Literal["none", "pending", "approved"]


def toxicity_hash(t: Toxicity) -> str:
    payload = json.dumps(t.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def toxicity_state(base: Base, species: Species) -> ToxicityState:
    if species.toxicity is None:
        return "none"
    review = base.toxicity_reviews.get(species.id)
    if review is not None and review.hash == toxicity_hash(species.toxicity):
        return "approved"
    return "pending"


def pending_toxicity(base: Base) -> list[Species]:
    pending = [s for s in base.species if toxicity_state(base, s) == "pending"]
    return sorted(pending, key=lambda s: s.id)


HASH_PREFIX_LEN = 12


def approve_toxicity(root: Path, species_id: str, by: str, on: date, expected_hash: str) -> None:
    """Record that `by` reviewed the toxicity block of `species_id` whose hash starts with
    `expected_hash` (the prefix shown on the review page); refuse if it changed since."""
    base = load_base(root)
    species = base.species_by_id().get(species_id)
    if species is None:
        raise ValueError(f"{species_id}: unknown species")
    if species.toxicity is None:
        raise ValueError(f"{species_id}: no toxicity to approve")
    current = toxicity_hash(species.toxicity)
    if len(expected_hash) < HASH_PREFIX_LEN or not current.startswith(expected_hash):
        raise ValueError(
            f"{species_id}: the toxicity changed since the review page was generated "
            f"(or the hash is shorter than {HASH_PREFIX_LEN} characters); re-run `make review`"
        )
    reviews = {k: v.model_dump(mode="json") for k, v in base.toxicity_reviews.items()}
    reviews[species_id] = {"by": by, "on": on.isoformat(), "hash": current}
    text = yaml.safe_dump(dict(sorted(reviews.items())), allow_unicode=True, sort_keys=False)
    path = root / "data" / "toxicity-reviews.yml"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


_CSS = """
body { font-family: system-ui, sans-serif; max-width: 52rem; margin: 2rem auto; padding: 0 1rem;
  color: #222; line-height: 1.45; }
article { border: 1px solid #ccc; border-radius: 8px; padding: 1rem; margin: 1.5rem 0; }
h2 { margin: 0 0 .2rem; } .latin { font-style: italic; color: #555; }
img { max-width: 240px; border-radius: 6px; float: right; margin: 0 0 .5rem 1rem; }
.sev { display: inline-block; padding: .1rem .5rem; border-radius: 4px; background: #fde2e2;
  font-weight: bold; }
.lang { margin: .6rem 0; } .lang b { display: inline-block; width: 2rem; }
pre { background: #f4f4f4; padding: .6rem; border-radius: 6px; overflow-x: auto; clear: both; }
"""


def _is_web(url: str) -> bool:
    return urlsplit(url).scheme in ("http", "https")


def _source(source: Source) -> str:
    title, url = escape(source.title), str(source.url)
    if _is_web(url):
        return f'<a href="{escape(url)}" rel="noopener noreferrer">{title}</a>'
    return f"{title} ({escape(url)})"


def _article(species: Species, toxicity: Toxicity, catalog: Catalog | None) -> str:
    fr = TEXTS["fr"]
    taxon = catalog.taxa.get(species.id) if catalog else None
    names = species.names or {}
    title = names.get("fr") or (taxon.names.get("fr") if taxon else None) or species.id
    parts = [f'<article id="{escape(species.id)}">', f"<h2>{escape(title)}</h2>"]
    if taxon:
        parts.append(f'<div class="latin">{escape(taxon.name)}</div>')
        if taxon.photos:
            parts.append(f'<img src="{escape(photo_url(taxon.photos[0]))}" alt="">')
    parts.append(f"<div>{escape(species.id)} · statut : {escape(species.status)}</div>")
    severity = fr[f"severity.{toxicity.severity}"]
    parts.append(f'<p>Gravité : <span class="sev">{escape(severity)}</span></p>')
    targets = ", ".join(fr[f"target.{t}"] for t in toxicity.targets)
    parts.append(f"<p>Cibles : {escape(targets)}</p>")
    for lang in ("fr", "en"):
        parts.append(
            f'<div class="lang"><b>{lang.upper()}</b> Parties : '
            f"{escape(getattr(toxicity.parts, lang))}<br>"
            f"{escape(getattr(toxicity.text, lang))}</div>"
        )
    sources = "".join(f"<li>{_source(s)}</li>" for s in toxicity.sources)
    parts.append(f"<p>Sources :</p><ul>{sources}</ul>")
    prefix = toxicity_hash(toxicity)[:HASH_PREFIX_LEN]
    command = f"uv run nature approve-toxicity {species.id} --hash {prefix} --by Nayan"
    parts.append(f"<p>Empreinte : <code>{prefix}</code></p>")
    parts.append(f"<p>Pour valider, lancer :</p><pre>{escape(command)}</pre></article>")
    return "\n".join(parts)


def write_review_page(base: Base, catalog: Catalog | None, out: Path) -> Path:
    """One self-contained HTML page listing every deck toxicity waiting for Nayan."""
    pending = [s for s in pending_toxicity(base) if s.role == "deck" and s.toxicity is not None]
    body = "\n".join(_article(s, s.toxicity, catalog) for s in pending)
    if not pending:
        body = "<p>Aucune toxicité en attente de relecture.</p>"
    html = (
        '<!doctype html>\n<html lang="fr"><head><meta charset="utf-8">'
        "<title>Relecture des toxicités</title>"
        f"<style>{_CSS}</style></head><body>\n"
        f"<h1>Relecture des toxicités ({len(pending)})</h1>\n{body}\n</body></html>\n"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out
