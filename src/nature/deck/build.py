"""Sorties du deck : paquet Anki (.apkg), deck engrami (deck.json) et aperçu HTML."""

import html
import json
import os
import re
import shutil
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

import genanki

from nature.base.models import Base
from nature.deck.cards import Card
from nature.deck.editions import (
    DECK_ID,
    FIELDS,
    HOMEPAGE,
    ICON,
    LICENSE,
    Edition,
)

NOTETYPE_ID = "species"
TEMPLATE_NAME = "Nature"


def guid(card: Card, edition: Edition) -> str:
    return genanki.guid_for(edition.namespace, card.id)


def anki_deck_id(edition: Edition, path: str) -> int:
    """`path` est en ids (`<niveau>::<région>::<groupe>`) : renommer ne change pas l'id."""
    digest = sha256(f"{edition.namespace}::{path}".encode()).digest()
    return (int.from_bytes(digest[:4], "big") >> 1) + 1


def _name(text, lang: str) -> str:
    return text.fr if lang == "fr" else text.en


def subdeck(card: Card, base: Base, lang: str) -> str:
    level = next(x for x in base.levels if x.number == card.level)
    region = next(x for x in base.regions if x.id == card.region)
    group = next(x for x in base.groups if x.id == card.group)
    return "::".join(_name(x.name, lang) for x in (level, region, group))


def _deck_path(card: Card) -> str:
    return f"{card.level}::{card.region}::{card.group}"


def _esc(text: str) -> str:
    return html.escape(text)


def _img(url: str, alt: str) -> str:
    return f'<img src="{html.escape(url, quote=True)}" alt="{alt}">'


def _host(url: str) -> str:
    host = urlsplit(url).hostname or url
    return host.removeprefix("www.")


def _link(url: str, label: str | None = None) -> str:
    return f'<a href="{html.escape(url, quote=True)}">{_esc(label or url)}</a>'


def _credit(credit: str) -> str:
    """« auteur · LICENCE · lien » : le texte reste lisible, le lien porte sur « photo »."""
    head, sep, url = credit.rpartition(" · ")
    if not sep:
        return _esc(credit)
    return f"{_link(url, '📷')} {_esc(head)}"


def _source(url: str) -> str:
    return _link(url, _host(url))


# Rôle d'une ligne de détails (préfixe posé par cards.py) -> classe CSS du bloc.
_BLOCKS = {"latin": "latin", "family": "family", "where": "where", "parts": "parts", "also": "also"}


_DOT = '<span class="dot">·</span>'


def _details(lines: tuple[str, ...]) -> str:
    """Lignes de détails -> blocs HTML : nom latin et famille sur une ligne, critères en liste,
    pays en petit. Tout texte est échappé."""
    out: list[str] = []
    taxo: list[str] = []
    traits: list[str] = []

    def flush() -> None:
        if taxo:
            out.append(f'<div class="taxo">{_DOT.join(taxo)}</div>')
            taxo.clear()
        if traits:
            out.append(f'<ul class="traits">{"".join(traits)}</ul>')
            traits.clear()

    for line in lines:
        role, sep, value = line.partition(":")
        if not sep or role not in (*_BLOCKS, "trait", "img"):
            role, value = "text", line
        if role in ("latin", "family"):
            taxo.append(f'<span class="{role}">{_esc(value)}</span>')
            continue
        if role == "trait":
            traits.append(f"<li>{_esc(value)}</li>")
            continue
        flush()
        if role == "img":
            out.append(_img(value, ""))
        elif role == "text":
            out.append(f"<p>{_esc(value)}</p>")
        elif role == "parts" and ":" in value:
            label, _, text = value.partition(":")
            out.append(f'<p class="parts"><b>{_esc(label)}:</b>{_esc(text)}</p>')
        else:
            out.append(f'<p class="{_BLOCKS[role]}">{_esc(value)}</p>')
    flush()
    return "".join(out)


def _answer(card: Card) -> str:
    lines = [x for x in card.answer.split("\n") if x]
    if card.kind == "danger" and " — " in card.answer:
        severity, _, targets = card.answer.partition(" — ")
        sev = f'<span class="sev">{_esc(severity)}</span>'
        body = f'{sev}<div class="targets">{_esc(targets)}</div>'
    elif card.kind == "pair" and len(lines) == 2:
        body = "".join(f"<span>{_esc(x)}</span>" for x in lines)
    elif len(lines) > 1:
        items = "".join(f"<li>{_esc(x)}</li>" for x in lines)
        body = f'<ul class="traits">{items}</ul>'
    else:
        body = _esc(card.answer)
    return f'<div class="a a-{card.kind}">{body}</div>'


