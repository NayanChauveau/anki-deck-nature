from datetime import date

from nature.base.models import (
    HABITATS,
    Base,
    Catalog,
    Confusion,
    Country,
    FamilyNames,
    Group,
    Habitat,
    Level,
    Photo,
    Presence,
    Region,
    Source,
    Species,
    Taxon,
    Text,
    Toxicity,
    ToxicityReview,
)
from nature.base.review import toxicity_hash
from nature.deck.cards import generate
from nature.deck.lookalikes import withheld
from nature.deck.texts import TEXTS

SOURCE = [{"title": "S", "url": "https://example.org/a"}]


def txt(fr: str, en: str) -> Text:
    return Text(fr=fr, en=en)


def tox() -> Toxicity:
    return Toxicity(
        parts=txt("Baies.", "Berries."),
        targets=["humans", "dogs"],
        severity="deadly",
        text=txt("Très dangereuse.", "Very dangerous."),
        sources=SOURCE,
    )


def sp(n: int, **kw) -> Species:
    data = {
        "id": f"sp-{n:06d}",
        "inat_taxon": n,
        "level": 1,
        "region": "europe",
        "group": "trees",
        "status": "reviewed",
        "note": txt("Écorce lisse.\n\nFeuille ovale.", "Smooth bark.\n\nOval leaf."),
        "habitat": Habitat(
            milieus=["broadleaf-forest", "hedges-edges"],
            text=txt("En forêt.", "In forests."),
            sources=SOURCE,
        ),
    }
    return Species(**{**data, **kw})


def taxon(n: int, name: str = "Latinus", vernacular: bool = True, **kw) -> Taxon:
    data = {
        "inat_id": n,
        "name": f"{name} {n}",
        "rank": "species",
        "family": "Fagaceae",
        "family_names": {"fr": "hêtres", "en": "beeches"},
        "order": "Fagales",
        "names": {"fr": f"Nom{n}", "en": f"Name{n}"} if vernacular else {},
        "photos": [Photo(id=n * 10, ext="jpg", license="cc-by", attribution=f"(c) Auteur{n}")],
        "wikidata": None,
        "gbif": None,
        "taxref": None,
        "europe_observations": 100,
        "countries": {"fr": Presence(observations=50, introduced=False)},
    }
    return Taxon(**{**data, **kw})


def make(species, taxa=None, reviews=None):
    base = Base(
        levels=[Level(number=1, name=txt("N1", "L1"))],
        regions=[
            Region(
                id="europe",
                name=txt("Europe", "Europe"),
                inat_place_id=97391,
                countries=[
                    Country(code="fr", name=txt("France", "France"), inat_place_id=6753),
                    Country(code="be", name=txt("Belgique", "Belgium"), inat_place_id=7008),
                    Country(code="ax", name=txt("Åland", "Åland Islands"), inat_place_id=1),
                    Country(code="im", name=txt("Île de Man", "Isle of Man"), inat_place_id=2),
                ],
            )
        ],
        groups=[
            Group(id="trees", name=txt("Arbres", "Trees"), inat_taxa=[1]),
            Group(id="birds", name=txt("Oiseaux", "Birds"), inat_taxa=[2]),
        ],
        species=species,
        toxicity_reviews=reviews or {},
        retired_species=frozenset(),
        retired_cards=frozenset(),
    )
    taxa = taxa or {s.id: taxon(s.inat_taxon) for s in species}
    return base, Catalog(fetched_on=date(2026, 12, 1), taxa=taxa)


def by_kind(cards, kind):
    return [c for c in cards if c.kind == kind]


def test_identify_card():
    base, cat = make([sp(1)])
    card = by_kind(generate(base, cat, "fr"), "identify")[0]
    assert card.id == "identify::sp-000001"
    assert card.prompt == "Quelle est cette espèce ?"
    assert card.answer == "Nom1"
    assert card.images == ("https://inaturalist-open-data.s3.amazonaws.com/photos/10/medium.jpg",)
    assert card.details == (
        "latin:Latinus 1",
        "family:Fagaceae",
        "trait:Écorce lisse.",
        "trait:Feuille ovale.",
        "where:Pays : France",
    )
    assert card.credits == ("(c) Auteur1 · CC-BY · https://www.inaturalist.org/photos/10",)
    assert card.sources == ("https://www.inaturalist.org/taxa/1",)
    assert card.level == 1 and card.region == "europe" and card.group == "trees"


