import json
import shutil
from pathlib import Path

import pytest
from pydantic import ValidationError

from nature.base.load import BaseError, load_base
from nature.base.models import Confusion, Habitat, Text, Toxicity, base_json_schema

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
    assert base.regions[0].countries == []
    assert base.species == []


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
