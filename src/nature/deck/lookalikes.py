"""No species before its dangerous lookalikes.

The « Règle générale de publication » of docs/decisions.md, applied to every build.

A lookalike is any species named in a confusion, whichever of the two cites the other. It is
dangerous when it has a toxicity block. A species ships only if every dangerous lookalike ships in
the same build: otherwise it is held back, with all its cards, and comes back by itself once the
lookalike ships. The rule repeats until nothing changes, so a chain waits for its last link and a
loop ends.
"""

from nature.base.models import Base, Species
from nature.base.review import toxicity_state


def eligible(base: Base, species: Species) -> bool:
    """Ready on its own: a reviewed deck species whose toxicity, if any, is approved."""
    return (
        species.role == "deck"
        and species.status == "reviewed"
        and toxicity_state(base, species) != "pending"
    )


def dangerous_lookalikes(base: Base) -> dict[str, set[str]]:
    """For each species id, the ids of its lookalikes that have a toxicity block."""
    by_id = base.species_by_id()
    lookalikes: dict[str, set[str]] = {s.id: set() for s in base.species}
    for s in base.species:
        for confusion in s.confusions:
            other = confusion.with_
            if other == s.id or other not in by_id:
                continue
            lookalikes[s.id].add(other)
            lookalikes[other].add(s.id)
    return {
        sid: {o for o in others if by_id[o].toxicity is not None}
        for sid, others in lookalikes.items()
    }


def shipped_ids(base: Base) -> set[str]:
    """The species of this build: eligible, and every dangerous lookalike shipped too."""
    waits = dangerous_lookalikes(base)
    shipped = {s.id for s in base.species if eligible(base, s)}
    while True:
        held = {sid for sid in shipped if not waits[sid] <= shipped}
        if not held:
            return shipped
        shipped -= held


def withheld(base: Base) -> dict[str, tuple[str, ...]]:
    """Eligible species held back by the rule, with the dangerous lookalikes they wait for."""
    waits = dangerous_lookalikes(base)
    shipped = shipped_ids(base)
    return {
        s.id: tuple(sorted(waits[s.id] - shipped))
        for s in base.species
        if eligible(base, s) and s.id not in shipped
    }