def fields(card: Card) -> list[str]:
    """Valeurs des champs dans l'ordre de FIELDS ; tout texte est échappé."""
    alt = html.escape(card.prompt, quote=True)
    pictures = "".join(_img(url, alt) for url in card.images)
    if len(card.images) == 2:
        pictures = f'<div class="two">{pictures}</div>'
    return [
        card.id,
        _esc(card.prompt),
        pictures,
        _answer(card),
        _details(card.details),
        " · ".join(_credit(c) for c in card.credits),
        " · ".join(_source(u) for u in card.sources),
    ]


def _template(root: Path, side: str) -> str:
    return (root / f"templates/anki/{side}.html").read_text(encoding="utf-8")


def _css(root: Path) -> str:
    return (root / "templates/anki/style.css").read_text(encoding="utf-8")


def build_apkg(cards: list[Card], base: Base, root: Path, out: Path, edition: Edition) -> Path:
    model = genanki.Model(
        edition.model_id,
        edition.model_name,
        fields=[{"name": name} for name in FIELDS],
        templates=[
            {
                "name": TEMPLATE_NAME,
                "qfmt": _template(root, "front"),
                "afmt": _template(root, "back"),
            }
        ],
        css=_css(root),
        sort_field_index=0,
    )
    decks: dict[str, genanki.Deck] = {}
    for position, card in enumerate(cards, start=1):
        key = _deck_path(card)
        if key not in decks:
            name = f"{edition.root_deck}::{subdeck(card, base, edition.language)}"
            decks[key] = genanki.Deck(anki_deck_id(edition, key), name)
        decks[key].add_note(
            genanki.Note(
                model=model,
                guid=guid(card, edition),
                due=position,
                fields=fields(card),
                tags=list(card.tags),
            )
        )
    out.mkdir(parents=True, exist_ok=True)
    path = out / edition.filename
    genanki.Package(list(decks.values())).write_to_file(str(path))
    return path


def build_engrami(cards: list[Card], base: Base, root: Path, out: Path, edition: Edition) -> Path:
    """`<out>/<langue>/deck.json`, sans fichier média (les photos sont des liens)."""
    folder = out / edition.language
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    deck = {
        "format": "engrami/1",
        "deck": {
            "id": DECK_ID,
            "edition": edition.language,
            "name": edition.root_deck,
            "description": edition.description,
            "language": [edition.language],
            "icon": ICON,
            "homepage": HOMEPAGE,
            "license": LICENSE,
            "version": os.environ.get("ENGRAMI_VERSION") or "local",
            "generator": "nature",
        },
        "notetypes": [
            {
                "id": NOTETYPE_ID,
                "anki_id": edition.model_id,
                "name": edition.model_name,
                "kind": "standard",
                "fields": FIELDS,
                "templates": [
                    {
                        "name": TEMPLATE_NAME,
                        "front": _template(root, "front"),
                        "back": _template(root, "back"),
                    }
                ],
                "css": _css(root),
            }
        ],
        "notes": [
            {
                "guid": guid(card, edition),
                "notetype": NOTETYPE_ID,
                "deck": subdeck(card, base, edition.language),
                "fields": dict(zip(FIELDS, fields(card), strict=True)),
                "tags": list(card.tags),
            }
            for card in cards
        ],
        "media": [],
    }
    path = folder / "deck.json"
    path.write_text(json.dumps(deck, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return path


_TOKEN = re.compile(r"\{\{#(\w+)\}\}(.*?)\{\{/\1\}\}|\{\{(\w+)\}\}", re.DOTALL)


def _render(template: str, values: dict[str, str]) -> str:
    """One pass over the template only: inserted values are never scanned for tags again."""

    def replace(match: re.Match) -> str:
        section, inner, name = match.groups()
        if section:
            return _render(inner, values) if values.get(section) else ""
        if name == "FrontSide":
            return ""
        return values[name]

    return _TOKEN.sub(replace, template)


def build_preview(cards: list[Card], base: Base, root: Path, out: Path, edition: Edition) -> Path:
    """`<out>/<langue>/index.html` : recto puis verso de chaque carte."""
    articles = []
    for card in cards:
        values = dict(zip(FIELDS, fields(card), strict=True))
        sides = []
        for side in ("front", "back"):
            text = _render(_template(root, side), values)
            sides.append(f'<div class="card side">{text}</div>')
        articles.append(f'<article><p class="id">{_esc(card.id)}</p>{"".join(sides)}</article>')
    heading = _esc(f"{edition.root_deck} ({edition.language}) · {len(cards)}")
    document = (
        f'<!doctype html><html lang="{edition.language}"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{heading}</title><style>{_css(root)}"
        "body{margin:0;background:#ddd}article{display:flex;gap:12px;padding:12px}"
        ".side{flex:1;min-width:0;padding:8px 0}.id{writing-mode:vertical-rl;font:12px monospace}"
        "@media(max-width:800px){article{display:block}}</style>"
        f"<body><h1 style='text-align:center'>{heading}</h1>" + "".join(articles) + "</body></html>"
    )
    folder = out / edition.language
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "index.html"
    path.write_text(document, encoding="utf-8")
    return path
