import dataclasses
import json
import shutil
import sqlite3
import subprocess
import zipfile
from datetime import date
from pathlib import Path

import pytest
from support import with_reachable_sources
from test_build import make_base
from test_cards import make, sp, taxon

from nature import cli
from nature.base.load import load_base
from nature.base.models import CountryOverrides, Habitat, Presence, Source, Text
from nature.deck.cards import Card, generate
from nature.fetch import fetch_catalog, load_catalog, save_catalog
from nature.release_check import release_check
from nature.sources.http import NetworkError, RecordedTransport

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures"
HTTP = FIXTURES / "http"
OK_URL = "https://www.inaturalist.org/"


@pytest.fixture
def root(tmp_path) -> Path:
    shutil.copytree(FIXTURES / "base" / "data", tmp_path / "data")
    shutil.copytree(ROOT / "templates", tmp_path / "templates")
    base = load_base(tmp_path)
    catalog = fetch_catalog(base, RecordedTransport(HTTP), date(2026, 12, 23))
    save_catalog(catalog, tmp_path / "data" / "catalog.yml")
    return tmp_path


@pytest.fixture(autouse=True)
def recorded(monkeypatch):
    monkeypatch.setattr(cli, "TRANSPORT_FACTORY", lambda: RecordedTransport(HTTP))


def run(*argv) -> int:
    return cli.main([*map(str, argv)])


def test_validate_passes_on_a_valid_base(root, capsys):
    assert run("validate", "--root", root) == 0
    assert "fr :" in capsys.readouterr().out


def test_validate_fails_when_a_retired_id_is_reused(root, capsys):
    (root / "data" / "retired-species.txt").write_text("sp-000001\n", encoding="utf-8")
    assert run("validate", "--root", root) == 1
    assert "sp-000001" in capsys.readouterr().err


def _card(card_id: str) -> Card:
    return Card(card_id, "identify", 1, "europe", "arbres", "p", (), "a", (), (), (), ())


def test_validate_fails_on_a_retired_card(root, monkeypatch, capsys):
    (root / "data" / "retired-cards.txt").write_text("card::sp-000099\n", encoding="utf-8")
    monkeypatch.setattr(cli, "generate", lambda base, catalog, lang: [_card("card::sp-000099")])
    assert run("validate", "--root", root) == 1
    assert "carte retirée" in capsys.readouterr().err


def test_validate_fails_on_duplicate_cards(root, monkeypatch, capsys):
    cards = [_card("card::sp-000001"), _card("card::sp-000001")]
    monkeypatch.setattr(cli, "generate", lambda base, catalog, lang: cards)
    assert run("validate", "--root", root) == 1
    assert "en double" in capsys.readouterr().err


def test_new_id_counts_retired_ids(root, capsys):
    (root / "data" / "retired-species.txt").write_text("sp-000099\n", encoding="utf-8")
    assert run("new-id", "--root", root) == 0
    assert capsys.readouterr().out.strip() == "sp-000100"


def test_new_id_follows_the_largest_existing_id(root, capsys):
    (root / "data" / "retired-species.txt").write_text("", encoding="utf-8")
    ids = [s.id for s in load_base(root).species]
    assert run("new-id", "--root", root) == 0
    assert capsys.readouterr().out.strip() == f"sp-{int(max(ids)[3:]) + 1:06d}"


def test_build_writes_each_output_in_its_own_folder(root):
    assert run("build", "--root", root) == 0
    for lang in ("fr", "en"):
        assert (root / "dist" / f"nature-{lang}.apkg").is_file()
        assert (root / "dist" / "engrami" / lang / "deck.json").is_file()
        assert (root / "build" / "preview" / lang / "index.html").is_file()
    assert not list((root / "dist" / "engrami").glob("*.apkg"))
    json.loads((root / "dist" / "engrami" / "fr" / "deck.json").read_text(encoding="utf-8"))


