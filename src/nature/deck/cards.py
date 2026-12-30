"""Génération des cartes (textes en clair, non échappés) depuis la base et le catalogue."""

import unicodedata
from dataclasses import dataclass

from nature.base.models import Base, Catalog, Photo, Species, Taxon, Text
from nature.base.review import toxicity_state
from nature.deck.lookalikes import shipped_ids
from nature.deck.texts import TEXTS
from nature.sources.inaturalist import observation_page, photo_page, photo_url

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


def _display(label: str) -> str:
    """Nom vernaculaire ou libellé de famille affiché : majuscule initiale, reste inchangé."""
    return label[:1].upper() + label[1:]


def _sort_key(label: str) -> str:
    """Ordre alphabétique sans les accents (Île de Man entre Hongrie et Irlande)."""
    plain = unicodedata.normalize("NFKD", label)
    return "".join(ch for ch in plain if not unicodedata.combining(ch)).casefold()


def _credit(photo: Photo) -> str:
    link = observation_page(photo.observation) if photo.observation else photo_page(photo)
    return f"{photo.attribution} · {photo.license.upper()} · {link}"


class _Generator:
    def __init__(self, base: Base, catalog: Catalog, lang: str):
        self.base = base
        self.catalog = catalog
        self.lang = lang
        self.t = TEXTS[lang]
        self.by_id = base.species_by_id()
        self.position = {s.id: i for i, s in enumerate(base.species)}
        self.group_order = {g.id: i for i, g in enumerate(base.groups)}
        # Reviewed, toxicity approved, and never before a dangerous lookalike (see lookalikes.py).
        self.kept_ids = shipped_ids(base)
        self.kept = [s for s in base.species if s.id in self.kept_ids]
        self.country_names = {
            c.code: _text(c.name, lang) for region in base.regions for c in region.countries
        }

    # -- helpers -----------------------------------------------------------------------------

    def taxon(self, species_id: str) -> Taxon | None:
        return self.catalog.taxa.get(species_id)

    def name(self, species_id: str) -> str:
        """Nom vernaculaire (majuscule initiale), sinon nom latin tel quel."""
        taxon = self.catalog.taxa[species_id]
        vernacular = taxon.names.get(self.lang)
        return _display(vernacular) if vernacular else taxon.name

    def species_name(self, species: Species) -> str:
        override = (species.names or {}).get(self.lang)
        return _display(override) if override else self.name(species.id)

    def countries(self, codes) -> str:
        """Noms des pays dans la langue de la carte, triés ; code en majuscules si inconnu."""
        names = (self.country_names.get(c, c.upper()) for c in codes)
        return ", ".join(sorted(names, key=_sort_key))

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
        photos = taxon.photos[:1]
        details: list[str] = []
        if self.species_name(sp) != taxon.name:
            details.append(f"latin:{taxon.name}")
        if taxon.family:
            details.append(f"family:{taxon.family}")
        if sp.note:
            details += [f"trait:{line}" for line in _lines(sp.note, self.lang)]
        current = [c for c, p in taxon.countries.items() if not p.introduced]
        introduced = [c for c, p in taxon.countries.items() if p.introduced]
        if current:
            details.append(f"where:{self.t['countries']} {self.countries(current)}")
        if introduced:
            details.append(f"where:{self.t['introduced']} {self.countries(introduced)}")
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
        editorial = self.base.families.get(taxon.family)
        common = getattr(editorial, self.lang) if editorial else taxon.family_names.get(self.lang)
        answer = f"{taxon.family} ({_display(common)})" if common else taxon.family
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
            details=(f"also:{self.t['also']} {', '.join(others)}",) if others else (),
            credits=(),
            sources=(f"{INAT_TAXA}/{taxon.inat_id}",),
        )

    def recognize(self, sp: Species) -> Card | None:
        if not sp.note:
            return None
        taxon = self.catalog.taxa[sp.id]
        photos = taxon.photos[1:2] or taxon.photos[:1]  # another photo than identify when possible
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
            details=(
                f"parts:{self.t['parts']} {_text(tox.parts, self.lang)}",
                _text(tox.text, self.lang),
            ),
            credits=(),
            sources=(*(str(s.url) for s in tox.sources), f"{INAT_TAXA}/{taxon.inat_id}"),
        )

    # -- pairs -------------------------------------------------------------------------------

    def pairs(self) -> list[tuple[tuple[int, int, int], Card]]:
        criteria: dict[tuple[str, str], tuple[Text, int, int]] = {}
        refs: dict[tuple[str, str], list[str]] = {}
        for sp in sorted(self.kept, key=lambda s: s.id):  # smallest retained id wins
            for conf in sp.confusions:
                other = self.by_id.get(conf.with_)
                if other is None or other.id == sp.id:
                    continue
                if other.role == "deck" and other.id not in self.kept_ids:
                    continue  # draft or pending deck species never appear
                other = other.id
                key = (min(sp.id, other), max(sp.id, other))
                # photo indexes (1-based) for the sides (a, b) of the key
                mine, theirs = conf.photo, conf.other_photo
                chosen = (mine, theirs) if sp.id == key[0] else (theirs, mine)
                criteria.setdefault(key, (conf.criterion, *chosen))
                urls = refs.setdefault(key, [])
                urls.extend(u for u in map(str, (s.url for s in conf.sources)) if u not in urls)
        found = []
        for (a, b), (criterion, index_a, index_b) in criteria.items():
            confusion_sources = tuple(refs[(a, b)])
            deck = [self.by_id[i] for i in (a, b) if i in self.kept_ids]
            if not deck:
                continue
            taxa = [self.taxon(a), self.taxon(b)]
            if any(t is None for t in taxa):
                continue
            if not all(t and t.photos for t in taxa):
                continue
            photos = [
                [t.photos[i - 1 if i <= len(t.photos) else 0]]
                for t, i in zip(taxa, (index_a, index_b), strict=True)
                if t
            ]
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
                sources=(*confusion_sources, *(f"{INAT_TAXA}/{t.inat_id}" for t in taxa if t)),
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