def test_family_card_lists_other_deck_species():
    base, cat = make([sp(1), sp(2), sp(3), sp(4)])
    card = by_kind(generate(base, cat, "fr"), "family")[0]
    assert card.id == "family::sp-000001"
    assert card.prompt == "Nom1 : de quelle famille ?"
    assert card.answer == "Fagaceae (Hêtres)"  # libellé iNaturalist, majuscule initiale
    assert card.details == ("also:Dans le deck, même famille : Nom2, Nom3",)


def test_family_unknown_omits_card_and_tag():
    base, cat = make([sp(1)], {"sp-000001": taxon(1, family="", family_names={})})
    cards = generate(base, cat, "fr")
    assert by_kind(cards, "family") == []
    assert not any(t.startswith("family::") for c in cards for t in c.tags)


def test_recognize_card_has_photo_in_details_only():
    base, cat = make([sp(1)])
    card = by_kind(generate(base, cat, "fr"), "recognize")[0]
    assert card.id == "recognize::sp-000001"
    assert card.prompt == "Nom1 : comment l'identifier ?"
    assert card.answer == "Écorce lisse.\nFeuille ovale."
    assert card.images == ()
    assert card.details == (
        "img:https://inaturalist-open-data.s3.amazonaws.com/photos/10/medium.jpg",
    )
    assert len(card.credits) == 1


def test_habitat_card():
    base, cat = make([sp(1)])
    card = by_kind(generate(base, cat, "fr"), "habitat")[0]
    assert card.id == "habitat::sp-000001"
    assert card.prompt == "Nom1 : quel est son habitat ?"
    assert card.answer == "forêt de feuillus · haies et lisières"
    assert card.details == ("En forêt.",)
    assert "https://example.org/a" in card.sources


def test_every_habitat_has_a_label_in_both_languages_and_scrub_reads_well():
    for lang, texts in TEXTS.items():
        assert {f"milieu.{h}" for h in HABITATS} <= set(texts), lang
    expected = {"fr": "garrigues, maquis et landes", "en": "scrub, maquis and heath"}
    for lang, label in expected.items():
        base, cat = make(
            [sp(1, habitat=Habitat(milieus=["scrub"], text=txt("a", "b"), sources=SOURCE))]
        )
        assert by_kind(generate(base, cat, lang), "habitat")[0].answer == label


def test_danger_only_when_approved_and_pending_drops_species():
    t = tox()
    approved = sp(1, toxicity=t)
    review = {approved.id: ToxicityReview(by="n", on=date(2026, 12, 1), hash=toxicity_hash(t))}
    base, cat = make([approved, sp(2), sp(3, toxicity=t)], reviews=review)
    cards = generate(base, cat, "fr")
    danger = by_kind(cards, "danger")
    assert [c.id for c in danger] == ["danger::sp-000001"]
    assert danger[0].prompt == "Nom1 : quel danger, et pour qui ?"
    assert danger[0].answer == "mortel — pour : humains, chiens"
    assert danger[0].details == ("parts:Parties en cause : Baies.", "Très dangereuse.")
    assert "toxic" in danger[0].tags
    ids = {c.id.split("::")[1] for c in cards if c.kind != "pair"}
    assert ids == {"sp-000001", "sp-000002"}  # sp-3 pending: whole species absent
    assert "toxic" not in by_kind(cards, "identify")[1].tags


def test_pair_cited_both_sides_gives_one_card():
    a = sp(1, confusions=[Confusion(with_="sp-000002", criterion=txt("Critère A.", "A."))])
    b = sp(2, confusions=[Confusion(with_="sp-000001", criterion=txt("Critère B.", "B."))])
    base, cat = make([b, a])
    pairs = by_kind(generate(base, cat, "fr"), "pair")
    assert len(pairs) == 1
    card = pairs[0]
    assert card.id == "pair::sp-000001--sp-000002"
    assert card.prompt == "Nom1 ou Nom2 : qui est qui ?"
    assert card.answer == "← Nom1\nNom2 →"
    assert card.details == ("Critère A.",)
    assert len(card.images) == 2 and "/10/" in card.images[0] and "/20/" in card.images[1]
    assert len(card.credits) == 2


def test_pair_with_reference_takes_deck_species_level():
    a = sp(
        5,
        level=2,
        group="birds",
        confusions=[Confusion(with_="sp-000001", criterion=txt("Critère.", "C."))],
    )
    ref = sp(1, role="reference", level=None, region=None, group=None, status="draft", note=None)
    base, cat = make([ref, a])
    cards = generate(base, cat, "fr")
    assert [c.kind for c in cards if c.id.startswith("identify")] == ["identify"]
    pair = by_kind(cards, "pair")[0]
    assert pair.id == "pair::sp-000001--sp-000005"
    assert (pair.level, pair.group) == (2, "birds")