def _cite_the_pending_flower(root: Path) -> None:
    """sp-000001, reviewed, names sp-000002 (toxicity awaiting review) as a lookalike."""
    path = root / "data" / "species" / "arbres.yml"
    text = path.read_text(encoding="utf-8")
    text = text.replace("  - id: sp-000001\n", "  - id: sp-000001\n    status: reviewed\n", 1)
    path.write_text(
        text.replace(
            "    confusions:\n",
            "    confusions:\n"
            "      - with: sp-000002\n"
            '        criterion: { fr: "Feuilles lobées.", en: "Lobed leaves." }\n',
            1,
        ),
        encoding="utf-8",
    )


def test_build_lists_the_species_held_back_by_a_dangerous_lookalike(root, capsys):
    _cite_the_pending_flower(root)
    assert run("build", "--root", root) == 0
    out = capsys.readouterr().out
    assert "1 espèce retenue : un sosie dangereux n'est pas encore dans le deck" in out
    assert "sp-000001 (Quercus robur) attend sp-000002 (" in out
    cards = json.loads((root / "dist" / "engrami" / "fr" / "deck.json").read_text("utf-8"))
    assert "sp-000001" not in json.dumps(cards)


def test_validate_says_when_no_species_is_held_back(root, capsys):
    assert run("validate", "--root", root) == 0
    assert "0 espèce retenue" in capsys.readouterr().out


def test_build_refuses_an_invalid_base(root, capsys):
    (root / "data" / "retired-species.txt").write_text("sp-000001\n", encoding="utf-8")
    assert run("build", "--root", root) == 1
    assert not (root / "dist").exists()


def test_review_writes_the_page_and_lists_pending(root, capsys):
    assert run("review", "--root", root) == 0
    assert (root / "build" / "review" / "toxicity.html").is_file()
    assert "en attente" in capsys.readouterr().out


@pytest.fixture(autouse=True)
def terminal(monkeypatch):
    """Par défaut, l'entrée est un terminal : approve-toxicity l'exige."""
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True, raising=False)


def test_approve_toxicity_refuses_outside_a_terminal(root, monkeypatch, capsys):
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False, raising=False)
    base = load_base(root)
    target = next(s for s in base.species if s.toxicity and s.id not in base.toxicity_reviews)
    from nature.base.review import toxicity_hash

    digest = toxicity_hash(target.toxicity)[:12]
    code = run("approve-toxicity", target.id, "--hash", digest, "--by", "Nayan", "--root", root)
    assert code == 1
    err = capsys.readouterr().err
    assert err.startswith("Erreur : ") and "Nayan" in err and "terminal" in err
    assert target.id not in load_base(root).toxicity_reviews


@pytest.mark.parametrize("missing", ["--hash", "--by"])
def test_approve_toxicity_requires_hash_and_by(root, missing):
    args = {"--hash": "abcdef123456", "--by": "Nayan"}
    del args[missing]
    with pytest.raises(SystemExit) as exit_:
        run(
            "approve-toxicity", "sp-000002", *(x for kv in args.items() for x in kv), "--root", root
        )
    assert exit_.value.code == 2


def test_approve_toxicity_with_a_wrong_hash_is_an_error(root, capsys):
    code = run("approve-toxicity", "sp-000002", "--hash", "0" * 12, "--by", "Nayan", "--root", root)
    assert code == 1
    assert capsys.readouterr().err.startswith("Erreur : ")


def test_approve_toxicity_records_the_review(root):
    base = load_base(root)
    target = next(s for s in base.species if s.toxicity and s.id not in base.toxicity_reviews)
    from nature.base.review import toxicity_hash

    digest = toxicity_hash(target.toxicity)[:12]
    assert (
        run("approve-toxicity", target.id, "--hash", digest, "--by", "Nayan", "--root", root) == 0
    )
    assert target.id in load_base(root).toxicity_reviews


def test_release_check_with_recorded_transport(root, monkeypatch):
    base = with_reachable_sources(load_base(root), OK_URL)
    monkeypatch.setattr(cli, "load_base", lambda _root: base)
    assert run("release-check", "--root", root) == 0
    assert (root / "build" / "release" / "release-report.md").is_file()


def test_release_check_prints_progress_lines_to_stderr(root, monkeypatch, capsys):
    base = with_reachable_sources(load_base(root), OK_URL)
    monkeypatch.setattr(cli, "load_base", lambda _root: base)
    assert run("release-check", "--root", root) == 0
    err = capsys.readouterr().err
    assert "taxons " in err and "photos " in err and "sources " in err


