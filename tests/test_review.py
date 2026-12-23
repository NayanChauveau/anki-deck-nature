import shutil
from datetime import date
from pathlib import Path

import pytest
import yaml

from nature.base.load import load_base
from nature.base.models import Catalog, Photo, Source, Species, Taxon, Toxicity
from nature.base.review import (
    _source,
    approve_toxicity,
    toxicity_hash,
    toxicity_state,
    write_review_page,
)

FIXTURE = Path(__file__).parent / "fixtures" / "base"


def copy_root(tmp_path: Path) -> Path:
    root = tmp_path / "root"
    shutil.copytree(FIXTURE, root)
    return root


def tox_data(**kw) -> dict:
    data = {
        "parts": {"fr": "Baies <script>", "en": "Berries"},
        "targets": ["humans", "dogs"],
        "severity": "very-toxic",
        "text": {"fr": "Dangereux & mortel.", "en": "Dangerous."},
        "sources": [
            {"title": "Web <i>", "url": "https://example.org/a?x=1&y=2"},
        ],
    }
    return Toxicity(**{**data, **kw}).model_dump(mode="json")


def add_toxicity(root: Path, species_id: str, **kw) -> None:
    path = root / "data" / "species" / "arbres.yml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    for sp in raw["species"]:
        if sp["id"] == species_id:
            sp["toxicity"] = tox_data(**kw)
    path.write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8")


def catalog_for(base) -> Catalog:
    taxa = {
        s.id: Taxon(
            inat_id=s.inat_taxon,
            name=f"Latinus {s.id}",
            rank="species",
            family="F",
            family_names={},
            order="O",
            names={"fr": f"Nom {s.id}", "en": f"Name {s.id}"},
            photos=[Photo(id=77, ext="jpg", license="cc0", attribution="x")],
            wikidata=None,
            gbif=None,
            taxref=None,
            europe_observations=1,
            countries={},
        )
        for s in base.species
    }
    return Catalog(fetched_on=date(2026, 1, 1), taxa=taxa)


def pref(base, species_id: str) -> str:
    return toxicity_hash(base.species_by_id()[species_id].toxicity)[:12]


def approve(root, species_id, on=date(2026, 12, 23), expected=None):
    expected = expected or pref(load_base(root), species_id)
    approve_toxicity(root, species_id, "Nayan", on, expected)


def pending_ids(base) -> list[str]:
    return [s.id for s in base.species if toxicity_state(base, s) == "pending"]


def test_page_lists_exactly_pending_deck_species(tmp_path):
    root = copy_root(tmp_path)
    add_toxicity(root, "sp-000001")
    base = load_base(root)
    out = write_review_page(base, catalog_for(base), tmp_path / "toxicity.html")
    html = out.read_text(encoding="utf-8")
    assert out == tmp_path / "toxicity.html"
    assert (
        f"uv run nature approve-toxicity sp-000001 --hash {pref(base, 'sp-000001')} --by Nayan"
        in html
    )
    for sp in base.species:
        pending = toxicity_state(base, sp) == "pending"
        assert (f"approve-toxicity {sp.id} " in html) is pending
    assert "très toxique" in html and "humains" in html and "chiens" in html
    assert "Dangereux &amp; mortel." in html and "Dangerous." in html
    assert "Latinus sp-000001" in html and "Nom sp-000001" in html
    assert "inaturalist-open-data" in html and "/77/" in html


def test_page_escapes_and_restricts_links(tmp_path):
    root = copy_root(tmp_path)
    add_toxicity(root, "sp-000001")
    base = load_base(root)
    html = write_review_page(base, None, tmp_path / "t.html").read_text(encoding="utf-8")
    assert "<script>" not in html and "Baies &lt;script&gt;" in html
    assert '<a href="https://example.org/a?x=1&amp;y=2"' in html
    assert "Web &lt;i&gt;" in html
    assert "<img" not in html


def test_non_web_source_is_plain_text():
    odd = Source.model_construct(title="Odd <x>", url="javascript:alert(1)")
    assert _source(odd) == "Odd &lt;x&gt; (javascript:alert(1))"


def test_page_without_pending_says_so_and_skips_references(tmp_path):
    root = copy_root(tmp_path)
    add_toxicity(root, "sp-000001")
    for sp_id in ("sp-000001", "sp-000002"):
        approve(root, sp_id)
    base = load_base(root)
    reference = Species(id="sp-000099", inat_taxon=99, role="reference")
    base = base.model_copy(update={"species": [*base.species, reference]})
    html = write_review_page(base, None, tmp_path / "t.html").read_text(encoding="utf-8")
    assert "approve-toxicity" not in html and "Aucune toxicité en attente" in html
    assert "sp-000099" not in html


def test_page_lists_draft_deck_species_but_not_references(tmp_path):
    root = copy_root(tmp_path)
    add_toxicity(root, "sp-000001")
    base = load_base(root)
    ref = Species(id="sp-000098", inat_taxon=98, role="reference", toxicity=Toxicity(**tox_data()))
    base = base.model_copy(update={"species": [*base.species, ref]})
    html = write_review_page(base, None, tmp_path / "t.html").read_text(encoding="utf-8")
    assert "sp-000001" in html and "sp-000098" not in html


def test_approve_then_state_is_approved_and_idempotent(tmp_path):
    root = copy_root(tmp_path)
    add_toxicity(root, "sp-000001")
    add_toxicity(root, "sp-000002", severity="deadly")
    approve(root, "sp-000002")
    approve(root, "sp-000001", date(2026, 12, 24))
    approve(root, "sp-000001", date(2026, 12, 25))
    base = load_base(root)
    by_id = base.species_by_id()
    assert toxicity_state(base, by_id["sp-000001"]) == "approved"
    assert toxicity_state(base, by_id["sp-000002"]) == "approved"
    assert base.toxicity_reviews["sp-000001"].on == date(2026, 12, 25)
    assert base.toxicity_reviews["sp-000001"].hash == toxicity_hash(by_id["sp-000001"].toxicity)
    text = (root / "data" / "toxicity-reviews.yml").read_text(encoding="utf-8")
    assert text.count("sp-000001:") == 1
    assert text.index("sp-000001:") < text.index("sp-000002:")
    assert "2026-12-25" in text
    assert not list((root / "data").glob("*.tmp"))


def test_approve_refuses_species_without_toxicity_and_unknown_id(tmp_path):
    root = copy_root(tmp_path)
    before = (root / "data" / "toxicity-reviews.yml").read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="sp-000001"):
        approve(root, "sp-000001", expected="a" * 12)
    with pytest.raises(ValueError, match="sp-424242"):
        approve(root, "sp-424242", expected="a" * 12)
    assert (root / "data" / "toxicity-reviews.yml").read_text(encoding="utf-8") == before


def test_approve_refuses_changed_or_short_hash_and_writes_nothing(tmp_path):
    root = copy_root(tmp_path)
    add_toxicity(root, "sp-000001")
    shown = pref(load_base(root), "sp-000001")
    add_toxicity(root, "sp-000001", severity="deadly")  # edited after the page was generated
    path = root / "data" / "toxicity-reviews.yml"
    before = path.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="make review"):
        approve(root, "sp-000001", expected=shown)
    current = pref(load_base(root), "sp-000001")
    with pytest.raises(ValueError, match="make review"):
        approve(root, "sp-000001", expected=current[:11])
    assert path.read_text(encoding="utf-8") == before
    approve(root, "sp-000001", expected=current)
    assert "sp-000001" in path.read_text(encoding="utf-8")
