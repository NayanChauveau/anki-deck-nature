"""Les commandes `nature` : chaque sous-commande enchaîne les modules déjà testés."""

import argparse
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path

from nature.base.load import load_base
from nature.base.models import Base, Catalog
from nature.base.review import approve_toxicity, pending_toxicity, write_review_page
from nature.base.validate import forbidden_in, validate
from nature.deck.build import build_apkg, build_engrami, build_preview
from nature.deck.cards import Card, generate
from nature.deck.editions import EDITIONS
from nature.deck.lookalikes import withheld
from nature.fetch import fetch_catalog, load_catalog, recountry, save_catalog
from nature.propose import propose, write_proposals
from nature.release_check import release_check, write_report
from nature.sources.http import LiveTransport, NetworkError, Transport

CATALOG = Path("data") / "catalog.yml"
ID_DIGITS = 6
TRANSPORT_FACTORY: Callable[[], Transport] = LiveTransport


def _catalog(root: Path, base: Base) -> Catalog:
    """Le catalogue du dépôt ; absent, il n'est toléré que pour une base sans espèce."""
    path = root / CATALOG
    if path.exists():
        return load_catalog(path)
    if base.species:
        raise ValueError(f"{CATALOG} absent : lancer `make fetch`")
    return Catalog(fetched_on=date.today(), taxa={})


def _catalog_or_none(root: Path) -> Catalog | None:
    path = root / CATALOG
    return load_catalog(path) if path.exists() else None


def _card_issues(cards: dict[str, list[Card]], base: Base) -> list[str]:
    issues = []
    for lang, lang_cards in cards.items():
        counts = Counter(c.id for c in lang_cards)
        issues += [f"{lang}: carte en double : {i}" for i, n in sorted(counts.items()) if n > 1]
        issues += [
            f"{lang}: carte retirée réutilisée : {i}"
            for i in sorted(counts)
            if i in base.retired_cards
        ]
        for card in lang_cards:
            shown = "\n".join((card.prompt, card.answer, *card.details, *card.credits))
            issues += [
                f"{lang}: mot interdit « {word} » dans la carte {card.id} "
                "(définir un override `names` dans la fiche)"
                for word in forbidden_in(shown)
            ]
    return issues


def _validated(root: Path, base: Base) -> tuple[Catalog, dict[str, list[Card]]]:
    """Valide la base et les cartes ; lève ValueError listant tous les problèmes."""
    catalog = _catalog(root, base)
    problems = [f"{i.path} : {i.message}" for i in validate(base, catalog)]
    cards: dict[str, list[Card]] = {}
    if not problems:
        cards = {lang: generate(base, catalog, lang) for lang in EDITIONS}
        problems += _card_issues(cards, base)
    if problems:
        raise ValueError("\n".join(problems))
    return catalog, cards


def _print_withheld(base: Base, catalog: Catalog) -> None:
    """Les espèces prêtes mais retenues : un sosie dangereux n'est pas encore dans le deck."""
    held = withheld(base)

    def label(species_id: str) -> str:
        taxon = catalog.taxa.get(species_id)
        return f"{species_id} ({taxon.name})" if taxon else species_id

    plural = "s" if len(held) > 1 else ""
    reason = "un sosie dangereux n'est pas encore dans le deck"
    print(f"{len(held)} espèce{plural} retenue{plural} : {reason}")
    for species_id, waits in held.items():
        print(f"  {label(species_id)} attend {', '.join(label(w) for w in waits)}")


def cmd_fetch(args) -> int:
    base = load_base(args.root)
    catalog = fetch_catalog(base, TRANSPORT_FACTORY(), date.today())
    path = args.root / CATALOG
    path.parent.mkdir(parents=True, exist_ok=True)
    save_catalog(catalog, path)
    print(f"{len(catalog.taxa)} espèces dans {CATALOG}")
    return 0


def cmd_recountry(args) -> int:
    base = load_base(args.root)
    path = args.root / CATALOG
    if not path.exists():
        raise ValueError(f"{CATALOG} absent : lancer `make fetch`")
    catalog = load_catalog(path)
    updated = recountry(base, catalog)
    changed = [i for i, t in updated.taxa.items() if t != catalog.taxa[i]]
    if changed:
        save_catalog(updated, path)
    print(f"{len(changed)} espèce(s) mise(s) à jour dans {CATALOG}")
    return 0


def cmd_propose(args) -> int:
    base = load_base(args.root)
    if args.region not in {r.id for r in base.regions}:
        raise ValueError(f"région inconnue : {args.region}")
    if args.group not in {g.id for g in base.groups}:
        raise ValueError(f"groupe inconnu : {args.group}")
    candidates = propose(
        base,
        TRANSPORT_FACTORY(),
        args.region,
        args.group,
        args.limit,
        include_complexes=args.include_complexes,
    )
    path = args.root / "build" / "proposals" / f"{args.region}-{args.group}.csv"
    write_proposals(candidates, path)
    print(f"{len(candidates)} candidats dans {path.relative_to(args.root)}")
    return 0