def test_release_check_blocking_problem_exits_1(root, monkeypatch):
    base = with_reachable_sources(load_base(root), OK_URL)
    monkeypatch.setattr(cli, "load_base", lambda _root: base)
    real = release_check

    def broken(base, catalog, transport, progress):
        first = next(iter(catalog.taxa.values()))
        first.name = "Renamed taxon"
        return real(base, catalog, transport, progress)

    monkeypatch.setattr(cli, "release_check", broken)
    assert run("release-check", "--root", root) == 1


def test_propose_passes_region_group_and_limit(root, monkeypatch):
    seen = {}

    def fake(base, transport, region_id, group_id, limit, include_complexes=False):
        seen.update(region=region_id, group=group_id, limit=limit, complexes=include_complexes)
        return []

    monkeypatch.setattr(cli, "propose", fake)
    assert run("propose", "--group", "arbres", "--limit", "7", "--root", root) == 0
    assert seen == {"region": "europe", "group": "arbres", "limit": 7, "complexes": False}
    assert (root / "build" / "proposals" / "europe-arbres.csv").is_file()
    assert run("propose", "--group", "arbres", "--include-complexes", "--root", root) == 0
    assert seen["complexes"] is True


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--region", "mars", "--group", "arbres"], "Erreur : région inconnue : mars"),
        (["--group", "licornes"], "Erreur : groupe inconnu : licornes"),
    ],
)
def test_propose_unknown_ids_give_a_clear_error(root, capsys, args, message):
    assert run("propose", *args, "--root", root) == 1
    err = capsys.readouterr().err
    assert message in err and "Traceback" not in err


def test_network_errors_become_a_message(root, monkeypatch, capsys):
    def failing():
        raise NetworkError("hors ligne")

    monkeypatch.setattr(cli, "TRANSPORT_FACTORY", failing)
    assert run("fetch", "--root", root) == 1
    assert capsys.readouterr().err == "Erreur : hors ligne\n"


def test_fetch_writes_the_catalog(root):
    (root / "data" / "catalog.yml").unlink()
    assert run("fetch", "--root", root) == 0
    assert (root / "data" / "catalog.yml").is_file()


def test_commands_work_on_the_real_empty_base():
    assert run("validate", "--root", ROOT) == 0


@pytest.mark.parametrize("command", ["validate", "build", "release-check"])
def test_missing_catalog_is_an_error_when_the_base_has_species(root, capsys, command):
    (root / "data" / "catalog.yml").unlink()
    assert run(command, "--root", root) == 1
    assert "Erreur : data/catalog.yml absent : lancer `make fetch`" in capsys.readouterr().err


def test_approve_toxicity_rejects_a_blank_reviewer(root, capsys):
    code = run("approve-toxicity", "sp-000002", "--hash", "a" * 12, "--by", "  ", "--root", root)
    assert code == 1 and "--by" in capsys.readouterr().err


def test_build_with_real_cards(tmp_path, monkeypatch):
    base, catalog = make_base()
    habitat = Habitat(
        milieus=["broadleaf-forest"],
        text=Text(fr="Forêts.", en="Forests."),
        sources=[Source(title="Ex", url=OK_URL)],
    )
    species = [s.model_copy(update={"habitat": habitat}) for s in base.species]
    base = base.model_copy(update={"species": species})
    shutil.copytree(ROOT / "templates", tmp_path / "templates")
    (tmp_path / "data").mkdir()
    save_catalog(catalog, tmp_path / "data" / "catalog.yml")
    monkeypatch.setattr(cli, "load_base", lambda _root: base)
    assert run("build", "--root", tmp_path) == 0
    deck = (tmp_path / "dist" / "engrami" / "fr" / "deck.json").read_text(encoding="utf-8")
    assert "Nom1" in deck and "Nom2" in deck
    with zipfile.ZipFile(tmp_path / "dist" / "nature-fr.apkg") as z:
        collection = z.read("collection.anki2")
    db = tmp_path / "c.sqlite"
    db.write_bytes(collection)
    with sqlite3.connect(db) as conn:
        notes = " ".join(r[0] for r in conn.execute("select flds from notes"))
    assert "Nom1" in notes and "Nom2" in notes
    assert (tmp_path / "build" / "preview" / "fr" / "index.html").is_file()


