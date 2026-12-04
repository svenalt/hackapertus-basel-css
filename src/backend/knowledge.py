"""The curated knowledge base: one Markdown file per fact in kb/, with a source.

The whole knowledge base goes into the system prompt instead of being searched
per question: it is small (a few thousand tokens), the gateway caches the
unchanged prompt prefix, and nothing can be missed by a retrieval step that
fails on a dialect transcript or a French question about German text. Apertus
cites entries by their id, which names the topic (selbstbehalt-hoechstbetrag);
only ids that exist become sources in the answer. The entries had numbered
labels before (Q1, Q2, ...), and the model then cited the first two in that
order in 19 of 150 evaluation runs, whatever the question was about; with ids
in 1 of 150.

File format (kb/<id>.md):

    ---
    id: selbstbehalt-hoechstbetrag
    title: Höchstbetrag des Selbstbehalts
    source: KVV Art. 103 Abs. 2
    url: https://...           (German page)
    url_fr: https://...        (optional, French page; also url_it, url_en)
    stand: 2026
    ---
    Text of the entry, in German, a few sentences.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from urllib.parse import urlparse

REQUIRED = ("id", "title", "source", "url", "stand")


# Who publishes the page an entry links to, in the languages of the answers: the name an
# answer gives as its source and the label of the link in the app. By host; for the
# federal law collection (fedlex) by the number of the law in the path.
PUBLISHERS = {
    "bag.admin.ch": {
        "de": "Bundesamt für Gesundheit",
        "fr": "Office fédéral de la santé publique",
        "it": "Ufficio federale della sanità pubblica",
        "en": "Federal Office of Public Health",
    },
    "priminfo.admin.ch": {
        "de": "Priminfo (Prämienrechner des Bundes)",
        "fr": "Priminfo (calculateur de primes de la Confédération)",
        "it": "Priminfo (calcolatore dei premi della Confederazione)",
        "en": "Priminfo (federal premium calculator)",
    },
    "ch.ch": {
        "de": "ch.ch (Portal der Schweizer Behörden)",
        "fr": "ch.ch (portail des autorités suisses)",
        "it": "ch.ch (portale delle autorità svizzere)",
        "en": "ch.ch (portal of the Swiss authorities)",
    },
    "css.ch": {"de": "CSS", "fr": "CSS", "it": "CSS", "en": "CSS"},
    "fedlex.admin.ch/eli/cc/1995/1328_1328_1328": {
        "de": "Krankenversicherungsgesetz (KVG)",
        "fr": "Loi sur l'assurance-maladie (LAMal)",
        "it": "Legge sull'assicurazione malattie (LAMal)",
        "en": "Health Insurance Act (KVG)",
    },
    "fedlex.admin.ch/eli/cc/1995/3867_3867_3867": {
        "de": "Verordnung über die Krankenversicherung (KVV)",
        "fr": "Ordonnance sur l'assurance-maladie (OAMal)",
        "it": "Ordinanza sull'assicurazione malattie (OAMal)",
        "en": "Health Insurance Ordinance (KVV)",
    },
    "fedlex.admin.ch/eli/cc/1995/4964_4964_4964": {
        "de": "Krankenpflege-Leistungsverordnung (KLV)",
        "fr": "Ordonnance sur les prestations de l'assurance des soins (OPAS)",
        "it": "Ordinanza sulle prestazioni (OPre)",
        "en": "Healthcare Benefits Ordinance (KLV)",
    },
}


def publisher(url: str, language: str | None) -> str:
    """Who publishes the page, in the language of the answer; the host for a page of nobody listed."""
    parsed = urlparse(url)
    host = (parsed.hostname or url).removeprefix("www.")
    names = next((names for prefix, names in PUBLISHERS.items() if f"{host}{parsed.path}".startswith(prefix)), None)
    return names.get(language or "de", names["de"]) if names else host


@dataclass(frozen=True)
class Entry:
    id: str
    title: str
    source: str
    url: str
    stand: str
    text: str
    urls: dict[str, str] = field(default_factory=dict)

    def url_for(self, language: str | None) -> str:
        """The page in the language of the question, if the entry has one."""
        return self.urls.get(language or "", self.url)

    def publisher(self, language: str | None) -> str:
        """Who publishes the page url_for links to, named in that language."""
        return publisher(self.url_for(language), language)

    def excerpt(self, limit: int = 300) -> str:
        if len(self.text) <= limit:
            return self.text
        return self.text[:limit].rsplit(" ", 1)[0] + " …"


def parse(path: Path) -> Entry:
    raw = path.read_text(encoding="utf-8")
    _, header, body = raw.split("---", 2)
    meta = {}
    for line in header.strip().splitlines():
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip()
    missing = [key for key in REQUIRED if not meta.get(key)]
    if missing:
        raise ValueError(f"{path.name}: missing {', '.join(missing)}")
    if meta["id"] != path.stem:
        raise ValueError(f"{path.name}: id '{meta['id']}' does not match the file name")
    urls = {key.removeprefix("url_"): value for key, value in meta.items() if key.startswith("url_")}
    text = " ".join(body.split())
    return Entry(meta["id"], meta["title"], meta["source"], meta["url"], meta["stand"], text, urls)


@cache
def entries() -> dict[str, Entry]:
    directory = Path(os.environ.get("KB_DIR", Path(__file__).parent / "kb"))
    loaded = [parse(path) for path in sorted(directory.glob("*.md")) if path.name != "README.md"]
    if not loaded:
        raise RuntimeError(f"knowledge base is empty: no .md files in {directory}")
    return {entry.id: entry for entry in loaded}


def render() -> str:
    """The knowledge base as prompt text, one block per entry, its id in brackets."""
    return "\n\n".join(
        f"[{entry.id}] {entry.title} (Quelle: {entry.source}, Stand {entry.stand})\n{entry.text}"
        for entry in entries().values()
    )


def topics() -> str:
    """The titles of the entries, one per line: what the knowledge base covers, for the scope step."""
    return "\n".join(f"- {entry.title}" for entry in entries().values())


def corpus() -> str:
    """Everything the entries say, without labels: the numbers an answer may name."""
    return "\n".join(f"{entry.title} {entry.source} {entry.text}" for entry in entries().values())
