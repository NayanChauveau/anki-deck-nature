"""Éditions du deck et identités Anki (permanentes, jamais renommées ni réutilisées)."""

from dataclasses import dataclass

FIELDS = ["NoteId", "Prompt", "Images", "Answer", "Details", "Credits", "Sources"]
DECK_ID = "nature"
ICON = "🌿"
LICENSE = "CC-BY-SA-4.0"  # textes ; chaque photo garde sa licence, affichée sur la carte
HOMEPAGE = "https://github.com/NayanChauveau/anki-deck-nature"


@dataclass(frozen=True)
class Edition:
    language: str
    filename: str
    namespace: str
    model_id: int
    root_deck: str
    model_name: str
    description: str


EDITIONS = {
    "fr": Edition(
        "fr",
        "nature-fr.apkg",
        "nature-fr-v1",
        1849302117,
        "Nature",
        "Nature (fr)",
        "Apprendre à reconnaître la faune et la flore d'Europe : photos, famille, milieu de vie, "
        "espèces ressemblantes et plantes ou champignons dangereux. Photos iNaturalist, "
        "licences affichées sur chaque carte.",
    ),
    "en": Edition(
        "en",
        "nature-en.apkg",
        "nature-en-v1",
        1849302118,
        "Nature",
        "Nature (en)",
        "Learn to recognise the wildlife and plants of Europe: photos, family, habitat, "
        "look-alike species and dangerous plants or fungi. iNaturalist photos, "
        "licences shown on every card.",
    ),
}