class Steps:
    """Remplace subprocess.run : échoue à l'étape donnée et note les commandes lancées."""

    def __init__(self, failing: str | None = None):
        self.failing, self.ran = failing, []

    def __call__(self, command, **kwargs):
        name = next(n for n in ("pytest", "format", "check") if n in command)
        self.ran.append(name)
        return subprocess.CompletedProcess(command, 1 if name == self.failing else 0)


@pytest.mark.parametrize(
    ("failing", "ran"),
    [
        ("check", ["check"]),
        ("format", ["check", "format"]),
        ("pytest", ["check", "format", "pytest"]),
    ],
)
def test_check_stops_at_the_first_failing_step(root, monkeypatch, failing, ran):
    steps = Steps(failing)
    monkeypatch.setattr(cli.subprocess, "run", steps)
    assert run("check", "--root", root) == 1
    assert steps.ran == ran


def test_check_runs_validate_last_and_returns_its_code(root, monkeypatch):
    monkeypatch.setattr(cli.subprocess, "run", Steps())
    assert run("check", "--root", root) == 0
    (root / "data" / "retired-species.txt").write_text("sp-000001\n", encoding="utf-8")
    assert run("check", "--root", root) == 1


def test_cards_with_a_forbidden_word_are_reported_with_the_names_hint():
    base, cat = make(
        [sp(1)], {"sp-000001": taxon(1, names={"fr": "Grenouille", "en": "Edible Frog"})}
    )
    cards = {lang: generate(base, cat, lang) for lang in ("fr", "en")}
    issues = cli._card_issues(cards, base)
    assert any("edible" in i and "identify::sp-000001" in i and "names" in i for i in issues)
    assert all(i.startswith("en:") for i in issues)

    base, cat = make([sp(1)], {"sp-000001": taxon(1, names={"fr": "Plante sans danger"})})
    cards = {"fr": generate(base, cat, "fr")}
    assert any("sans danger" in i for i in cli._card_issues(cards, base))


def test_forbidden_word_in_a_card_credit_is_reported():
    base, cat = make([sp(1)], {"sp-000001": taxon(1)})
    cards = {"en": generate(base, cat, "en")}
    cards["en"][0] = dataclasses.replace(cards["en"][0], credits=("(c) Jo, safe to eat",))
    issues = cli._card_issues(cards, base)
    assert any("safe to eat" in i and cards["en"][0].id in i for i in issues)


def test_recountry_reapplies_the_overrides_offline(root, monkeypatch, capsys):
    catalog_path = root / "data" / "catalog.yml"
    before = load_catalog(catalog_path)
    sp_id = next(i for i, t in before.taxa.items() if "fr" in t.countries)
    base = load_base(root)
    species = [
        s.model_copy(update={"countries": CountryOverrides(exclude=["fr"], include=["be"])})
        if s.id == sp_id
        else s
        for s in base.species
    ]
    monkeypatch.setattr(
        cli, "load_base", lambda _root: base.model_copy(update={"species": species})
    )
    monkeypatch.setattr(cli, "TRANSPORT_FACTORY", lambda: pytest.fail("no network"))
    assert run("recountry", "--root", root) == 0
    after = load_catalog(catalog_path)
    countries = after.taxa[sp_id].countries
    assert "fr" not in countries and "be" in countries
    if "be" not in before.taxa[sp_id].countries:
        assert countries["be"] == Presence(observations=0, introduced=False)
    else:
        assert countries["be"] == before.taxa[sp_id].countries["be"]
    assert after.fetched_on == before.fetched_on
    assert not (root / "data" / "catalog.tmp").exists()
    assert all(after.taxa[i] == before.taxa[i] for i in before.taxa if i != sp_id)
    assert "1 espèce" in capsys.readouterr().out
    assert run("recountry", "--root", root) == 0  # idempotent
    assert load_catalog(catalog_path) == after
