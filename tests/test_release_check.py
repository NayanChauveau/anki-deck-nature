import io
import json
import urllib.error
from datetime import date
from pathlib import Path

import pytest
from support import with_reachable_sources

from nature.base.load import load_base
from nature.base.models import Base, Catalog, CountryOverrides, Habitat, Presence, Source
from nature.fetch import COMMON_THRESHOLD, fetch_catalog
from nature.release_check import BLOCKING, WARNING, Problem, Report, release_check, write_report
from nature.sources.http import MissingFixture, NetworkError, RecordedTransport

HTTP = Path(__file__).parent / "fixtures" / "http"
FIXTURE_BASE = Path(__file__).parent / "fixtures" / "base"
ROBUR = "sp-000001"
OK_URL = "https://www.inaturalist.org/"


class StubTransport:
    """Un monde cohérent minimal : un taxon, deux photos, un pays, une source."""

    def __init__(self, **taxon_kw):
        photo = {
            "id": 7,
            "url": "https://x/7/square.jpg",
            "license_code": "cc0",
            "attribution": "a",
        }
        self.taxon = {
            "id": 1,
            "name": "Genus species",
            "rank": "species",
            "is_active": True,
            "taxon_photos": [{"photo": photo}],
            "preferred_common_name": "Commun",
            **taxon_kw,
        }
        self.counts = {(6753, False): {1: COMMON_THRESHOLD + 5}}
        self.totals: dict[int, int] = {}
        self.statuses: dict[str, int] = {}
        self.get_statuses: dict[str, int] = {}
        self.heads: list[str] = []
        self.observations: dict[int, dict] = {}  # id -> raw observation, as iNaturalist shows now
        self.observation_error: NetworkError | None = None
        self.observation_calls: list[str] = []

    def get_json(self, url, params=None, headers=None, retries=None):
        if url.endswith("/v1/observations") and params["per_page"] == 0:  # country effort
            return {"total_results": self.totals.get(params["place_id"], 1_000_000)}
        if url.endswith("/v1/observations"):  # photos of a taxon: none here
            return {"results": []}
        if "/observations/" in url and "species_counts" not in url:
            if self.observation_error:
                raise self.observation_error
            self.observation_calls.append(url)
            ids = [int(i) for i in url.rsplit("/", 1)[-1].split(",")]
            return {"results": [self.observations[i] for i in ids if i in self.observations]}
        if "/taxa/" in url:
            return {"results": [self.taxon]}
        if "species_counts" in url:
            rows = self.counts.get((params["place_id"], params.get("introduced") == "true"), {})
            return {"results": [{"taxon": {"id": i}, "count": n} for i, n in rows.items()]}
        if "qlever" in url:
            return {"results": {"bindings": []}}
        raise AssertionError(f"unexpected call {url}")

    def head(self, url):
        self.heads.append(url)
        return self.statuses.get(url, 200)

    def get_status(self, url):
        return self.get_statuses.get(url, 200)


def one_species_base() -> Base:
    base = with_reachable_sources(load_base(FIXTURE_BASE), OK_URL)
    robur = base.species_by_id()[ROBUR].model_copy(update={"inat_taxon": 1, "toxicity": None})
    return base.model_copy(update={"species": [robur]})


def stub_catalog(stub: StubTransport, base: Base) -> Catalog:
    return fetch_catalog(base, stub, date(2026, 12, 23))


def run(stub: StubTransport, base: Base | None = None, mutate=None) -> Report:
    base = base or one_species_base()
    catalog = stub_catalog(StubTransport(), base)
    if mutate:
        mutate(catalog)
    return release_check(base, catalog, stub)


def kinds(report: Report) -> list[str]:
    return [p.kind for p in report.problems]


def test_kinds_are_split_between_blocking_and_warning():
    assert BLOCKING.isdisjoint(WARNING)
    assert "countries-changed" in WARNING and "photo-offline" in BLOCKING


def test_recorded_responses_give_a_clean_report():
    base = with_reachable_sources(load_base(FIXTURE_BASE), OK_URL)
    transport = RecordedTransport(HTTP)
    catalog = fetch_catalog(base, transport, date(2026, 12, 23))
    report = release_check(base, catalog, transport)
    assert report.problems == ()
    assert report.checked["species"] == 3 and report.checked["photos"] >= 3


