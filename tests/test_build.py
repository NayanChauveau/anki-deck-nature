import json
import zipfile
from datetime import date
from pathlib import Path

import genanki
from engrami.format import check_dist

from nature.base.models import (
    Base,
    Catalog,
    Group,
    Level,
    Photo,
    Presence,
    Region,
    Species,
    Taxon,
    Text,
)
from nature.deck.build import (
    anki_deck_id,
    build_apkg,
    build_engrami,
    build_preview,
    fields,
    guid,
    subdeck,
)
from nature.deck.cards import Card, generate
from nature.deck.editions import EDITIONS, FIELDS

ROOT = Path(__file__).resolve().parent.parent


def txt(fr: str, en: str) -> Text:
    return Text(fr=fr, en=en)


def make_base():
    species = [
        Species(
            id=f"sp-{n:06d}",
            inat_taxon=n,
            level=1,
            region="europe",
            group="trees",
            status="reviewed",
            note=txt("Écorce lisse.", "Smooth bark."),
        )
        for n in (1, 2)
    ]
    base = Base(
        levels=[Level(number=1, name=txt("1 · Incontournables", "1 · Essentials"))],
        regions=[
            Region(
                id="europe",
                name=txt("Europe", "Europe"),
                inat_place_id=97391,
                countries=[],
            )
        ],
        groups=[
            Group(id="trees", name=txt("Arbres et arbustes", "Trees and shrubs"), inat_taxa=[1])
        ],
        species=species,
        toxicity_reviews={},
        retired_species=frozenset(),
        retired_cards=frozenset(),
    )
    taxa = {
        s.id: Taxon(
            inat_id=s.inat_taxon,
            name=f"Latinus {s.inat_taxon}",
            rank="species",
            family="Fagaceae",
            family_names={"fr": "hêtres", "en": "beeches"},
            order="Fagales",
            names={"fr": f"Nom{s.inat_taxon}", "en": f"Name{s.inat_taxon}"},
            photos=[
                Photo(id=s.inat_taxon * 10, ext="jpg", license="cc-by", attribution="(c) A & B")
            ],
            wikidata=None,
            gbif=None,
            taxref=None,
            europe_observations=100,
            countries={"fr": Presence(observations=50, introduced=False)},
        )
        for s in species
    }
    return base, Catalog(fetched_on=date(2026, 12, 1), taxa=taxa)


def card(**kw) -> Card:
    data = {
        "id": "identify::sp-000001",
        "kind": "identify",
        "level": 1,
        "region": "europe",
        "group": "trees",
        "prompt": "Quelle ?",
        "images": (),
        "answer": "A",
        "details": (),
        "credits": (),
        "sources": (),
        "tags": ("nature",),
    }
    return Card(**{**data, **kw})


def test_guid_is_stable():
    c = card(id="identify::sp-000001")
    assert guid(c, EDITIONS["fr"]) == genanki.guid_for("nature-fr-v1", "identify::sp-000001")


def test_editions_have_distinct_identities():
    fr, en = EDITIONS["fr"], EDITIONS["en"]
    assert fr.namespace != en.namespace and fr.model_id != en.model_id


def test_subdeck_path():
    base, _ = make_base()
    assert subdeck(card(), base, "fr") == "1 · Incontournables::Europe::Arbres et arbustes"
    assert subdeck(card(), base, "en") == "1 · Essentials::Europe::Trees and shrubs"


def test_text_is_escaped():
    f = fields(card(answer='Chêne <b>"rouvre"</b> & co', prompt="<i>x</i>"))
    assert "&lt;b&gt;" in f[3] and "&amp;" in f[3] and "<b>" not in f[3]
    assert f[1] == "&lt;i&gt;x&lt;/i&gt;"


def test_fields_order_images_credits_sources():
    c = card(
        prompt='Qui "est" ça ?',
        images=("https://x.org/a.jpg", "https://x.org/b.jpg"),
        details=("l1", "img:https://x.org/c.jpg", "a<b"),
        credits=("(c) A & B · CC-BY · https://www.inaturalist.org/photos/1",),
        sources=("https://www.inaturalist.org/taxa/1",),
    )
    f = fields(c)
    assert len(f) == len(FIELDS) and f[0] == c.id
    assert f[2] == (
        '<div class="two"><img src="https://x.org/a.jpg" alt="Qui &quot;est&quot; ça ?">'
        '<img src="https://x.org/b.jpg" alt="Qui &quot;est&quot; ça ?"></div>'
    )
    assert f[4] == 'l1<br><img src="https://x.org/c.jpg" alt=""><br>a&lt;b'
    assert f[5] == (
        '(c) A &amp; B · CC-BY · <a href="https://www.inaturalist.org/photos/1">'
        "https://www.inaturalist.org/photos/1</a>"
    )
    assert f[6] == (
        '<a href="https://www.inaturalist.org/taxa/1">https://www.inaturalist.org/taxa/1</a>'
    )


def test_deck_ids_are_deterministic():
    fr, en = EDITIONS["fr"], EDITIONS["en"]
    assert anki_deck_id(fr, "1::europe::trees") == anki_deck_id(fr, "1::europe::trees")
    assert anki_deck_id(fr, "1::europe::trees") != anki_deck_id(en, "1::europe::trees")
    assert 1 <= anki_deck_id(fr, "1::europe::trees") < 2**31


def test_engrami_output_passes_engrami_check(tmp_path):
    base, catalog = make_base()
    cards = generate(base, catalog, "fr")
    path = build_engrami(cards, base, ROOT, tmp_path, EDITIONS["fr"])
    assert check_dist(tmp_path) == []
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["deck"]["name"] == "Nature" and data["deck"]["generator"] == "nature"
    assert data["media"] == [] and data["notetypes"][0]["id"] == "species"
    assert data["notetypes"][0]["anki_id"] == 1849302117
    assert {n["deck"] for n in data["notes"]} == {"1 · Incontournables::Europe::Arbres et arbustes"}
    assert len(data["notes"]) == len(cards)


def test_apkg_is_written(tmp_path):
    base, catalog = make_base()
    cards = generate(base, catalog, "en")
    path = build_apkg(cards, base, ROOT, tmp_path, EDITIONS["en"])
    assert path.name == "nature-en.apkg" and zipfile.is_zipfile(path)


def test_preview_shows_both_sides(tmp_path):
    base, catalog = make_base()
    cards = generate(base, catalog, "fr")
    path = build_preview(cards, base, ROOT, tmp_path, EDITIONS["fr"])
    text = path.read_text(encoding="utf-8")
    assert path == tmp_path / "fr" / "index.html"
    assert "Quelle est cette espèce ?" in text and 'id="answer"' in text and "{{" not in text
