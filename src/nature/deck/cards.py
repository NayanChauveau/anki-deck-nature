"""Génération des cartes (textes en clair, non échappés) depuis la base et le catalogue."""

from dataclasses import dataclass

from nature.base.models import Base, Catalog, Photo, Species, Taxon, Text
from nature.base.review import toxicity_state
from nature.deck.texts import TEXTS
from nature.sources.inaturalist import photo_page, photo_url

KINDS = ("identify", "family", "recognize", "habitat", "danger", "pair")
INAT_TAXA = "https://www.inaturalist.org/taxa"


@dataclass(frozen=True)
class Card:
    id: str
    kind: str
    level: int
    region: str
    group: str
    prompt: str
    images: tuple[str, ...]
    answer: str
    details: tuple[str, ...]
    credits: tuple[str, ...]
    sources: tuple[str, ...]
    tags: tuple[str, ...]


def _lines(text: Text, lang: str) -> list[str]:
    value = text.fr if lang == "fr" else text.en
    return [line.strip() for line in value.splitlines() if line.strip()]


def _text(text: Text, lang: str) -> str:
    return text.fr if lang == "fr" else text.en


def _photos(species: Species, taxon: Taxon) -> list[Photo]:
    if species.photos:
        by_id = {p.id: p for p in taxon.photos}
        return [by_id[i] for i in species.photos if i in by_id]
    return list(taxon.photos)


def _credit(photo: Photo) -> str:
    return f"{photo.attribution} · {photo.license.upper()} · {photo_page(photo)}"