def test_conforming_stub_world_has_no_problem():
    report = run(StubTransport())
    assert report.problems == ()
    assert report.checked == {"species": 1, "photos": 1, "sources": 1}


def test_progress_reports_taxons_photos_and_sources():
    lines: list[str] = []
    base = one_species_base()
    catalog = stub_catalog(StubTransport(), base)
    release_check(base, catalog, StubTransport(), lines.append)
    assert lines == ["taxons 1/1…", "photos 1/1…", "sources 1/1…"]


def test_progress_is_printed_for_a_failed_taxa_batch_too():
    class Down(StubTransport):
        def get_json(self, url, params=None, headers=None, retries=None):
            if "/taxa/" in url:
                raise NetworkError("taxa : down")
            return super().get_json(url, params, headers, retries)

    lines: list[str] = []
    base = one_species_base()
    catalog = stub_catalog(StubTransport(), base)
    release_check(base, catalog, Down(), lines.append)
    assert lines == ["taxons 1/1…", "photos 0/1…", "sources 1/1…"]


def test_sources_progress_comes_after_each_check_even_a_failed_one():
    events: list[str] = []

    class Flaky(StubTransport):
        def head(self, url):
            if url == OK_URL:
                events.append("check")
                raise NetworkError("source down")
            return super().head(url)

    base = one_species_base()
    catalog = stub_catalog(StubTransport(), base)
    release_check(base, catalog, Flaky(), lambda line: events.append(line))
    sources = [i for i, e in enumerate(events) if e.startswith("sources")]
    assert sources and events[sources[0] - 1] == "check"


def test_inactive_taxon_is_blocking():
    report = run(StubTransport(is_active=False, current_synonymous_taxon_ids=[99]))
    assert kinds(report) == ["taxon-inactive"]
    assert "99" in report.problems[0].detail and report.blocking() == list(report.problems)


def test_taxon_with_synonyms_is_inactive_too():
    assert kinds(run(StubTransport(current_synonymous_taxon_ids=[5]))) == ["taxon-inactive"]


def test_renamed_taxon_and_changed_rank():
    report = run(StubTransport(name="Genus other", rank="subspecies"))
    assert sorted(kinds(report)) == ["taxon-rank", "taxon-renamed"]
    detail = {p.kind: p.detail for p in report.problems}
    assert detail["taxon-renamed"] == "Genus species → Genus other"
    assert detail["taxon-rank"] == "species → subspecies"


def test_photo_gone_from_the_taxon_photos():
    stub = StubTransport()
    stub.taxon["taxon_photos"] = []
    assert kinds(run(stub, mutate=None, base=None)) == ["photo-missing"]


def test_photo_license_no_longer_allowed():
    stub = StubTransport()
    stub.taxon["taxon_photos"][0]["photo"]["license_code"] = "cc-by-nc"
    report = run(stub)
    assert kinds(report) == ["photo-license"] and "cc-by-nc" in report.problems[0].detail


def test_photo_offline_when_head_is_not_200():
    stub = StubTransport()
    stub.statuses["https://inaturalist-open-data.s3.amazonaws.com/photos/7/medium.jpg"] = 404
    report = run(stub)
    assert kinds(report) == ["photo-offline"] and "404" in report.problems[0].detail


def test_extra_country_is_a_non_blocking_warning():
    stub = StubTransport()
    stub.counts[(7008, False)] = {1: COMMON_THRESHOLD}
    report = run(stub)
    assert kinds(report) == ["countries-changed"]
    assert report.problems[0].detail == "+be" and report.blocking() == []


def test_country_overrides_are_applied_to_the_recomputed_list():
    stub = StubTransport()
    stub.counts[(7008, False)] = {1: COMMON_THRESHOLD + 10}
    base = one_species_base()
    species = base.species[0].model_copy(update={"countries": CountryOverrides(exclude=["be"])})
    base = base.model_copy(update={"species": [species]})
    assert kinds(run(stub, base=base)) == []
    stub.counts[(7008, False)] = {}
    included = CountryOverrides(include=["be"])
    species = species.model_copy(update={"countries": included})
    base = base.model_copy(update={"species": [species]})
    assert kinds(run(stub, base=base)) == []


