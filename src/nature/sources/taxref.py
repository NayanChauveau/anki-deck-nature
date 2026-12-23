"""Nom français officiel d'un taxon, depuis l'API TAXREF du MNHN."""

import urllib.error

from nature.sources.http import NetworkError, Transport

API = "https://taxref.mnhn.fr/api/taxa"
# TAXREF répond 406 à tout autre Accept.
HEADERS = {"Accept": "application/hal+json;version=1"}


class TaxrefMissing(Exception):
    """L'identifiant TAXREF (venu de Wikidata) n'existe plus dans TAXREF : réponse 404."""

    def __init__(self, taxref_id: int):
        super().__init__(f"TAXREF {taxref_id} inconnu de l'API TAXREF (404)")
        self.taxref_id = taxref_id


def french_name(transport: Transport, taxref_id: int) -> str | None:
    try:
        data = transport.get_json(f"{API}/{taxref_id}", None, HEADERS)
    except NetworkError as error:
        cause = error.__cause__
        if isinstance(cause, urllib.error.HTTPError) and cause.code == 404:
            raise TaxrefMissing(taxref_id) from error
        raise
    names = data.get("frenchVernacularName")
    if not names:
        return None
    return names.split(",")[0].strip() or None