def test_pair_skipped_without_photo():
    a = sp(1, confusions=[Confusion(with_="sp-000002", criterion=txt("C.", "C."))])
    ref = sp(2, role="reference", level=None, region=None, group=None, status="draft")
    base, cat = make([a, ref], {"sp-000001": taxon(1), "sp-000002": taxon(2, photos=[])})
    assert by_kind(generate(base, cat, "fr"), "pair") == []


def test_no_vernacular_name_uses_latin():
    base, cat = make([sp(1)], {"sp-000001": taxon(1, vernacular=False)})
    cards = generate(base, cat, "fr")
    identify = by_kind(cards, "identify")[0]
    assert identify.answer == "Latinus 1"
    assert "latin:Latinus 1" not in identify.details
    assert by_kind(cards, "habitat")[0].prompt == "Latinus 1 : quel est son habitat ?"


def test_tags_countries_and_introduced():
    cat_taxon = taxon(
        1,
        countries={
            "fr": Presence(observations=50, introduced=False),
            "be": Presence(observations=30, introduced=True),
        },
    )
    base, cat = make([sp(1)], {"sp-000001": cat_taxon})
    card = by_kind(generate(base, cat, "en"), "identify")[0]
    assert {
        "nature",
        "language::en",
        "level::1",
        "region::europe",
        "group::trees",
        "family::fagaceae",
        "kind::identify",
        "country::fr",
        "introduced::be",
        "id::identify::sp-000001",
    } <= set(card.tags)
    assert "country::be" not in card.tags
    assert card.details[-2:] == ("where:Countries: France", "where:Introduced in: Belgium")


def test_order_by_level_group_species_kind():
    base, cat = make(
        [sp(1, group="birds"), sp(2, level=1, group="trees"), sp(3, level=2, group="trees")]
    )
    ids = [c.id for c in generate(base, cat, "fr") if c.kind == "identify"]
    assert ids == ["identify::sp-000002", "identify::sp-000001", "identify::sp-000003"]
    first = [c.kind for c in generate(base, cat, "fr")][:4]
    assert first == ["identify", "family", "recognize", "habitat"]


def test_texts_have_same_keys():
    assert set(TEXTS["fr"]) == set(TEXTS["en"])


def test_pair_criterion_ignores_draft_species():
    draft = sp(
        1,
        status="draft",
        confusions=[Confusion(with_="sp-000002", criterion=txt("Brouillon.", "D."))],
    )
    kept = sp(2, confusions=[Confusion(with_="sp-000001", criterion=txt("Relu.", "R."))])
    base, cat = make([draft, kept])
    # the draft species is a deck species that is not retained: no pair at all
    assert by_kind(generate(base, cat, "fr"), "pair") == []
    ref = sp(
        1,
        role="reference",
        level=None,
        region=None,
        group=None,
        status="draft",
        note=None,
        confusions=[Confusion(with_="sp-000002", criterion=txt("Réf.", "R."))],
    )
    base, cat = make([ref, kept])
    assert by_kind(generate(base, cat, "fr"), "pair")[0].details == ("Relu.",)


def test_pair_partner_pending_toxicity_is_skipped():
    pending = sp(1, toxicity=tox())
    kept = sp(2, confusions=[Confusion(with_="sp-000001", criterion=txt("C.", "C."))])
    base, cat = make([pending, kept])
    assert by_kind(generate(base, cat, "fr"), "pair") == []


def test_pair_with_reference_partner_still_works():
    ref = sp(1, role="reference", level=None, region=None, group=None, status="draft", note=None)
    kept = sp(2, confusions=[Confusion(with_="sp-000001", criterion=txt("C.", "C."))])
    base, cat = make([ref, kept])
    assert [c.id for c in by_kind(generate(base, cat, "fr"), "pair")] == [
        "pair::sp-000001--sp-000002"
    ]


def test_cards_use_taxon_photos_only():
    base, cat = make([sp(1, photos=[999])])
    assert by_kind(generate(base, cat, "fr"), "identify")[0].images != ()


