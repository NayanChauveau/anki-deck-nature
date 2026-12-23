import json
import shutil
from datetime import date
from pathlib import Path

import pytest
from support import with_reachable_sources

from nature import cli
from nature.base.load import load_base
from nature.deck.cards import Card
from nature.fetch import fetch_catalog, save_catalog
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


def test_build_refuses_an_invalid_base(root, capsys):
    (root / "data" / "retired-species.txt").write_text("sp-000001\n", encoding="utf-8")
    assert run("build", "--root", root) == 1
    assert not (root / "dist").exists()


def test_review_writes_the_page_and_lists_pending(root, capsys):
    assert run("review", "--root", root) == 0
    assert (root / "build" / "review" / "toxicity.html").is_file()
    assert "en attente" in capsys.readouterr().out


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


def test_release_check_blocking_problem_exits_1(root, monkeypatch):
    base = with_reachable_sources(load_base(root), OK_URL)
    monkeypatch.setattr(cli, "load_base", lambda _root: base)
    real = release_check

    def broken(base, catalog, transport):
        first = next(iter(catalog.taxa.values()))
        first.name = "Renamed taxon"
        return real(base, catalog, transport)

    monkeypatch.setattr(cli, "release_check", broken)
    assert run("release-check", "--root", root) == 1


def test_propose_writes_a_csv(root, monkeypatch):
    monkeypatch.setattr(cli, "propose", lambda *a: [])
    assert run("propose", "--group", "arbres", "--root", root) == 0
    assert (root / "build" / "proposals" / "europe-arbres.csv").is_file()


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


def test_commands_work_on_the_real_empty_base(tmp_path):
    assert run("validate", "--root", ROOT) == 0
