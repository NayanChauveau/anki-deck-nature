from datetime import date

import pytest

from nature.base.models import (
    Base,
    Catalog,
    Confusion,
    Country,
    CountryOverrides,
    FamilyNames,
    Group,
    Habitat,
    Level,
    ObservationPhoto,
    Photo,
    Presence,
    Region,
    Species,
    Taxon,
    Text,
    Toxicity,
    ToxicityReview,
)
from nature.base.review import pending_toxicity, toxicity_hash, toxicity_state
from nature.base.validate import Issue, validate

SOURCE = [{"title": "Source", "url": "https://example.org/"}]


def txt(fr: str = "Texte.", en: str = "Text.") -> Text:
    return Text(fr=fr, en=en)


def habitat() -> Habitat:
    return Habitat(milieus=["broadleaf-forest"], text=txt(), sources=SOURCE)


def toxicity(**kw) -> Toxicity:
    data = {
        "parts": txt("Aiguilles.", "Needles."),
        "targets": ["humans"],
        "severity": "deadly",
        "text": txt(),
        "sources": SOURCE,
    }
    return Toxicity(**{**data, **kw})


def robur(**kw) -> Species:
    data = {
        "id": "sp-000001",
        "inat_taxon": 1001,
        "level": 1,
        "region": "europe",
        "group": "arbres",
        "note": txt(),
        "habitat": habitat(),
    }
    return Species(**{**data, **kw})


def taxus(**kw) -> Species:
    data = {
        "id": "sp-000004",
        "inat_taxon": 1004,
        "level": 1,
        "region": "europe",
        "group": "arbres",
        "note": txt(),
        "habitat": habitat(),
        "toxicity": toxicity(),
    }
    return Species(**{**data, **kw})


def make_base(**overrides) -> Base:
    data = {
        "levels": [Level(number=1, name=txt("Incontournables", "Essentials"))],
        "regions": [
            Region(id="europe", name=txt("Europe", "Europe"), inat_place_id=97391, countries=[])
        ],
        "groups": [Group(id="arbres", name=txt("Arbres", "Trees"), inat_taxa=[47126])],
        "species": [robur()],
        "toxicity_reviews": {},
        "retired_species": frozenset(),
        "retired_cards": frozenset(),
    }
    return Base(**{**data, **overrides})


def paths(issues: list[Issue]) -> set[str]:
    return {i.path for i in issues}


def test_valid_base_has_no_issue():
    assert validate(make_base()) == []


def test_duplicate_species_id_and_taxon():
    issues = validate(make_base(species=[robur(), robur()]))
    messages = [i.message for i in issues]
    assert any("identifiant" in m and "double" in m for m in messages)
    assert any("taxon" in m for m in messages)


def test_retired_species_id_cannot_come_back():
    issues = validate(make_base(retired_species=frozenset({"sp-000001"})))
    assert "sp-000001" in paths(issues)


def test_deck_species_needs_known_level_region_group():
    issues = validate(make_base(species=[robur(level=None, region="mars", group="nope")]))
    assert paths(issues) == {"sp-000001.level", "sp-000001.region", "sp-000001.group"}
    assert validate(make_base(species=[robur(level=9)]))[0].path == "sp-000001.level"


def test_reference_cannot_have_a_level():
    ref = Species(id="sp-000009", inat_taxon=1009, role="reference", level=1)
    assert Issue("sp-000009.level", "interdit pour une espèce de référence") in validate(
        make_base(species=[ref])
    )


def test_reference_cannot_have_deck_fields():
    ref = Species(
        id="sp-000009",
        inat_taxon=1009,
        role="reference",
        region="europe",
        group="arbres",
        note=txt(),
        habitat=habitat(),
        toxicity=toxicity(),
    )
    got = paths(validate(make_base(species=[ref])))
    assert got == {f"sp-000009.{f}" for f in ("region", "group", "note", "habitat", "toxicity")}


def test_reference_status_is_ignored():
    ref = Species(id="sp-000009", inat_taxon=1009, role="reference", status="reviewed")
    assert validate(make_base(species=[ref])) == []


