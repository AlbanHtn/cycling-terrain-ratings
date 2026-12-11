"""Collecting English Wikipedia pages of past seasons through the MediaWiki API, and of the test
season only when asked for by itself.

Pages are asked by exact title, never searched: a search returns pages of other seasons and race
pages that list every past winner.
"""

import gzip
import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

API = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "cycling-ratings/0.1 (https://github.com/AlbanHtn/cycling-terrain-ratings)"
CACHE = Path("data/raw/wikipedia")
SEASONS = range(2010, 2021)
# never mixed with the past seasons: see docs/decisions.md, "How the 2021 pages are taken"
TEST_SEASON_PAGES = range(2021, 2022)
CACHE_2021 = Path("data/raw/wikipedia_2021")
BATCH = 50
ATTEMPTS = 5
# Errors the API answers while it asks the client to wait.
WAIT_CODES = ("maxlag", "ratelimited", "readonly")


class ForbiddenTitleError(Exception):
    """A title that does not start with a past season."""


class CacheError(Exception):
    """A cached page is not the one that was downloaded."""


class Busy(Exception):
    def __init__(self, retry_after: float | None):
        super().__init__("Wikipedia asked to wait")
        self.retry_after = retry_after


@dataclass(frozen=True)
class Page:
    title: str
    revid: int
    text: str


def season_of(title: str) -> int | None:
    """The year a title starts with; the second one for a season over two years."""
    match = re.match(r"(20\d\d)(?:[–-](\d\d))? ", title)
    if not match:
        return None
    return int("20" + match[2]) if match[2] else int(match[1])


