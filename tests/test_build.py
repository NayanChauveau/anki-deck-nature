import json
import sqlite3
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
    assert f[4] == '<p>l1</p><img src="https://x.org/c.jpg" alt=""><p>a&lt;b</p>'
    assert f[5] == '<a href="https://www.inaturalist.org/photos/1">📷</a> (c) A &amp; B · CC-BY'
    assert f[6] == '<a href="https://www.inaturalist.org/taxa/1">inaturalist.org</a>'


def test_details_are_structured_blocks():
    c = card(
        answer="Trait A\nTrait B",
        kind="recognize",
        details=(
            "latin:Quercus robur",
            "family:Fagaceae",
            "trait:Feuilles <lobées>.",
            "trait:Glands.",
            "where:Pays : France",
            "parts:Parties en cause : baies.",
            "Texte libre : avec deux-points.",
        ),
    )
    f = fields(c)
    assert f[3] == (
        '<div class="a a-recognize"><ul class="traits"><li>Trait A</li><li>Trait B</li></ul></div>'
    )
    assert f[4] == (
        '<div class="taxo"><span class="latin">Quercus robur</span><span class="dot">·</span>'
        '<span class="family">Fagaceae</span></div>'
        '<ul class="traits"><li>Feuilles &lt;lobées&gt;.</li><li>Glands.</li></ul>'
        '<p class="where">Pays : France</p>'
        '<p class="parts"><b>Parties en cause :</b> baies.</p>'
        "<p>Texte libre : avec deux-points.</p>"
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


def test_preview_never_rescans_inserted_values(tmp_path):
    base, _ = make_base()
    c = card(
        prompt="P {{Answer}} {{#Sources}}X{{/Sources}}",
        answer="ANSWER",
        details=("d {{/Credits}} {{#Credits}}", "z"),
        sources=("https://x.org/s",),
    )
    text = build_preview([c], base, ROOT, tmp_path, EDITIONS["fr"]).read_text(encoding="utf-8")
    assert "P {{Answer}} {{#Sources}}X{{/Sources}}" in text
    assert "d {{/Credits}} {{#Credits}}" in text
    assert "<!--" not in text and "-->" not in text
    assert text.count("ANSWER") == 1 and "z" in text


def test_attributes_and_texts_are_escaped():
    c = card(
        prompt='a<b&"c',
        images=('https://x.org/a.jpg?x="1"&y=<2>',),
        details=('d<&"', 'img:https://x.org/c.jpg?q="1"&r=<'),
        credits=('(c) <A> & "B" · CC-BY · https://x.org/p?a=1&b="2"',),
        sources=('https://x.org/s?a=1&b="2"<',),
    )
    f = fields(c)
    assert '"1"' not in f[2] and "&quot;1&quot;&amp;y=&lt;2&gt;" in f[2]
    assert 'alt="a&lt;b&amp;&quot;c"' in f[2]
    assert f[4].startswith("<p>d&lt;&amp;&quot;</p>") and 'q=&quot;1&quot;&amp;r=&lt;"' in f[4]
    assert f[5].endswith(" (c) &lt;A&gt; &amp; &quot;B&quot; · CC-BY")
    assert 'href="https://x.org/p?a=1&amp;b=&quot;2&quot;"' in f[5]
    assert 'href="https://x.org/s?a=1&amp;b=&quot;2&quot;&lt;"' in f[6]


def test_apkg_content(tmp_path):
    base, catalog = make_base()
    ed = EDITIONS["fr"]
    cards = generate(base, catalog, "fr")
    path = build_apkg(cards, base, ROOT, tmp_path, ed)
    with zipfile.ZipFile(path) as z:
        z.extract("collection.anki2", tmp_path)
    con = sqlite3.connect(tmp_path / "collection.anki2")
    decks = json.loads(con.execute("select decks from col").fetchone()[0])
    deck = next(d for d in decks.values() if d["name"].startswith("Nature::"))
    assert deck["name"] == "Nature::1 · Incontournables::Europe::Arbres et arbustes"
    assert deck["id"] == anki_deck_id(ed, "1::europe::trees")
    rows = con.execute("select guid, flds from notes").fetchall()
    assert {r[0] for r in rows} == {genanki.guid_for(ed.namespace, c.id) for c in cards}
    for guid_, flds in rows:
        card_ = next(c for c in cards if genanki.guid_for(ed.namespace, c.id) == guid_)
        assert flds.split("\x1f") == fields(card_)
        assert len(flds.split("\x1f")) == len(FIELDS) and flds.split("\x1f")[0] == card_.id
    con.close()
