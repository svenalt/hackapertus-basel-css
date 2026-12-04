"""The curated knowledge base: one Markdown file per fact in kb/, with a source.

The whole knowledge base goes into the system prompt instead of being searched
per question: it is small (a few thousand tokens), the gateway caches the
unchanged prompt prefix, and nothing can be missed by a retrieval step that
fails on a dialect transcript or a French question about German text. Apertus
cites entries by a short label (Q1, Q2, ...), which costs fewer output tokens
than the ids; only labels that exist become sources in the answer.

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

REQUIRED = ("id", "title", "source", "url", "stand")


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


def labels() -> dict[str, Entry]:
    """Q1, Q2, ... in file order: what the model cites instead of the long ids."""
    return {f"Q{number}": entry for number, entry in enumerate(entries().values(), start=1)}


def render() -> str:
    """The knowledge base as prompt text, one block per entry, label in brackets."""
    return "\n\n".join(
        f"[{label}] {entry.title} (Quelle: {entry.source}, Stand {entry.stand})\n{entry.text}"
        for label, entry in labels().items()
    )


def topics() -> str:
    """The titles of the entries, one per line: what the knowledge base covers, for the scope step."""
    return "\n".join(f"- {entry.title}" for entry in entries().values())


def corpus() -> str:
    """Everything the entries say, without labels: the numbers an answer may name."""
    return "\n".join(f"{entry.title} {entry.source} {entry.text}" for entry in entries().values())