def test_vernacular_names_get_a_capital_first_letter_but_latin_names_never_change():
    lower = taxon(
        1, names={"fr": "if à baies", "en": "common yew"}, family_names={"en": "yew family"}
    )
    base, cat = make([sp(1)], {"sp-000001": lower})
    cards = generate(base, cat, "en")
    assert by_kind(cards, "identify")[0].answer == "Common yew"
    assert by_kind(cards, "family")[0].answer == "Fagaceae (Yew family)"
    assert by_kind(cards, "habitat")[0].prompt == "Common yew: where is it found?"
    assert by_kind(generate(base, cat, "fr"), "identify")[0].answer == "If à baies"
    latin = taxon(1, name="genus", vernacular=False)  # nom latin tel quel, même en minuscule
    base, cat = make([sp(1)], {"sp-000001": latin})
    assert by_kind(generate(base, cat, "fr"), "identify")[0].answer == "genus 1"


def test_country_unknown_to_the_regions_shows_its_code():
    unknown = taxon(1, countries={"zz": Presence(observations=50, introduced=False)})
    base, cat = make([sp(1)], {"sp-000001": unknown})
    assert by_kind(generate(base, cat, "fr"), "identify")[0].details[-1] == "where:Pays : ZZ"


def test_french_prompts_carry_no_gendered_pronoun():
    fr = TEXTS["fr"]
    for key in ("family", "recognize", "habitat", "danger", "pair"):
        words = fr[key].replace("'", " ").split()
        assert not {"la", "le", "elle", "il", "laquelle", "lequel", "-elle", "-il"} & set(words)
        assert not any(w.endswith(("-elle", "-il", "-t-on")) for w in words), fr[key]


def test_country_names_are_sorted_ignoring_accents():
    present = Presence(observations=50, introduced=False)
    many = taxon(1, countries={c: present for c in ("fr", "im", "be", "ax")})
    base, cat = make([sp(1)], {"sp-000001": many})
    card = by_kind(generate(base, cat, "fr"), "identify")[0]
    assert card.details[-1] == "where:Pays : Åland, Belgique, France, Île de Man"


def two_photos(n: int) -> list[Photo]:
    return [
        Photo(id=n * 10 + i, ext="jpg", license="cc-by", attribution=f"(c) Auteur{n}")
        for i in (0, 1)
    ]


def test_recognize_shows_the_second_photo_and_identify_the_first():
    base, cat = make([sp(1)], {"sp-000001": taxon(1, photos=two_photos(1))})
    cards = generate(base, cat, "fr")
    assert "/10/" in by_kind(cards, "identify")[0].images[0]
    recognize = by_kind(cards, "recognize")[0]
    assert recognize.details == (
        "img:https://inaturalist-open-data.s3.amazonaws.com/photos/11/medium.jpg",
    )
    assert recognize.credits[0].endswith("/photos/11")


def test_family_others_exclude_draft_and_pending_species():
    draft = sp(2, status="draft")
    pending = sp(3, toxicity=tox())
    base, cat = make([sp(1), draft, pending, sp(4)])
    card = by_kind(generate(base, cat, "fr"), "family")[0]
    assert card.id == "family::sp-000001"
    assert card.details == ("also:Dans le deck, même famille : Nom4",)


def pair_between(level_a: int, level_b: int):
    a = sp(1, level=level_a, confusions=[Confusion(with_="sp-000002", criterion=txt("C.", "C."))])
    b = sp(2, level=level_b)
    base, cat = make([a, b])
    base = base.model_copy(
        update={"levels": [Level(number=n, name=txt(f"N{n}", f"L{n}")) for n in (1, 2)]}
    )
    return by_kind(generate(base, cat, "fr"), "pair")[0]


def test_pair_between_retained_species_goes_to_the_higher_level():
    assert pair_between(1, 2).level == 2
    assert pair_between(2, 1).level == 2


def test_pair_level_tie_goes_to_the_smallest_id():
    pair = pair_between(1, 1)
    assert "level::1" in pair.tags
    a = sp(1, group="trees", confusions=[Confusion(with_="sp-000002", criterion=txt("C.", "C."))])
    b = sp(2, group="birds")
    base, cat = make([a, b])
    assert by_kind(generate(base, cat, "fr"), "pair")[0].group == "trees"


def test_credit_of_an_observation_photo_links_to_the_observation():
    from nature.deck.cards import _credit

    taxon_photo = Photo(id=10, ext="jpg", license="cc0", attribution="(c) A")
    observed = taxon_photo.model_copy(update={"observation": 77})
    assert _credit(taxon_photo).endswith("https://www.inaturalist.org/photos/10")
    assert _credit(observed) == "(c) A · CC0 · https://www.inaturalist.org/observations/77"