def test_reviewed_deck_species_needs_note_and_habitat():
    issues = validate(make_base(species=[robur(status="reviewed", note=None, habitat=None)]))
    assert paths(issues) == {"sp-000001.note", "sp-000001.habitat"}
    assert validate(make_base(species=[robur(note=None, habitat=None)])) == []


def test_reviewed_species_with_unapproved_toxicity_is_refused():
    issues = validate(make_base(species=[taxus(status="reviewed")]))
    expected = Issue(
        "sp-000004.toxicity", "toxicité en attente de la validation de Nayan (make review)"
    )
    assert expected in issues


def test_draft_species_with_unapproved_toxicity_is_accepted():
    assert validate(make_base(species=[taxus()])) == []


def test_reviewed_species_with_approved_toxicity_is_accepted():
    sp = taxus(status="reviewed")
    review = ToxicityReview(by="Nayan", on=date(2026, 12, 23), hash=toxicity_hash(sp.toxicity))
    assert validate(make_base(species=[sp], toxicity_reviews={sp.id: review})) == []


def test_editing_an_approved_toxicity_makes_it_pending_again():
    sp = taxus()
    review = ToxicityReview(by="Nayan", on=date(2026, 12, 23), hash=toxicity_hash(sp.toxicity))
    base = make_base(species=[sp], toxicity_reviews={sp.id: review})
    assert toxicity_state(base, sp) == "approved"
    edited = sp.model_copy(
        update={"toxicity": sp.toxicity.model_copy(update={"severity": "toxic"})}
    )
    assert toxicity_state(base.model_copy(update={"species": [edited]}), edited) == "pending"


def test_toxicity_state_none_and_pending_list():
    base = make_base(species=[taxus(), robur()])
    assert toxicity_state(base, base.species[1]) == "none"
    assert [s.id for s in pending_toxicity(base)] == ["sp-000004"]


def test_toxicity_hash_is_stable_and_content_sensitive():
    t = toxicity()
    assert toxicity_hash(t) == toxicity_hash(toxicity())
    assert toxicity_hash(t) != toxicity_hash(toxicity(severity="toxic"))


def test_forbidden_word_is_reported():
    issues = validate(make_base(species=[robur(note=Text(fr="Glands comestibles.", en="Acorns."))]))
    assert any("comestible" in i.message for i in issues)


def test_forbidden_words_cover_every_text_both_languages_case_insensitive():
    sp = taxus(
        note=txt("Un SANS DANGER.", "Fine."),
        habitat=Habitat(milieus=["coast"], text=txt("Ok.", "Is Edible."), sources=SOURCE),
        toxicity=toxicity(parts=txt("Inoffensive.", "x"), text=txt("y", "Safe to eat")),
        confusions=[Confusion(with_="sp-000001", criterion=txt("Harmless.", "z"))],
    )
    issues = validate(make_base(species=[robur(), sp]))
    assert {
        "sp-000004.note",
        "sp-000004.habitat.text",
        "sp-000004.toxicity.parts",
        "sp-000004.toxicity.text",
        "sp-000004.confusions[0].criterion",
    } <= paths(issues)
    assert any("inoffensi" in i.message for i in issues)


def test_confusion_must_target_another_existing_species():
    selfish = robur(confusions=[Confusion(with_="sp-000001", criterion=txt())])
    ghost = taxus(confusions=[Confusion(with_="sp-999999", criterion=txt())])
    issues = validate(make_base(species=[selfish, ghost]))
    assert {"sp-000001.confusions[0].with", "sp-000004.confusions[0].with"} <= paths(issues)


def test_toxicity_review_for_unknown_species_is_refused():
    review = ToxicityReview(by="Nayan", on=date(2026, 12, 23), hash="x")
    issues = validate(make_base(toxicity_reviews={"sp-123456": review}))
    assert "sp-123456" in paths(issues)