def test_country_rule_is_the_same_as_fetch_effort_normalised():
    stub = StubTransport()
    stub.counts[(7008, False)] = {1: COMMON_THRESHOLD + 10}
    stub.totals = {7008: 100_000_000}  # heavy effort: a tiny share of the country's observations
    assert kinds(run(stub)) == []
    stub.totals = {}  # same effort as France: Belgium is common again
    assert kinds(run(stub)) == ["countries-changed"]


def test_countries_detail_lists_gained_and_lost_sorted():
    stub = StubTransport()
    stub.counts[(7008, False)] = {1: COMMON_THRESHOLD}

    def lose_france(catalog):
        taxon = catalog.taxa[ROBUR]
        countries = {"zz": Presence(observations=30, introduced=False)}
        catalog.taxa[ROBUR] = taxon.model_copy(update={"countries": countries})

    report = run(stub, mutate=lose_france)
    assert report.problems[0].detail == "+be +fr -zz"


def test_french_name_differing_from_taxref_is_a_warning_only_when_taxref_answers():
    class Taxref(StubTransport):
        def get_json(self, url, params=None, headers=None, retries=None):
            if "taxref" in url:
                return self.taxref_answer
            return super().get_json(url, params, headers, retries)

    stub = Taxref()
    stub.taxref_answer = {"frenchVernacularName": "Chêne"}

    def with_taxref(catalog):
        taxon = catalog.taxa[ROBUR]
        catalog.taxa[ROBUR] = taxon.model_copy(update={"taxref": 42})

    report = run(stub, mutate=with_taxref)
    assert kinds(report) == ["french-name-differs"] and report.blocking() == []
    stub.taxref_answer = {}
    assert run(stub, mutate=with_taxref).problems == ()


def test_each_source_is_checked_once_and_offline_is_blocking():
    base = one_species_base()
    species = base.species[0]
    habitat: Habitat = species.habitat
    shared = [Source(title="a", url="https://down.example/a")]
    twin = species.model_copy(
        update={"id": "sp-000009", "habitat": habitat.model_copy(update={"sources": shared})}
    )
    first = species.model_copy(update={"habitat": habitat.model_copy(update={"sources": shared})})
    base = base.model_copy(update={"species": [first, twin]})
    stub = StubTransport()
    stub.statuses["https://down.example/a"] = 500
    catalog = stub_catalog(StubTransport(), base.model_copy(update={"species": [first]}))
    catalog = catalog.model_copy(
        update={"taxa": {**catalog.taxa, "sp-000009": catalog.taxa[ROBUR]}}
    )
    report = release_check(base, catalog, stub)
    assert stub.heads.count("https://down.example/a") == 1
    offline = [p for p in report.problems if p.kind == "source-offline"]
    assert len(offline) == 1 and "500" in offline[0].detail


@pytest.mark.parametrize("refused", [403, 404, 405])
def test_head_refused_falls_back_to_get(refused):
    stub = StubTransport()
    stub.statuses[OK_URL] = refused
    assert run(stub).problems == ()
    stub.get_statuses[OK_URL] = 404
    assert kinds(run(stub)) == ["source-offline"]


def test_unreachable_source_is_a_warning():
    stub = StubTransport()
    stub.statuses[OK_URL] = 0
    report = run(stub)
    assert kinds(report) == ["source-unreachable"]
    assert not any(p.kind not in WARNING for p in report.problems)


def test_markdown_lists_blocking_first_then_warnings_then_counters(tmp_path):
    report = Report(
        problems=(
            Problem("sp-000001", "countries-changed", "+be"),
            Problem("sp-000002", "photo-offline", "https://x → 404"),
        ),
        checked={"species": 2, "photos": 3, "sources": 1},
    )
    json_path, md_path = write_report(report, tmp_path / "build")
    assert json_path.name == "release-report.json" and md_path.name == "release-report.md"
    md = md_path.read_text(encoding="utf-8")
    assert md.startswith("# Problèmes bloquants")
    assert md.index("photo-offline") < md.index("# Avertissements") < md.index("countries-changed")
    assert md.index("countries-changed") < md.index("# Compteurs")
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["checked"] == {"species": 2, "photos": 3, "sources": 1}
    assert {p["kind"] for p in data["problems"]} == {"countries-changed", "photo-offline"}


