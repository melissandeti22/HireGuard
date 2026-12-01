"""OOAD Preprocessor component for HireGuard.

Implements:
- FR-05: Input validation (non-empty and min/max length bounds)
- FR-06: HTML markup removal and Cyrillic/homoglyph-to-Latin Unicode normalization
- DR-08: Preserves normalized cased/punctuated text before lowercasing/stripping
- DR-11: PII masking (email addresses and phone numbers) for research storage
"""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass
from typing import List, Tuple

MIN_TEXT_LENGTH = 50
MAX_TEXT_LENGTH = 15000

HTML_TAG_RE = re.compile(r"<[^>]+>")
WHITESPACE_RE = re.compile(r"\s+")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
WORD_TOKEN_RE = re.compile(r"\b[a-zA-Z]+(?:['-][a-zA-Z]+)*\b")

EMAIL_MASK_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
PHONE_MASK_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?)?\d{3,4}[\s.-]?\d{3,4}")

# Cyrillic & Greek visual lookalikes -> ASCII Latin equivalents (FR-06)
HOMOGLYPH_TRANSLATION = str.maketrans(
    {
        "\u0430": "a",  # Cyrillic small a
        "\u0435": "e",  # Cyrillic small ie
        "\u0456": "i",  # Cyrillic small byelorussian-ukrainian i
        "\u0458": "j",  # Cyrillic small je
        "\u043e": "o",  # Cyrillic small o
        "\u0440": "p",  # Cyrillic small er
        "\u0441": "c",  # Cyrillic small es
        "\u0455": "s",  # Cyrillic small dze
        "\u0445": "x",  # Cyrillic small ha
        "\u0443": "y",  # Cyrillic small u
        "\u0410": "A",  # Cyrillic capital A
        "\u0412": "B",  # Cyrillic capital Ve
        "\u0421": "C",  # Cyrillic capital Es
        "\u0415": "E",  # Cyrillic capital Ie
        "\u041d": "H",  # Cyrillic capital En
        "\u041a": "K",  # Cyrillic capital Ka
        "\u041c": "M",  # Cyrillic capital Em
        "\u041e": "O",  # Cyrillic capital O
        "\u0420": "P",  # Cyrillic capital Er
        "\u0422": "T",  # Cyrillic capital Te
        "\u0425": "X",  # Cyrillic capital Ha
        "\u03bf": "o",  # Greek small omicron
        "\u03b1": "a",  # Greek small alpha
        "\u03b5": "e",  # Greek small epsilon
    }
)


@dataclass
class PreprocessedText:
    """Container holding both pre-lowercase normalized text (DR-08) and tokenized text."""

    normalized_cased_text: str
    lowercased_clean_text: str
    sentences: List[str]
    tokens: List[str]
    homoglyphs_replaced: int


class Preprocessor:
    """Stateless OOAD Preprocessor matching HireGuard Class Diagram (Section 3.5.4)."""

    def __init__(
        self,
        min_length: int = MIN_TEXT_LENGTH,
        max_length: int = MAX_TEXT_LENGTH,
    ) -> None:
        self.min_length = min_length
        self.max_length = max_length

    def validate(self, raw_text: str) -> Tuple[bool, str]:
        """Validate submission text against FR-05 length boundaries."""
        if raw_text is None or not isinstance(raw_text, str):
            return False, "Job posting text is required."
        stripped = raw_text.strip()
        if not stripped:
            return False, "Job posting text cannot be empty."
        if len(stripped) < self.min_length:
            return (
                False,
                f"Job posting text is too short ({len(stripped)} characters). "
                f"Please enter at least {self.min_length} characters.",
            )
        if len(stripped) > self.max_length:
            return (
                False,
                f"Job posting text exceeds maximum length ({len(stripped)}/{self.max_length} characters).",
            )
        return True, ""

    def remove_html(self, text: str) -> str:
        """Strip HTML entities and markup tags (FR-06)."""
        unescaped = html.unescape(text or "")
        no_tags = HTML_TAG_RE.sub(" ", unescaped)
        return no_tags

    def normalize_unicode_and_homoglyphs(self, text: str) -> Tuple[str, int]:
        """Apply NFKC normalization and map Cyrillic/lookalike homoglyphs to Latin (FR-06)."""
        nfkc = unicodedata.normalize("NFKC", text)
        replaced_count = sum(1 for ch in nfkc if ord(ch) in HOMOGLYPH_TRANSLATION)
        normalized = nfkc.translate(HOMOGLYPH_TRANSLATION)
        return normalized, replaced_count

    def segment_sentences(self, text: str) -> List[str]:
        """Segment text into clean sentences."""
        raw_parts = SENTENCE_SPLIT_RE.split(text.strip())
        return [part.strip() for part in raw_parts if WORD_TOKEN_RE.search(part)]

    def tokenize(self, text: str) -> List[str]:
        """Extract alphabetic word tokens."""
        return WORD_TOKEN_RE.findall(text)

    def process(self, raw_text: str, enforce_bounds: bool = True) -> PreprocessedText:
        """Run full preprocessing pipeline while preserving cased text for DR-08."""
        if enforce_bounds:
            is_valid, err = self.validate(raw_text)
            if not is_valid:
                raise ValueError(err)

        no_html = self.remove_html(raw_text)
        latin_text, homoglyphs_replaced = self.normalize_unicode_and_homoglyphs(no_html)

        # Preserve line breaks for sentence segmentation, standardize horizontal whitespace
        lines = [WHITESPACE_RE.sub(" ", line).strip() for line in latin_text.splitlines()]
        normalized_cased = "\n".join(line for line in lines if line)

        sentences = self.segment_sentences(normalized_cased)
        lowercased_clean = re.sub(r"[^a-z0-9\s'-]", " ", normalized_cased.lower())
        lowercased_clean = WHITESPACE_RE.sub(" ", lowercased_clean).strip()
        tokens = self.tokenize(lowercased_clean)

        return PreprocessedText(
            normalized_cased_text=normalized_cased,
            lowercased_clean_text=lowercased_clean,
            sentences=sentences,
            tokens=tokens,
            homoglyphs_replaced=homoglyphs_replaced,
        )

    @staticmethod
    def mask_pii(text: str) -> str:
        """Mask email addresses and phone numbers after feature extraction (DR-11)."""
        masked = EMAIL_MASK_RE.sub("[EMAIL_MASKED]", text or "")
        masked = PHONE_MASK_RE.sub("[PHONE_MASKED]", masked)
        return masked