def test_toxicity_hash_golden_vector():
    # Hashes are persisted in data/toxicity-reviews.yml: this digest must never change.
    # Computed independently with `python3 -c "hashlib.sha256(s.encode()).hexdigest()"` on the
    # literal JSON string (sorted keys, ensure_ascii=False, default ", " / ": " separators):
    # {"parts": {"en": "Berries.", "fr": "Baies à noyau."}, "severity": "toxic",
    #  "sources": [{"title": "Source", "url": "https://example.org/"}], "targets": ["humans"],
    #  "text": {"en": "Toxic.", "fr": "Toxique."}}
    t = toxicity(
        parts=txt("Baies à noyau.", "Berries."), severity="toxic", text=txt("Toxique.", "Toxic.")
    )
    assert toxicity_hash(t) == "a9f4baa9c27ac8b8789a3e2b60a0146b4dbe6c89bb30ee03f7513ff7333aea65"


def _taxon(photos: int, inat_id: int = 1001, rank: str = "species", names=None) -> Taxon:
    return Taxon(
        inat_id=inat_id,
        name="Genus species",
        rank=rank,
        family="Familia",
        family_names={"fr": "famille", "en": "family"},
        order="Ordo",
        names=names or {},
        photos=[Photo(id=i, ext="jpg", license="cc0", attribution="x") for i in range(photos)],
        wikidata=None,
        gbif=None,
        taxref=None,
        europe_observations=0,
        countries={},
    )


def _catalog(**taxa: Taxon) -> Catalog:
    return Catalog(fetched_on=date(2026, 12, 23), taxa=taxa)


def test_species_missing_from_catalog_is_reported():
    issues = validate(make_base(), _catalog())
    assert issues == [Issue("sp-000001", "absente du catalogue, lancer make fetch")]


def test_catalog_is_not_required():
    assert validate(make_base(species=[robur(status="reviewed")])) == []


def test_reviewed_deck_species_needs_a_photo():
    base = make_base(species=[robur(status="reviewed")])
    assert validate(base, _catalog(**{"sp-000001": _taxon(0)})) == [
        Issue("sp-000001", "aucune photo utilisable")
    ]
    assert validate(base, _catalog(**{"sp-000001": _taxon(1)})) == []


def test_draft_and_reference_species_need_no_photo():
    base = make_base(
        species=[
            robur(),
            Species(id="sp-000002", inat_taxon=1002, role="reference", status="reviewed"),
        ]
    )
    catalog = _catalog(**{"sp-000001": _taxon(0), "sp-000002": _taxon(0, 1002)})
    assert validate(base, catalog) == []


STALE = "catalogue périmé, lancer make fetch"


def test_catalog_taxon_id_differing_from_the_file_is_stale():
    base = make_base()
    assert validate(base, _catalog(**{"sp-000001": _taxon(1, inat_id=999)})) == [
        Issue("sp-000001", STALE)
    ]


def test_photo_override_differing_from_the_catalog_is_stale():
    catalog = _catalog(**{"sp-000001": _taxon(2)})  # photos 0 and 1
    assert validate(make_base(species=[robur(photos=[0, 1])]), catalog) == []
    assert validate(make_base(species=[robur(photos=[1, 0])]), catalog) == [
        Issue("sp-000001", STALE)
    ]


def test_name_override_differing_from_the_catalog_is_stale():
    catalog = _catalog(**{"sp-000001": _taxon(1, names={"fr": "Chêne"})})
    assert validate(make_base(species=[robur(names={"fr": "Chêne"})]), catalog) == []
    assert validate(make_base(species=[robur(names={"fr": "Rouvre"})]), catalog) == [
        Issue("sp-000001", STALE)
    ]
    assert validate(make_base(species=[robur(names={"en": "Oak"})]), catalog) == [
        Issue("sp-000001", STALE)
    ]


def test_deck_species_must_be_of_rank_species():
    catalog = _catalog(**{"sp-000001": _taxon(1, rank="genus")})
    issues = validate(make_base(), catalog)
    assert [i.path for i in issues] == ["sp-000001"] and "genus" in issues[0].message
    ref = Species(id="sp-000001", inat_taxon=1001, role="reference", status="reviewed")
    assert validate(make_base(species=[ref]), catalog) == []


