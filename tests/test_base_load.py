import json
import shutil
from pathlib import Path

import pytest
from pydantic import ValidationError

from nature.base.load import BaseError, load_base
from nature.base.models import (
    Confusion,
    Habitat,
    ObservationPhoto,
    Species,
    Text,
    Toxicity,
    base_json_schema,
)

ROOT = Path(__file__).parent.parent
FIXTURE = Path(__file__).parent / "fixtures" / "base"


def test_load_base_reads_every_species_file():
    base = load_base(FIXTURE)
    assert [s.id for s in base.species] == ["sp-000001", "sp-000002", "sp-000003"]
    assert base.species_by_id()["sp-000001"].habitat is not None
    assert base.species_by_id()["sp-000002"].toxicity.severity == "irritant"
    assert base.toxicity_reviews == {}


def test_load_real_base():
    base = load_base(ROOT)
    assert [g.id for g in base.groups][:3] == ["arbres", "fleurs", "oiseaux"]
    assert [lvl.number for lvl in base.levels] == [1, 2, 3]
    europe = base.regions[0]
    codes = [c.code for c in europe.countries]
    assert europe.inat_place_id == 97391
    assert len(codes) == len(set(codes)) == 53
    assert {"fr", "be", "no", "gb", "xk"} <= set(codes)  # « no » : une chaîne, pas un booléen
    assert not {"ru", "tr", "ge", "az", "kz"} & set(codes)  # rangés en Asie par iNaturalist
    assert {f"sp-00000{n}" for n in range(1, 6)} <= {s.id for s in base.species}


def test_text_requires_both_languages():
    with pytest.raises(ValidationError):
        Text(fr="Chêne", en=" ")


def test_unknown_key_is_refused_with_file_name(tmp_path):
    root = tmp_path / "base"
    shutil.copytree(FIXTURE, root)
    path = root / "data" / "species" / "arbres.yml"
    path.write_text(path.read_text() + "    colour: red\n")
    with pytest.raises(BaseError, match="species/arbres.yml"):
        load_base(root)


def test_habitat_milieu_must_be_in_vocabulary():
    with pytest.raises(ValidationError):
        Habitat(
            milieus=["jungle"],
            text=Text(fr="a", en="a"),
            sources=[{"title": "t", "url": "https://example.org"}],
        )


def test_toxicity_needs_a_source():
    with pytest.raises(ValidationError):
        Toxicity(
            parts=Text(fr="a", en="a"),
            targets=["dogs"],
            severity="toxic",
            text=Text(fr="a", en="a"),
            sources=[],
        )


def test_confusion_uses_with_alias():
    confusion = Confusion.model_validate({"with": "sp-000003", "criterion": {"fr": "a", "en": "a"}})
    assert confusion.with_ == "sp-000003"


def test_retired_files_ignore_comments_and_blank_lines():
    base = load_base(FIXTURE)
    assert base.retired_species == {"sp-000099"}
    assert base.retired_cards == {"card::sp-000099"}


def test_schema_file_is_up_to_date():
    on_disk = json.loads((ROOT / "schema" / "base.schema.json").read_text(encoding="utf-8"))
    assert on_disk == base_json_schema()


def _refs(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref":
                yield value
            else:
                yield from _refs(value)
    elif isinstance(node, list):
        for item in node:
            yield from _refs(item)


def test_every_schema_ref_resolves_against_the_root():
    schema = base_json_schema()
    refs = set(_refs(schema))
    assert refs
    for ref in refs:
        node = schema
        for part in ref.removeprefix("#/").split("/"):
            node = node[part]


def _copy(tmp_path):
    root = tmp_path / "base"
    shutil.copytree(FIXTURE, root)
    return root


@pytest.mark.parametrize(
    ("relative", "content"),
    [
        ("toxicity-reviews.yml", "[]\n"),
        ("species/arbres.yml", "- id: sp-000001\n"),
        ("levels.yml", "just a string\n"),
    ],
)
def test_non_mapping_root_is_a_base_error(tmp_path, relative, content):
    root = _copy(tmp_path)
    (root / "data" / relative).write_text(content)
    with pytest.raises(BaseError, match=f"{relative}: expected a mapping"):
        load_base(root)


def test_missing_required_key_reports_file_name(tmp_path):
    root = _copy(tmp_path)
    path = root / "data" / "species" / "arbres.yml"
    path.write_text(path.read_text().replace(', en: "Forests and hedges."', ""))
    with pytest.raises(BaseError, match="species/arbres.yml"):
        load_base(root)


def test_families_file_is_optional_and_loaded(tmp_path):
    assert load_base(FIXTURE).families == {}
    root = tmp_path / "base"
    shutil.copytree(FIXTURE, root)
    (root / "data" / "families.yml").write_text(
        "Fagaceae:\n  fr: Fagacées\n  en: beech family\n", encoding="utf-8"
    )
    families = load_base(root).families
    assert families["Fagaceae"].fr == "Fagacées" and families["Fagaceae"].en == "beech family"


@pytest.mark.parametrize(
    "content", ["Fagaceae:\n  fr: Fagacées\n", "Fagaceae:\n  fr: a\n  en: b\n  de: c\n", "[a]\n"]
)
def test_invalid_families_file_names_the_file(tmp_path, content):
    root = tmp_path / "base"
    shutil.copytree(FIXTURE, root)
    (root / "data" / "families.yml").write_text(content, encoding="utf-8")
    with pytest.raises(BaseError, match="families.yml"):
        load_base(root)


def test_real_families_cover_the_catalog_with_both_languages():
    import yaml

    base = load_base(ROOT)
    catalog = yaml.safe_load((ROOT / "data" / "catalog.yml").read_text(encoding="utf-8"))
    families = {t["family"] for t in catalog["taxa"].values() if t["family"]}
    assert families <= set(base.families)
    assert base.families["Oleaceae"].fr == "Oléacées"


def test_photos_accept_plain_ids_and_pinned_observation_photos():
    species = Species.model_validate(
        {"id": "sp-000001", "inat_taxon": 1, "photos": [5, {"observation": 7, "photo": 70}]}
    )
    assert species.photos == [5, ObservationPhoto(observation=7, photo=70)]
    with pytest.raises(ValidationError):
        Species.model_validate({"id": "sp-000001", "inat_taxon": 1, "photos": [{"observation": 7}]})


@pytest.mark.parametrize(
    ("extra", "field"),
    [
        ("    native_in: [fr, no]\n", "native_in"),
        ("    introduced_in: [fr, no]\n", "introduced_in"),
        ("    countries:\n      exclude: [no]\n", "countries.exclude"),
        ("    countries:\n      include: [fr, no]\n", "countries.include"),
    ],
)
def test_unquoted_no_in_a_country_list_is_explained(tmp_path, extra, field):
    root = tmp_path / "base"
    shutil.copytree(FIXTURE, root)
    path = root / "data" / "species" / "arbres.yml"
    path.write_text(path.read_text() + extra)
    with pytest.raises(BaseError) as error:
        load_base(root)
    message = str(error.value)
    assert message.startswith("species/arbres.yml: fiche sp-000001")
    assert field in message
    assert 'mettre les codes pays entre guillemets ("no" = Norvège)' in message


def test_quoted_no_is_a_valid_country_code(tmp_path):
    root = tmp_path / "base"
    shutil.copytree(FIXTURE, root)
    path = root / "data" / "species" / "arbres.yml"
    path.write_text(path.read_text() + '    native_in: ["no"]\n')
    assert load_base(root).species_by_id()["sp-000001"].native_in == ["no"]
