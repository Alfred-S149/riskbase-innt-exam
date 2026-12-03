"""Finding text, numbers and dates in PDF pages. Pure functions, no AI."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date

from rapidfuzz import fuzz

# A page with less text than this, and an image on it, is treated as a scan without a text layer.
MIN_TEXT_CHARS = 40
# Very short quotes match by accident, so they must match exactly.
MIN_FUZZY_QUOTE_CHARS = 25

# ─── Text ────────────────────────────────────────────────────────────────────

_DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−"), "-")
_QUOTES = {**dict.fromkeys(map(ord, "“”„‟«»"), '"'), **dict.fromkeys(map(ord, "‘’‚‛"), "'")}
_SOFT_HYPHEN = "­"
_LINE_BREAK_HYPHENATION = re.compile(r"(\w)-\s*\n\s*(\w)")  # "kommune-\nplan" → "kommuneplan"
_WHITESPACE = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Lowercase, with dashes, quotes and spacing unified and PDF hyphenation undone."""
    text = unicodedata.normalize("NFKC", text).translate(_DASHES).translate(_QUOTES).replace(_SOFT_HYPHEN, "")
    text = _LINE_BREAK_HYPHENATION.sub(r"\1\2", text)
    return _WHITESPACE.sub(" ", text).strip().lower()


@dataclass
class DocumentText:
    """Normalised text per page (index 0 = page 1)."""

    pages: list[str]
    scanned: list[bool] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.scanned:
            self.scanned = [len(page) < MIN_TEXT_CHARS for page in self.pages]

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def has_scanned_pages(self) -> bool:
        return any(self.scanned)

    def is_scanned(self, page: int) -> bool:
        return 1 <= page <= self.page_count and self.scanned[page - 1]


def read_pdf_text(pdf: bytes) -> DocumentText:
    """The text layer of each page. No OCR: scanned pages come back (nearly) empty."""
    import pymupdf  # heavy import, only needed when real PDFs are read

    pages, scanned = [], []
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        for page in doc:
            text = normalize(page.get_text("text"))
            pages.append(text)
            scanned.append(len(text) < MIN_TEXT_CHARS and bool(page.get_images()))
    return DocumentText(pages=pages, scanned=scanned)


# ─── Quotes ──────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class QuoteMatch:
    # True = found; None = not checkable (could be on a scanned page); False = not found.
    verified: bool | None
    page: int | None
    score: float


def match_score(quote: str, page_text: str) -> float:
    if not quote or not page_text:
        return 0.0
    if quote in page_text:
        return 100.0
    if len(quote) < MIN_FUZZY_QUOTE_CHARS:
        return 0.0
    return float(fuzz.partial_ratio(quote, page_text))


def find_quote(quote: str, cited_page: int, doc: DocumentText, threshold: float) -> QuoteMatch:
    """Looks for the quote on the cited page first, then on the others (models are often a page off)."""
    needle = normalize(quote).strip(" .\"'")
    if not needle:
        return QuoteMatch(verified=False, page=None, score=0.0)

    best_page, best_score = None, 0.0
    for page in _pages_starting_with(cited_page, doc.page_count):
        score = match_score(needle, doc.pages[page - 1])
        if score > best_score:
            best_page, best_score = page, score
        if score == 100.0:
            break

    if best_score >= threshold:
        return QuoteMatch(verified=True, page=best_page, score=best_score)
    if doc.has_scanned_pages:
        page = cited_page if doc.is_scanned(cited_page) else None
        return QuoteMatch(verified=None, page=page, score=best_score)
    return QuoteMatch(verified=False, page=None, score=best_score)


def _pages_starting_with(first: int, page_count: int) -> list[int]:
    rest = [p for p in range(1, page_count + 1) if p != first]
    return [first, *rest] if 1 <= first <= page_count else rest


# ─── Numbers ─────────────────────────────────────────────────────────────────

_NUMBER = re.compile(
    r"(?<![\w.,])(\d{1,3}(?:[.\s]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)"  # 12.500.000 | 12,5 | 1240
    r"(\s*(?:mio|mia|million|milliard|mill)\.?)?"  # optional scale word
)
_SCALE = {"mio": 1e6, "mill": 1e6, "million": 1e6, "mia": 1e9, "milliard": 1e9}


def numbers_in(text: str) -> set[float]:
    """Every number the text could mean, reading both Danish (1.250,5) and English (1,250.5) notation."""
    found: set[float] = set()
    for raw, scale_word in _NUMBER.findall(text):
        scale = _SCALE.get(scale_word.strip(" .").lower(), 1.0)
        digits = raw.replace(" ", "")
        for reading in (digits.replace(".", "").replace(",", "."), digits.replace(",", "")):
            try:
                value = float(reading)
            except ValueError:
                continue
            found.update({value, value * scale})
    return found


def contains_number(text: str, value: float) -> bool:
    return any(abs(value - n) <= max(1e-6, abs(value) * 1e-9) for n in numbers_in(text))


# ─── Dates ───────────────────────────────────────────────────────────────────

_MONTHS = {
    "januar": 1, "january": 1, "jan": 1, "februar": 2, "february": 2, "feb": 2, "marts": 3, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "maj": 5, "may": 5, "juni": 6, "june": 6, "jun": 6, "juli": 7, "july": 7, "jul": 7,
    "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9, "oktober": 10, "october": 10, "okt": 10, "oct": 10,
    "november": 11, "nov": 11, "december": 12, "dec": 12,
}  # fmt: skip
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")  # 2026-09-01
_NUMERIC_DATE = re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})\b")  # 01.09.2026 · 1/9-26
_WRITTEN_DATE = re.compile(r"\b(\d{1,2})\.?\s+([a-zæøå]+)\.?\s+(\d{4})\b")  # 1. september 2026


def dates_in(text: str) -> set[date]:
    candidates = [(int(y), int(m), int(d)) for y, m, d in _ISO_DATE.findall(text)]
    candidates += [(int(y), int(m), int(d)) for d, m, y in _NUMERIC_DATE.findall(text)]
    candidates += [(int(y), _MONTHS[m], int(d)) for d, m, y in _WRITTEN_DATE.findall(text) if m in _MONTHS]

    found: set[date] = set()
    for year, month, day in candidates:
        try:
            found.add(date(year + 2000 if year < 100 else year, month, day))
        except ValueError:
            continue
    return found


def contains_date(text: str, iso_date: str) -> bool:
    try:
        return date.fromisoformat(iso_date) in dates_in(text)
    except ValueError:
        return False