def cmd_validate(args) -> int:
    base = load_base(args.root)
    catalog, cards = _validated(args.root, base)
    for lang, lang_cards in cards.items():
        print(f"{lang} : {len(lang_cards)} cartes")
    _print_withheld(base, catalog)
    print(f"{len(base.species)} espèces, aucun problème")
    return 0


def cmd_build(args) -> int:
    base = load_base(args.root)
    catalog, all_cards = _validated(args.root, base)
    for lang, edition in EDITIONS.items():
        cards = all_cards[lang]
        build_apkg(cards, base, args.root, args.root / "dist", edition)
        build_engrami(cards, base, args.root, args.root / "dist" / "engrami", edition)
        build_preview(cards, base, args.root, args.root / "build" / "preview", edition)
        print(f"{lang} : {len(cards)} cartes")
    _print_withheld(base, catalog)
    return 0


def cmd_check(args) -> int:
    steps = (
        ["uv", "run", "--frozen", "ruff", "check", "."],
        ["uv", "run", "--frozen", "ruff", "format", "--check", "."],
        ["uv", "run", "--frozen", "pytest"],
    )
    for step in steps:
        if subprocess.run(step, cwd=args.root).returncode != 0:
            return 1
    return cmd_validate(args)


def cmd_review(args) -> int:
    base = load_base(args.root)
    catalog = _catalog_or_none(args.root)
    out = write_review_page(base, catalog, args.root / "build" / "review" / "toxicity.html")
    pending = pending_toxicity(base)
    for species in pending:
        print(f"{species.id} en attente de relecture")
    print(f"{len(pending)} en attente · {out.relative_to(args.root)}")
    return 0


def cmd_approve(args) -> int:
    if not sys.stdin.isatty():
        raise ValueError(
            "approve-toxicity doit être tapée par Nayan dans un terminal, "
            "jamais depuis un script ni un agent"
        )
    if not args.by.strip():
        raise ValueError("--by ne peut pas être vide")
    approve_toxicity(args.root, args.species_id, args.by, date.today(), expected_hash=args.hash)
    print(f"{args.species_id} : toxicité validée par {args.by}")
    return 0


def cmd_new_id(args) -> int:
    base = load_base(args.root)
    ids = {s.id for s in base.species} | set(base.retired_species)
    numbers = [int(i.removeprefix("sp-")) for i in ids if i.removeprefix("sp-").isdigit()]
    print(f"sp-{max(numbers, default=0) + 1:0{ID_DIGITS}d}")
    return 0


def cmd_release_check(args) -> int:
    base = load_base(args.root)
    catalog = _catalog(args.root, base)
    report = release_check(
        base, catalog, TRANSPORT_FACTORY(), lambda line: print(line, file=sys.stderr, flush=True)
    )
    write_report(report, args.root / "build" / "release")
    for problem in report.problems:
        level = "BLOQUANT" if problem.blocking else "avertissement"
        print(f"{level} · {problem.species_id} · {problem.kind} · {problem.detail}")
    print(f"{len(report.blocking())} bloquants, {len(report.warnings())} avertissements")
    return 1 if report.blocking() else 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nature")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func, help_: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help_)
        sub.add_argument("--root", type=Path, default=Path("."), help="racine du dépôt")
        sub.set_defaults(func=func)
        return sub

    add("fetch", cmd_fetch, "interroge iNaturalist et écrit data/catalog.yml")
    add("recountry", cmd_recountry, "réapplique `countries` au catalogue, sans réseau")
    sub = add("propose", cmd_propose, "propose des espèces à classer (CSV)")
    sub.add_argument("--region", default="europe")
    sub.add_argument("--group", required=True)
    sub.add_argument("--limit", type=int, default=200)
    sub.add_argument(
        "--include-complexes",
        action="store_true",
        help="garde aussi les complexes d'espèces (rang `complex`), marqués dans la colonne rang",
    )
    add("validate", cmd_validate, "valide la base et les cartes")
    add("build", cmd_build, "construit .apkg, engrami et aperçu")
    add("check", cmd_check, "ruff, pytest puis validate")
    add("review", cmd_review, "page de relecture des toxicités")
    sub = add("approve-toxicity", cmd_approve, "valide la toxicité d'une espèce")
    sub.add_argument("species_id")
    sub.add_argument("--hash", required=True, help="empreinte affichée sur la page de relecture")
    sub.add_argument("--by", required=True, help="nom du relecteur")
    add("new-id", cmd_new_id, "affiche le prochain identifiant libre")
    add("release-check", cmd_release_check, "contrôles avant release")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    args.root = args.root.resolve()
    try:
        return args.func(args)
    except (ValueError, OSError, NetworkError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
