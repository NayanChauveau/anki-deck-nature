"""Transport HTTP : limité en débit en direct, rejouable depuis des réponses enregistrées."""

import hashlib
import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Protocol

USER_AGENT = "nature-deck/0.1"
TIMEOUT = 60
BACKOFF_BASE = 2
RETRY_AFTER_MAX = 120  # secondes : une attente demandée par le serveur, plafonnée


class NetworkError(Exception):
    """Levée quand une requête échoue après épuisement des reprises."""


class MissingFixture(Exception):
    """Levée quand la réponse demandée n'a pas été enregistrée."""

    def __init__(self, url: str):
        super().__init__(f"Réponse non enregistrée pour {url}")
        self.url = url


class Transport(Protocol):
    def get_json(
        self,
        url: str,
        params: Mapping[str, str | int] | None = None,
        headers: Mapping[str, str] | None = None,
        retries: int | None = None,
    ) -> Any: ...

    def head(self, url: str) -> int:
        """Code HTTP, 0 si injoignable."""
        ...

    def get_status(self, url: str) -> int:
        """Code HTTP d'un GET (pour les sites qui refusent HEAD), 0 si injoignable."""
        ...


def fixture_key(url: str, params: Mapping | None) -> str:
    query = urllib.parse.urlencode(sorted((params or {}).items()))
    return hashlib.sha256(f"{url}?{query}".encode()).hexdigest()[:16]


def _head_key(url: str) -> str:
    return fixture_key("HEAD " + url, None)


def _status_key(url: str) -> str:
    return fixture_key("GET-STATUS " + url, None)


def _retry_after(error: BaseException) -> float:
    """Attente demandée par l'en-tête Retry-After (en secondes), plafonnée ; 0 si absente."""
    if not isinstance(error, urllib.error.HTTPError) or error.headers is None:
        return 0
    value = error.headers.get("Retry-After", "")
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return 0
    return min(max(seconds, 0), RETRY_AFTER_MAX)


def _retryable(error: BaseException) -> bool:
    if isinstance(error, urllib.error.HTTPError):
        return error.code == 429 or error.code >= 500
    return isinstance(
        error, urllib.error.URLError | TimeoutError | ConnectionError | http.client.HTTPException
    )


class LiveTransport:
    def __init__(
        self,
        per_minute: int = 45,
        retries: int = 5,
        sleep: Callable[[float], None] = time.sleep,
        opener=urllib.request.urlopen,
        now: Callable[[], float] = time.monotonic,
    ):
        self._interval = 60 / per_minute
        self._retries = retries
        self._sleep = sleep
        self._opener = opener
        self._now = now
        self._last: float | None = None

    def _wait_turn(self) -> None:
        if self._last is not None:
            remaining = self._last + self._interval - self._now()
            if remaining > 0:
                self._sleep(remaining)
        self._last = self._now()

    def _send(
        self,
        request: urllib.request.Request,
        read: Callable[[Any], Any],
        retries: int | None = None,
    ) -> Any:
        retries = self._retries if retries is None else retries
        for attempt in range(retries + 1):
            self._wait_turn()
            try:
                with self._opener(request, timeout=TIMEOUT) as response:
                    return read(response)
            except ValueError as error:  # corps qui n'est pas du JSON valide
                raise NetworkError(f"{request.full_url} : réponse illisible ({error})") from error
            except (
                urllib.error.URLError,
                TimeoutError,
                ConnectionError,
                http.client.HTTPException,  # dont IncompleteRead : corps tronqué
            ) as error:
                if not _retryable(error) or attempt == retries:
                    raise NetworkError(f"{request.full_url} : {error}") from error
                self._sleep(max(BACKOFF_BASE * 2**attempt, _retry_after(error)))
        raise AssertionError("unreachable")

    def get_json(
        self,
        url: str,
        params: Mapping[str, str | int] | None = None,
        headers: Mapping[str, str] | None = None,
        retries: int | None = None,
    ) -> Any:
        if params:
            url = f"{url}?{urllib.parse.urlencode(sorted(params.items()))}"
        request = urllib.request.Request(url, headers={**(headers or {}), "User-Agent": USER_AGENT})
        return self._send(request, json.load, retries)

    def head(self, url: str) -> int:
        return self._status(url, "HEAD")

    def get_status(self, url: str) -> int:
        return self._status(url, "GET")

    def _status(self, url: str, method: str) -> int:
        request = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})
        try:
            return self._send(request, lambda response: response.getcode())
        except NetworkError as error:
            cause = error.__cause__
            if isinstance(cause, urllib.error.HTTPError) and not _retryable(cause):
                return cause.code
            return 0


class RecordedTransport:
    def __init__(self, directory: Path):
        self._directory = Path(directory)

    def _load(self, key: str, url: str) -> dict:
        path = self._directory / f"{key}.json"
        if not path.exists():
            raise MissingFixture(url)
        return json.loads(path.read_text(encoding="utf-8"))

    def get_json(
        self,
        url: str,
        params: Mapping[str, str | int] | None = None,
        headers: Mapping[str, str] | None = None,
        retries: int | None = None,
    ) -> Any:
        return self._load(fixture_key(url, params), url)["response"]

    def head(self, url: str) -> int:
        return self._load(_head_key(url), url)["status"]

    def get_status(self, url: str) -> int:
        return self._load(_status_key(url), url)["status"]


class RecordingTransport:
    def __init__(self, live: Transport, directory: Path):
        self._live = live
        self._directory = Path(directory)

    def _save(self, key: str, record: dict) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        text = json.dumps(record, ensure_ascii=False, indent=1, sort_keys=True)
        (self._directory / f"{key}.json").write_text(text + "\n", encoding="utf-8")

    def get_json(
        self,
        url: str,
        params: Mapping[str, str | int] | None = None,
        headers: Mapping[str, str] | None = None,
        retries: int | None = None,
    ) -> Any:
        response = self._live.get_json(url, params, headers, retries)
        record = {"url": url, "params": dict(params or {}), "response": response}
        self._save(fixture_key(url, params), record)
        return response

    def head(self, url: str) -> int:
        status = self._live.head(url)
        self._save(_head_key(url), {"url": url, "status": status})
        return status

    def get_status(self, url: str) -> int:
        status = self._live.get_status(url)
        self._save(_status_key(url), {"url": url, "status": status})
        return status
