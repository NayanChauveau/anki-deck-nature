"""Nom français officiel d'un taxon, depuis l'API TAXREF du MNHN."""

from nature.sources.http import Transport

API = "https://taxref.mnhn.fr/api/taxa"
# TAXREF répond 406 à tout autre Accept.
HEADERS = {"Accept": "application/hal+json;version=1"}


def french_name(transport: Transport, taxref_id: int) -> str | None:
    data = transport.get_json(f"{API}/{taxref_id}", None, HEADERS)
    names = data.get("frenchVernacularName")
    if not names:
        return None
    return names.split(",")[0].strip() or None