def _with_families(base, families):
    return base.model_copy(update={"families": families})


def test_family_card_prefers_the_editorial_family_names():
    family = FamilyNames(fr="Fagacées", en="beech family")
    base, cat = make([sp(1)])
    base = _with_families(base, {"Fagaceae": family})
    en = by_kind(generate(base, cat, "en"), "family")[0]
    fr = by_kind(generate(base, cat, "fr"), "family")[0]
    assert en.answer == "Fagaceae (Beech family)"
    assert fr.answer == "Fagaceae (Fagacées)"


def test_family_card_falls_back_to_the_catalog_names_without_editorial_entry():
    base, cat = make([sp(1)])
    base = _with_families(base, {"Rosaceae": FamilyNames(fr="Rosacées", en="rose family")})
    assert by_kind(generate(base, cat, "en"), "family")[0].answer == "Fagaceae (Beeches)"


def _pair_photo_fixture(**conf):
    a = sp(1, confusions=[Confusion(with_="sp-000002", criterion=txt("A.", "A."), **conf)])
    b = sp(2)
    taxa = {
        "sp-000001": taxon(1, photos=two_photos(1)),
        "sp-000002": taxon(2, photos=two_photos(2)),
    }
    base, cat = make([a, b], taxa)
    (card,) = by_kind(generate(base, cat, "fr"), "pair")
    return card


def test_pair_uses_the_first_photos_by_default():
    card = _pair_photo_fixture()
    assert "/10/" in card.images[0] and "/20/" in card.images[1]


def test_pair_photo_choice_of_the_citing_and_the_other_species():
    card = _pair_photo_fixture(photo=2, other_photo=2)
    assert "/11/" in card.images[0] and "/21/" in card.images[1]
    assert "Auteur1" in card.credits[0] and "Auteur2" in card.credits[1]
    assert card.id == "pair::sp-000001--sp-000002"


def test_pair_photo_choice_follows_the_sides_when_the_citer_has_the_larger_id():
    a = sp(1)
    b = sp(2, confusions=[Confusion(with_="sp-000001", criterion=txt("B.", "B."), photo=2)])
    taxa = {
        "sp-000001": taxon(1, photos=two_photos(1)),
        "sp-000002": taxon(2, photos=two_photos(2)),
    }
    base, cat = make([a, b], taxa)
    (card,) = by_kind(generate(base, cat, "fr"), "pair")
    assert "/10/" in card.images[0] and "/21/" in card.images[1]


def test_pair_photo_falls_back_to_the_first_when_the_index_does_not_exist():
    a = sp(1, confusions=[Confusion(with_="sp-000002", criterion=txt("A.", "A."), photo=2)])
    b = sp(2)
    base, cat = make([a, b])  # one photo each
    (card,) = by_kind(generate(base, cat, "fr"), "pair")
    assert "/10/" in card.images[0] and "/20/" in card.images[1]


def test_pair_cited_both_ways_takes_the_photos_of_the_smallest_citing_id():
    a = sp(1, confusions=[Confusion(with_="sp-000002", criterion=txt("A.", "A."), photo=2)])
    b = sp(
        2,
        confusions=[
            Confusion(with_="sp-000001", criterion=txt("B.", "B."), photo=1, other_photo=1)
        ],
    )
    taxa = {
        "sp-000001": taxon(1, photos=two_photos(1)),
        "sp-000002": taxon(2, photos=two_photos(2)),
    }
    base, cat = make([b, a], taxa)
    (card,) = by_kind(generate(base, cat, "fr"), "pair")
    assert card.details == ("A.",)
    assert "/11/" in card.images[0] and "/20/" in card.images[1]


def test_pair_sources_list_confusion_sources_before_taxon_links():
    src = [Source(title="Page", url="https://example.org/a")]
    src2 = [
        Source(title="Page", url="https://example.org/a"),
        Source(title="B", url="https://example.org/b"),
    ]
    a = sp(1, confusions=[Confusion(with_="sp-000002", criterion=txt("A.", "A."), sources=src)])
    b = sp(2, confusions=[Confusion(with_="sp-000001", criterion=txt("B.", "B."), sources=src2)])
    taxa = {
        "sp-000001": taxon(1, photos=two_photos(1)),
        "sp-000002": taxon(2, photos=two_photos(2)),
    }
    base, cat = make([a, b], taxa)
    (card,) = by_kind(generate(base, cat, "fr"), "pair")
    assert card.sources[:2] == ("https://example.org/a", "https://example.org/b")
    assert len(card.sources) == 4 and all("inaturalist" in u for u in card.sources[2:])