def test_missing_recording_is_not_swallowed():
    base = with_reachable_sources(load_base(FIXTURE_BASE), OK_URL)
    catalog = fetch_catalog(base, RecordedTransport(HTTP), date(2026, 12, 23))
    with pytest.raises(MissingFixture):
        release_check(base, catalog, RecordedTransport(HTTP / "nowhere"))


def test_species_absent_from_the_catalog_stop_the_run_before_any_call():
    stub = StubTransport()
    base = one_species_base()
    empty = Catalog(fetched_on=date(2026, 12, 23), taxa={})
    with pytest.raises(ValueError, match=r"sp-000001.*absente du catalogue, lancer make fetch"):
        release_check(base, empty, stub)
    assert stub.heads == []


def test_taxref_outage_is_a_warning_and_the_species_still_counts():
    class Flaky(StubTransport):
        def get_json(self, url, params=None, headers=None, retries=None):
            if "taxref" in url:
                raise NetworkError(f"{url} : 404")
            return super().get_json(url, params, headers, retries)

    stub = Flaky()
    stub.statuses[OK_URL] = 404
    stub.get_statuses[OK_URL] = 404

    def with_taxref(catalog):
        taxon = catalog.taxa[ROBUR]
        catalog.taxa[ROBUR] = taxon.model_copy(update={"taxref": 42})

    report = run(stub, mutate=with_taxref)
    assert sorted(kinds(report)) == ["source-offline", "taxref-unreachable"]
    assert [p.kind for p in report.blocking()] == ["source-offline"]
    assert report.checked == {"species": 1, "photos": 1, "sources": 1}
    assert "taxref-unreachable" in WARNING


def test_source_refusing_robots_is_a_warning():
    stub = StubTransport()
    stub.statuses[OK_URL] = 403
    stub.get_statuses[OK_URL] = 403
    report = run(stub)
    assert kinds(report) == ["source-forbidden"] and report.blocking() == []


def test_failed_taxa_batch_marks_each_of_its_species_and_the_report_is_written(tmp_path):
    class Down(StubTransport):
        def get_json(self, url, params=None, headers=None, retries=None):
            if "/taxa/" in url:
                raise NetworkError("taxa : down")
            return super().get_json(url, params, headers, retries)

    base = one_species_base()
    twin = base.species[0].model_copy(update={"id": "sp-000009"})
    base = base.model_copy(update={"species": [*base.species, twin]})
    catalog = stub_catalog(StubTransport(), base.model_copy(update={"species": base.species[:1]}))
    taxa = {**catalog.taxa, "sp-000009": catalog.taxa[ROBUR]}
    report = release_check(base, catalog.model_copy(update={"taxa": taxa}), Down())
    failed = [p for p in report.problems if p.kind == "check-failed"]
    assert [p.species_id for p in failed] == [ROBUR, "sp-000009"]
    assert all("down" in p.detail for p in failed)
    assert report.checked == {"species": 0, "photos": 0, "sources": 1}
    _, md = write_report(report, tmp_path)
    assert "check-failed" in md.read_text(encoding="utf-8")


def test_photo_head_errors_give_one_check_failed_per_species_and_are_not_counted():
    class Raising(StubTransport):
        def head(self, url):
            if "amazonaws" in url:
                raise NetworkError(f"{url} : reset")
            return super().head(url)

    stub = Raising()
    stub.taxon["taxon_photos"].append(
        {"photo": {"id": 8, "url": "https://x/8/square.jpg", "license_code": "cc0"}}
    )

    def two_photos(catalog):
        taxon = catalog.taxa[ROBUR]
        extra = taxon.photos[0].model_copy(update={"id": 8})
        catalog.taxa[ROBUR] = taxon.model_copy(update={"photos": [*taxon.photos, extra]})

    report = run(stub, mutate=two_photos)
    assert kinds(report) == ["check-failed"]
    assert report.problems[0].detail.count("reset") == 2
    assert report.checked == {"species": 0, "photos": 0, "sources": 1}


def test_unreachable_source_check_is_not_counted():
    class Raising(StubTransport):
        def head(self, url):
            if url == OK_URL:
                raise NetworkError("source : reset")
            return super().head(url)

    report = run(Raising())
    assert kinds(report) == ["check-failed"]
    assert report.checked == {"species": 1, "photos": 1, "sources": 0}