def test_forbidden_word_in_a_names_override_is_reported():
    issues = validate(make_base(species=[robur(names={"fr": "Rainette sans danger"})]))
    assert Issue("sp-000001.names.fr", "mot interdit « sans danger » (fr)") in issues


def test_forbidden_words_ignore_case_and_any_kind_of_space():
    nbsp = validate(make_base(species=[robur(note=txt("Plante sans\u00a0danger.", "Text."))]))
    assert any("sans danger" in i.message for i in nbsp)
    narrow = validate(make_base(species=[robur(note=txt("Texte.", "Safe\u202fto  EAT"))]))
    assert any("safe to eat" in i.message for i in narrow)


def test_photo_override_naming_an_observation_photo_is_consistent_with_the_catalog():
    base_taxon = _taxon(1)
    observed = base_taxon.photos[0].model_copy(update={"id": 70, "observation": 7})
    catalog = _catalog(**{"sp-000001": base_taxon.model_copy(update={"photos": [observed]})})
    assert validate(make_base(species=[robur(photos=[70])]), catalog) == []
    assert validate(make_base(species=[robur(photos=[71])]), catalog) == [Issue("sp-000001", STALE)]


def test_pinned_observation_photo_must_match_the_catalog_observation():
    base_taxon = _taxon(1)
    observed = base_taxon.photos[0].model_copy(update={"id": 70, "observation": 7})
    catalog = _catalog(**{"sp-000001": base_taxon.model_copy(update={"photos": [observed]})})

    def check(observation, photo):
        pinned = ObservationPhoto(observation=observation, photo=photo)
        return validate(make_base(species=[robur(photos=[pinned])]), catalog)

    assert check(7, 70) == []
    assert check(8, 70) == [Issue("sp-000001", STALE)]
    assert check(7, 71) == [Issue("sp-000001", STALE)]


def _france_base(**species_kw) -> Base:
    europe = Region(
        id="europe",
        name=txt("Europe", "Europe"),
        inat_place_id=97391,
        countries=[Country(code="fr", name=txt("France", "France"), inat_place_id=6753)],
    )
    return make_base(regions=[europe], species=[robur(**species_kw)])


def test_native_in_must_name_countries_of_the_region():
    base = _france_base(native_in=["fr", "zz"])
    assert validate(base) == [Issue("sp-000001.native_in", "pays inconnu dans la région : zz")]
    assert validate(_france_base(native_in=["fr"])) == []


def test_catalog_marking_a_native_country_as_introduced_is_stale():
    taxon = _taxon(1).model_copy(
        update={"countries": {"fr": Presence(observations=50, introduced=True)}}
    )
    catalog = _catalog(**{"sp-000001": taxon})
    assert validate(_france_base(native_in=["fr"]), catalog) == [Issue("sp-000001", STALE)]
    assert validate(make_base(species=[robur()]), catalog) == []


def test_introduced_in_must_name_countries_of_the_region_and_not_native_ones():
    base = _france_base(introduced_in=["zz"])
    assert validate(base) == [Issue("sp-000001.introduced_in", "pays inconnu dans la région : zz")]
    base = _france_base(native_in=["fr"], introduced_in=["fr"])
    assert validate(base) == [Issue("sp-000001.introduced_in", "pays aussi dans native_in : fr")]
    assert validate(_france_base(introduced_in=["fr"])) == []


def test_catalog_marking_an_introduced_country_as_native_is_stale():
    taxon = _taxon(1).model_copy(
        update={"countries": {"fr": Presence(observations=50, introduced=False)}}
    )
    catalog = _catalog(**{"sp-000001": taxon})
    assert validate(_france_base(introduced_in=["fr"]), catalog) == [Issue("sp-000001", STALE)]


def test_family_without_names_says_what_to_add_once_per_family():
    nameless = _taxon(1).model_copy(update={"family_names": {"en": "family"}})
    species = [robur(status="reviewed"), robur(status="reviewed", id="sp-000002", inat_taxon=2)]
    catalog = _catalog(**{"sp-000001": nameless, "sp-000002": nameless})
    issues = [i for i in validate(make_base(species=species), catalog) if "families" in i.message]
    assert issues == [Issue("sp-000001", "ajouter Familia à data/families.yml (fr et en)")]