def test_pair_without_confusion_sources_keeps_only_taxon_links():
    card = _pair_photo_fixture()
    assert len(card.sources) == 2 and all("inaturalist" in u for u in card.sources)


# -- no species before its dangerous lookalikes (docs/decisions.md, "Règle générale de publication")


def approved(*species: Species) -> dict[str, ToxicityReview]:
    return {
        s.id: ToxicityReview(by="n", on=date(2026, 12, 1), hash=toxicity_hash(s.toxicity))
        for s in species
        if s.toxicity is not None
    }


def shipped(cards) -> set[str]:
    return {c.id.split("::")[1] for c in cards if c.kind != "pair"}


def cites(n: int, other: int, **kw) -> Species:
    return sp(n, confusions=[Confusion(with_=f"sp-{other:06d}", criterion=txt("C.", "C."))], **kw)


def test_an_edible_species_waits_for_its_deadly_lookalike_to_be_approved():
    edible = cites(1, 2)
    deadly = sp(2, toxicity=tox())
    base, cat = make([edible, deadly, sp(3)])
    assert shipped(generate(base, cat, "fr")) == {"sp-000003"}
    assert withheld(base) == {"sp-000001": ("sp-000002",)}


def test_the_lookalike_counts_whichever_species_cites_the_other():
    edible = sp(1)
    deadly = cites(2, 1, toxicity=tox())
    base, cat = make([edible, deadly])
    assert shipped(generate(base, cat, "fr")) == set()
    assert withheld(base) == {"sp-000001": ("sp-000002",)}


def test_the_species_comes_back_once_its_lookalike_is_approved():
    edible = cites(1, 2)
    deadly = sp(2, toxicity=tox())
    base, cat = make([edible, deadly], reviews=approved(deadly))
    cards = generate(base, cat, "fr")
    assert shipped(cards) == {"sp-000001", "sp-000002"}
    assert [c.id for c in by_kind(cards, "pair")] == ["pair::sp-000001--sp-000002"]
    assert withheld(base) == {}


def test_a_draft_dangerous_lookalike_also_holds_the_species_back():
    edible = cites(1, 2)
    deadly = sp(2, toxicity=tox(), status="draft")
    base, cat = make([edible, deadly], reviews=approved(deadly))
    assert shipped(generate(base, cat, "fr")) == set()
    assert withheld(base) == {"sp-000001": ("sp-000002",)}


def test_a_harmless_lookalike_never_holds_a_species_back():
    edible = cites(1, 2)
    base, cat = make([edible, sp(2, status="draft")])
    assert shipped(generate(base, cat, "fr")) == {"sp-000001"}
    assert withheld(base) == {}


def test_a_chain_of_lookalikes_waits_for_its_last_link():
    # 1 (edible) looks like 2 (toxic, approved), which looks like 3 (deadly, pending).
    toxic = cites(2, 3, toxicity=tox())
    pending = sp(3, toxicity=tox())
    base, cat = make([cites(1, 2), toxic, pending], reviews=approved(toxic))
    assert shipped(generate(base, cat, "fr")) == set()
    assert withheld(base) == {"sp-000001": ("sp-000002",), "sp-000002": ("sp-000003",)}
    base, cat = make([cites(1, 2), toxic, pending], reviews=approved(toxic, pending))
    assert shipped(generate(base, cat, "fr")) == {"sp-000001", "sp-000002", "sp-000003"}


def test_dangerous_species_that_cite_each_other_ship_together():
    a = cites(1, 2, toxicity=tox())
    b = cites(2, 1, toxicity=tox())
    base, cat = make([a, b], reviews=approved(a, b))
    assert shipped(generate(base, cat, "fr")) == {"sp-000001", "sp-000002"}


def test_a_loop_held_back_from_outside_ends():
    a = cites(1, 2, toxicity=tox())
    b = sp(
        2,
        toxicity=tox(),
        confusions=[
            Confusion(with_=other, criterion=txt("C.", "C."))
            for other in ("sp-000001", "sp-000003")
        ],
    )
    pending = sp(3, toxicity=tox())
    base, cat = make([a, b, pending], reviews=approved(a, b))
    assert shipped(generate(base, cat, "fr")) == set()
    assert withheld(base) == {
        "sp-000001": ("sp-000002",),
        "sp-000002": ("sp-000001", "sp-000003"),
    }