def test_taxref_id_unknown_to_taxref_is_a_warning():
    class Stale(StubTransport):
        def get_json(self, url, params=None, headers=None, retries=None):
            if "taxref" in url:
                cause = urllib.error.HTTPError(url, 404, "Not Found", {}, io.BytesIO(b""))
                raise NetworkError(f"{url} : 404") from cause
            return super().get_json(url, params, headers, retries)

    def with_taxref(catalog):
        taxon = catalog.taxa[ROBUR]
        catalog.taxa[ROBUR] = taxon.model_copy(update={"taxref": 116744})

    report = run(Stale(), mutate=with_taxref)
    assert kinds(report) == ["taxref-missing"] and report.blocking() == []
    assert "116744" in report.problems[0].detail
    assert "taxref-missing" in WARNING
    assert report.checked["species"] == 1


def observation(observation_id, photo_id, license_code="cc0"):
    photo = {
        "id": photo_id,
        "url": f"https://x/{photo_id}/square.jpg",
        "license_code": license_code,
    }
    return {"id": observation_id, "photos": [photo]}


def observed_catalog(catalog):
    taxon = catalog.taxa[ROBUR]
    extra = taxon.photos[0].model_copy(update={"id": 70, "observation": 500})
    catalog.taxa[ROBUR] = taxon.model_copy(update={"photos": [*taxon.photos, extra]})


def test_observation_photo_still_attached_is_clean():
    stub = StubTransport()
    stub.observations = {500: observation(500, 70)}
    report = run(stub, mutate=observed_catalog)
    assert report.problems == () and report.checked["photos"] == 2
    assert stub.observation_calls == ["https://api.inaturalist.org/v1/observations/500"]
    assert "https://inaturalist-open-data.s3.amazonaws.com/photos/70/medium.jpg" in stub.heads


def test_observation_photo_removed_or_observation_gone_is_photo_missing():
    stub = StubTransport()
    stub.observations = {500: observation(500, 71)}  # photo 70 replaced
    assert kinds(run(stub, mutate=observed_catalog)) == ["photo-missing"]
    stub.observations = {}  # observation hidden or deleted
    assert kinds(run(stub, mutate=observed_catalog)) == ["photo-missing"]


def test_observation_photo_relicensed_is_photo_license():
    stub = StubTransport()
    stub.observations = {500: observation(500, 70, "cc-by-nc")}
    report = run(stub, mutate=observed_catalog)
    assert kinds(report) == ["photo-license"] and "cc-by-nc" in report.problems[0].detail


def test_observations_are_read_in_batches_of_thirty():
    def many(catalog):
        taxon = catalog.taxa[ROBUR]
        photos = [
            taxon.photos[0].model_copy(update={"id": 1000 + n, "observation": 2000 + n})
            for n in range(31)
        ]
        catalog.taxa[ROBUR] = taxon.model_copy(update={"photos": photos})

    stub = StubTransport()
    stub.observations = {2000 + n: observation(2000 + n, 1000 + n) for n in range(31)}
    assert run(stub, mutate=many).problems == ()
    assert len(stub.observation_calls) == 2
    assert len(stub.observation_calls[0].rsplit("/", 1)[-1].split(",")) == 30


def test_observation_network_failure_is_check_failed():
    stub = StubTransport()
    stub.observation_error = NetworkError("down")
    report = run(stub, mutate=observed_catalog)
    assert kinds(report) == ["check-failed"] and report.checked["species"] == 0


def test_confusion_sources_are_checked_once_with_the_others():
    from nature.base.models import Confusion
    from nature.release_check import _source_urls

    base = one_species_base()
    species = base.species[0]
    shared = [Source(title="a", url="https://conf.example/a")]
    conf = Confusion(with_="sp-000009", criterion=species.note, sources=shared)
    twin = species.model_copy(update={"id": "sp-000009", "confusions": [conf]})
    first = species.model_copy(update={"confusions": [conf]})
    urls = _source_urls(base.model_copy(update={"species": [first, twin]}))
    assert list(urls).count("https://conf.example/a") == 1
    assert urls["https://conf.example/a"] == first.id


def test_intermittent_404_is_retried_once():
    class Flaky(StubTransport):
        def __init__(self):
            super().__init__()
            self.answers = [404, 200]

        def get_status(self, url):
            return self.answers.pop(0) if url == OK_URL and self.answers else 200

    stub = Flaky()
    stub.statuses[OK_URL] = 404
    assert run(stub).problems == ()