def test_family_named_by_the_editorial_file_or_by_inat_in_both_languages_is_fine():
    nameless = _taxon(1).model_copy(update={"family_names": {}})
    base = make_base(species=[robur(status="reviewed")])
    catalog = _catalog(**{"sp-000001": nameless})
    assert len(validate(base, catalog)) == 1
    editorial = base.model_copy(
        update={"families": {"Familia": FamilyNames(fr="Familiacées", en="familia family")}}
    )
    assert validate(editorial, catalog) == []
    assert validate(base, _catalog(**{"sp-000001": _taxon(1)})) == []


def test_family_names_are_not_required_for_drafts():
    nameless = _taxon(1).model_copy(update={"family_names": {}})
    assert validate(make_base(), _catalog(**{"sp-000001": nameless})) == []


def test_country_overrides_must_name_countries_of_the_region():
    base = _france_base(countries=CountryOverrides(exclude=["zz"], include=["yy"]))
    assert validate(base) == [
        Issue("sp-000001.countries.exclude", "pays inconnu dans la région : zz"),
        Issue("sp-000001.countries.include", "pays inconnu dans la région : yy"),
    ]
    assert validate(_france_base(countries=CountryOverrides(exclude=["fr"]))) == []


def test_country_cannot_be_both_excluded_and_included():
    base = _france_base(countries=CountryOverrides(exclude=["fr"], include=["fr"]))
    assert validate(base) == [Issue("sp-000001.countries", "pays à la fois exclu et inclus : fr")]


def test_catalog_not_matching_the_country_overrides_is_stale():
    present = {"fr": Presence(observations=50, introduced=False)}
    kept = _catalog(**{"sp-000001": _taxon(1).model_copy(update={"countries": present})})
    gone = _catalog(**{"sp-000001": _taxon(1).model_copy(update={"countries": {}})})
    exclude = CountryOverrides(exclude=["fr"])
    include = CountryOverrides(include=["fr"])
    assert validate(_france_base(countries=exclude), kept) == [Issue("sp-000001", STALE)]
    assert validate(_france_base(countries=exclude), gone) == []
    assert validate(_france_base(countries=include), gone) == [Issue("sp-000001", STALE)]
    assert validate(_france_base(countries=include), kept) == []


def test_confusion_photo_index_must_be_1_or_2():
    from pydantic import ValidationError

    for field in ("photo", "other_photo"):
        for bad in (0, 3):
            with pytest.raises(ValidationError):
                Confusion(with_="sp-000002", criterion=txt(), **{field: bad})


def test_confusion_photo_must_exist_in_the_catalog_for_a_reviewed_species():
    base = make_base(
        species=[
            robur(
                status="reviewed",
                confusions=[Confusion(with_="sp-000004", criterion=txt(), photo=2)],
            ),
            taxus(status="reviewed"),
        ]
    )
    one = _catalog(**{"sp-000001": _taxon(2), "sp-000004": _taxon(1, 1004)})
    assert "sp-000001.confusions[0].photo" not in paths(validate(base, one))
    short = _catalog(**{"sp-000001": _taxon(1), "sp-000004": _taxon(1, 1004)})
    assert "sp-000001.confusions[0].photo" in paths(validate(base, short))
    base = make_base(
        species=[
            robur(
                status="reviewed",
                confusions=[Confusion(with_="sp-000004", criterion=txt(), other_photo=2)],
            ),
            taxus(status="reviewed"),
        ]
    )
    assert "sp-000001.confusions[0].other_photo" in paths(validate(base, short))


def test_empty_photo_extension_in_the_catalog_is_stale():
    taxon = _taxon(1)
    taxon = taxon.model_copy(update={"photos": [taxon.photos[0].model_copy(update={"ext": ""})]})
    issues = validate(make_base(), _catalog(**{"sp-000001": taxon}))
    assert Issue("sp-000001", STALE) in issues