class _Generator:
    def __init__(self, base: Base, catalog: Catalog, lang: str):
        self.base = base
        self.catalog = catalog
        self.lang = lang
        self.t = TEXTS[lang]
        self.by_id = base.species_by_id()
        self.position = {s.id: i for i, s in enumerate(base.species)}
        self.group_order = {g.id: i for i, g in enumerate(base.groups)}
        self.kept = [
            s
            for s in base.species
            if s.role == "deck" and s.status == "reviewed" and toxicity_state(base, s) != "pending"
        ]
        self.kept_ids = {s.id for s in self.kept}

    # -- helpers -----------------------------------------------------------------------------

    def taxon(self, species_id: str) -> Taxon | None:
        return self.catalog.taxa.get(species_id)

    def name(self, species_id: str) -> str:
        taxon = self.catalog.taxa[species_id]
        return taxon.names.get(self.lang) or taxon.name

    def species_name(self, species: Species) -> str:
        override = (species.names or {}).get(self.lang)
        return override or self.name(species.id)

    def tags(self, species: Species, kind: str, card_id: str) -> tuple[str, ...]:
        taxon = self.catalog.taxa[species.id]
        tags = [
            "nature",
            f"language::{self.lang}",
            f"level::{species.level}",
            f"region::{species.region}",
            f"group::{species.group}",
        ]
        if taxon.family:
            tags.append(f"family::{taxon.family.lower()}")
        tags.append(f"kind::{kind}")
        tags += [f"country::{c}" for c, p in sorted(taxon.countries.items()) if not p.introduced]
        tags += [f"introduced::{c}" for c, p in sorted(taxon.countries.items()) if p.introduced]
        if toxicity_state(self.base, species) == "approved":
            tags.append("toxic")
        tags.append(f"id::{card_id}")
        return tuple(tags)

    def card(self, species: Species, kind: str, card_id: str, **fields) -> Card:
        assert species.level is not None and species.region and species.group
        return Card(
            id=card_id,
            kind=kind,
            level=species.level,
            region=species.region,
            group=species.group,
            tags=self.tags(species, kind, card_id),
            **fields,
        )

    # -- kinds -------------------------------------------------------------------------------

    def identify(self, sp: Species) -> Card:
        taxon = self.catalog.taxa[sp.id]
        photos = _photos(sp, taxon)[:1]
        details: list[str] = []
        if self.species_name(sp) != taxon.name:
            details.append(taxon.name)
        if taxon.family:
            details.append(taxon.family)
        if sp.note:
            details += _lines(sp.note, self.lang)
        current = sorted(c.upper() for c, p in taxon.countries.items() if not p.introduced)
        introduced = sorted(c.upper() for c, p in taxon.countries.items() if p.introduced)
        if current:
            details.append(f"{self.t['countries']} {', '.join(current)}")
        if introduced:
            details.append(f"{self.t['introduced']} {', '.join(introduced)}")
        return self.card(
            sp,
            "identify",
            f"identify::{sp.id}",
            prompt=self.t["identify"],
            images=tuple(photo_url(p) for p in photos),
            answer=self.species_name(sp),
            details=tuple(details),
            credits=tuple(_credit(p) for p in photos),
            sources=(f"{INAT_TAXA}/{taxon.inat_id}",),
        )

    def family(self, sp: Species) -> Card | None:
        taxon = self.catalog.taxa[sp.id]
        if not taxon.family:
            return None
        common = taxon.family_names.get(self.lang)
        answer = f"{taxon.family} ({common})" if common else taxon.family
        others = [
            self.species_name(o)
            for o in self.kept
            if o.id != sp.id and self.catalog.taxa[o.id].family == taxon.family
        ][:2]
        return self.card(
            sp,
            "family",
            f"family::{sp.id}",
            prompt=self.t["family"].format(name=self.species_name(sp)),
            images=(),
            answer=answer,
            details=tuple(others),
            credits=(),
            sources=(f"{INAT_TAXA}/{taxon.inat_id}",),
        )

    def recognize(self, sp: Species) -> Card | None:
        if not sp.note:
            return None
        taxon = self.catalog.taxa[sp.id]
        photos = _photos(sp, taxon)[:1]
        return self.card(
            sp,
            "recognize",
            f"recognize::{sp.id}",
            prompt=self.t["recognize"].format(name=self.species_name(sp)),
            images=(),
            answer="\n".join(_lines(sp.note, self.lang)),
            details=tuple(f"img:{photo_url(p)}" for p in photos),
            credits=tuple(_credit(p) for p in photos),
            sources=(f"{INAT_TAXA}/{taxon.inat_id}",),
        )

    def habitat(self, sp: Species) -> Card | None:
        if sp.habitat is None:
            return None
        taxon = self.catalog.taxa[sp.id]
        return self.card(
            sp,
            "habitat",
            f"habitat::{sp.id}",
            prompt=self.t["habitat"].format(name=self.species_name(sp)),
            images=(),
            answer=" · ".join(self.t[f"milieu.{m}"] for m in sp.habitat.milieus),
            details=(_text(sp.habitat.text, self.lang),),
            credits=(),
            sources=(*(str(s.url) for s in sp.habitat.sources), f"{INAT_TAXA}/{taxon.inat_id}"),
        )

    def danger(self, sp: Species) -> Card | None:
        if toxicity_state(self.base, sp) != "approved":
            return None
        tox = sp.toxicity
        assert tox is not None
        taxon = self.catalog.taxa[sp.id]
        targets = ", ".join(self.t[f"target.{x}"] for x in tox.targets)
        return self.card(
            sp,
            "danger",
            f"danger::{sp.id}",
            prompt=self.t["danger"].format(name=self.species_name(sp)),
            images=(),
            answer=f"{self.t[f'severity.{tox.severity}']} — {self.t['for']} {targets}",
            details=(_text(tox.parts, self.lang), _text(tox.text, self.lang)),
            credits=(),
            sources=(*(str(s.url) for s in tox.sources), f"{INAT_TAXA}/{taxon.inat_id}"),
        )

    # -- pairs -------------------------------------------------------------------------------

    def pairs(self) -> list[tuple[tuple[int, int, int], Card]]:
        criteria: dict[tuple[str, str], Text] = {}
        for sp in sorted(self.base.species, key=lambda s: s.id):  # smallest id first wins
            for conf in sp.confusions:
                other = conf.with_
                if other == sp.id or other not in self.by_id:
                    continue
                key = (min(sp.id, other), max(sp.id, other))
                criteria.setdefault(key, conf.criterion)
        found = []
        for (a, b), criterion in criteria.items():
            deck = [self.by_id[i] for i in (a, b) if i in self.kept_ids]
            if not deck:
                continue
            taxa = [self.taxon(a), self.taxon(b)]
            if any(t is None for t in taxa):
                continue
            photos = [_photos(self.by_id[i], t)[:1] for i, t in zip((a, b), taxa, strict=True) if t]
            if not all(photos):
                continue
            carrier = min(deck, key=lambda s: (-(s.level or 0), s.id))
            card_id = f"pair::{a}--{b}"
            first, second = photos[0][0], photos[1][0]
            card = self.card(
                carrier,
                "pair",
                card_id,
                prompt=self.t["pair"].format(a=self.name(a), b=self.name(b)),
                images=(photo_url(first), photo_url(second)),
                answer=self.t["pair_answer"].format(a=self.name(a), b=self.name(b)),
                details=(_text(criterion, self.lang),),
                credits=(_credit(first), _credit(second)),
                sources=tuple(f"{INAT_TAXA}/{t.inat_id}" for t in taxa if t),
            )
            order = (self.position[carrier.id], KINDS.index("pair"), 0)
            found.append((order, card))
        return found

    # -- all ---------------------------------------------------------------------------------

    def generate(self) -> list[Card]:
        keyed: list[tuple[tuple[int, int, int, int], Card]] = []
        for sp in self.kept:
            built = [
                self.identify(sp),
                self.family(sp),
                self.recognize(sp),
                self.habitat(sp),
                self.danger(sp),
            ]
            for card in built:
                if card is not None:
                    keyed.append((self._key(card, sp, KINDS.index(card.kind)), card))
        for (pos, kind_index, _), card in self.pairs():
            carrier = self.base.species[pos]
            keyed.append((self._key(card, carrier, kind_index), card))
        keyed.sort(key=lambda item: item[0])
        return [card for _, card in keyed]

    def _key(self, card: Card, sp: Species, kind_index: int) -> tuple[int, int, int, int]:
        return (card.level, self.group_order[card.group], self.position[sp.id], kind_index)


def generate(base: Base, catalog: Catalog, lang: str) -> list[Card]:
    return _Generator(base, catalog, lang).generate()