class Client:
    """One request at a time, with a pause before each."""

    def __init__(
        self,
        send: Callable[[dict], dict],
        pause: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.send = send
        self.pause = pause
        self.sleep = sleep

    def query(self, params: dict) -> Iterator[dict]:
        answer = self._ask(params)
        yield answer
        while "continue" in answer:
            answer = self._ask({**params, **answer["continue"]})
            yield answer

    def _ask(self, params: dict) -> dict:
        for attempt in range(ATTEMPTS):
            self.sleep(self.pause)
            try:
                return self.send(params)
            except Busy as busy:
                if attempt == ATTEMPTS - 1:
                    raise
                self.sleep(busy.retry_after or 5 * 2**attempt)
        raise AssertionError("unreachable")


def http_send(params: dict) -> dict:
    query = urllib.parse.urlencode(
        {"action": "query", "format": "json", "formatversion": 2, "maxlag": 5, **params}
    )
    request = urllib.request.Request(
        f"{API}?{query}", headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read()
            if response.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            retry_after = response.headers.get("Retry-After")
    except urllib.error.HTTPError as error:
        if error.code == 429 or error.code >= 500:
            raise Busy(_seconds(error.headers.get("Retry-After"))) from error
        raise
    answer = json.loads(body)
    if "error" in answer:
        if answer["error"]["code"] in WAIT_CODES:
            raise Busy(_seconds(retry_after))
        raise RuntimeError(f"API error: {answer['error']}")
    return answer


def _seconds(header: str | None) -> float | None:
    return float(header) if header and header.isdigit() else None


def _batches(items: list) -> Iterator[list]:
    for start in range(0, len(items), BATCH):
        yield items[start : start + BATCH]


def _resolve(client: Client, titles: list[str]) -> dict[str, str]:
    """The page behind each title that has one, redirects followed, without any content."""
    found = {}
    for batch in _batches(titles):
        names = {title: title for title in batch}
        existing = set()
        for answer in client.query({"prop": "info", "redirects": 1, "titles": "|".join(batch)}):
            query = answer["query"]
            for step in ("normalized", "redirects"):
                moves = {move["from"]: move["to"] for move in query.get(step, [])}
                names = {title: moves.get(name, name) for title, name in names.items()}
            existing |= {
                page["title"]
                for page in query.get("pages", [])
                if not page.get("missing") and not page.get("invalid")
            }
        found |= {title: name for title, name in names.items() if name in existing}
    return found


def _revisions(client: Client, key: str, values: list[str]) -> Iterator[Page]:
    for batch in _batches(values):
        params = {
            "prop": "revisions",
            "rvprop": "ids|timestamp|content",
            "rvslots": "main",
            key: "|".join(batch),
        }
        for answer in client.query(params):
            for page in answer["query"].get("pages", []):
                for revision in page.get("revisions", []):
                    text = revision["slots"]["main"]["content"]
                    yield Page(page["title"], revision["revid"], text)


def _read_manifest(cache: Path) -> dict:
    path = cache / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _write_manifest(cache: Path, manifest: dict) -> None:
    text = json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True)
    (cache / "manifest.json").write_text(text, encoding="utf-8")


def _store(cache: Path, page: Page) -> dict:
    data = page.text.encode()
    (cache / "pages").mkdir(parents=True, exist_ok=True)
    (cache / "pages" / f"{page.revid}.wiki").write_bytes(data)
    return {
        "title": page.title,
        "revid": page.revid,
        "sha256": hashlib.sha256(data).hexdigest(),
        "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def _load(cache: Path, entry: dict) -> Page:
    data = (cache / "pages" / f"{entry['revid']}.wiki").read_bytes()
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise CacheError(f"{entry['title']}: the cached revision {entry['revid']} was modified")
    return Page(entry["title"], entry["revid"], data.decode())


def collect(
    titles: list[str],
    client: Client,
    cache: Path = CACHE,
    pins: dict[str, int | None] | None = None,
    seasons: range = SEASONS,
) -> dict[str, Page | None]:
    """The page of each title, None where there is none. `pins` fixes the revision of a title
    already collected once, or records that it had no page."""
    forbidden = [title for title in titles if season_of(title) not in seasons]
    if forbidden:
        raise ForbiddenTitleError(", ".join(forbidden))
    pins = pins or {}
    cache.mkdir(parents=True, exist_ok=True)
    manifest = _read_manifest(cache)
    wanted = [title for title in dict.fromkeys(titles) if title not in manifest]

    manifest |= {title: None for title in wanted if title in pins and pins[title] is None}
    pinned = {}
    for title in wanted:
        if pins.get(title):
            pinned.setdefault(pins[title], []).append(title)
    for page in _revisions(client, "revids", [str(revid) for revid in pinned]):
        entry = _store(cache, page)
        manifest |= {title: entry for title in pinned[page.revid]}
    _write_manifest(cache, manifest)

    unpinned = [title for title in wanted if title not in pins]
    targets = {
        title: target
        for title, target in _resolve(client, unpinned).items()
        if season_of(target) == season_of(title)
    }
    manifest |= {title: None for title in unpinned if title not in targets}
    for page in _revisions(client, "titles", sorted(set(targets.values()))):
        entry = _store(cache, page)
        manifest |= {title: entry for title, target in targets.items() if target == page.title}
        _write_manifest(cache, manifest)
    _write_manifest(cache, manifest)

    return {title: _load(cache, manifest[title]) if manifest[title] else None for title in titles}


def collect_before(
    wanted: list[tuple[str, date]],
    client: Client,
    cache: Path = CACHE / "before_start",
    seasons: range = SEASONS,
) -> dict[tuple[str, date], Page | None]:
    """The last revision of each page written before a day, None where there is none."""
    forbidden = [title for title, _ in wanted if season_of(title) not in seasons]
    if forbidden:
        raise ForbiddenTitleError(", ".join(forbidden))
    cache.mkdir(parents=True, exist_ok=True)
    manifest = _read_manifest(cache)
    found = {}
    for title, day in wanted:
        key = f"{title}|{day.isoformat()}"
        if key not in manifest:
            params = {
                "prop": "revisions",
                "rvprop": "ids|timestamp|content",
                "rvslots": "main",
                "titles": title,
                "rvstart": f"{day - timedelta(days=1)}T23:59:59Z",
                "rvdir": "older",
                "rvlimit": 1,
            }
            # the first answer only: following it would walk back through the whole history
            answer = next(client.query(params))
            revisions = answer["query"]["pages"][0].get("revisions", [])
            manifest[key] = None
            if revisions:
                text = revisions[0]["slots"]["main"]["content"]
                manifest[key] = _store(cache, Page(title, revisions[0]["revid"], text))
            _write_manifest(cache, manifest)
        found[title, day] = _load(cache, manifest[key]) if manifest[key] else None
    return found
