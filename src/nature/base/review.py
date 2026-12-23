"""Nayan's review state of toxicity blocks: a review is only valid for the exact block he saw."""

import hashlib
import json
from typing import Literal

from nature.base.models import Base, Species, Toxicity

ToxicityState = Literal["none", "pending", "approved"]


def toxicity_hash(t: Toxicity) -> str:
    payload = json.dumps(t.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def toxicity_state(base: Base, species: Species) -> ToxicityState:
    if species.toxicity is None:
        return "none"
    review = base.toxicity_reviews.get(species.id)
    if review is not None and review.hash == toxicity_hash(species.toxicity):
        return "approved"
    return "pending"


def pending_toxicity(base: Base) -> list[Species]:
    pending = [s for s in base.species if toxicity_state(base, s) == "pending"]
    return sorted(pending, key=lambda s: s.id)
