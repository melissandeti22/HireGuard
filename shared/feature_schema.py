"""Single source of truth for HireGuard's 12 ordered stylometric features.

Aligned with Section 2.6 (Conceptual Framework), Section 3.2.2 (Data Processing),
FR-07, DR-09, and the PostgreSQL `feature_vectors` logical schema.
"""

from __future__ import annotations

from typing import Dict, List

SCHEMA_VERSION = "1.0.0"

# Fixed, versioned, ordered list of 12 stylometric & source-traceability features
FEATURE_NAMES: List[str] = [
    # 1. Lexical Features
    "ttr",
    "avg_word_length",
    "hapax_legomena_ratio",
    "vague_promising_freq",
    # 2. Syntactic Features
    "avg_sentence_len",
    "sentence_len_variance",
    "imperative_freq",
    # 3. Punctuation & Formatting Features (computed pre-lowercasing per DR-08)
    "exclamation_density",
    "capitalization_ratio",
    "free_email_flag",
    # 4. Readability Features
    "flesch_kincaid",
    "gunning_fog",
]

FEATURE_METADATA: Dict[str, Dict[str, str]] = {
    "ttr": {
        "category": "Lexical",
        "label": "Type-Token Ratio (TTR)",
        "description": "Ratio of unique words to total words; lower values indicate repetitive, generic scam templates.",
    },
    "avg_word_length": {
        "category": "Lexical",
        "label": "Average Word Length",
        "description": "Mean character length of words, reflecting professional vs. simplistic vocabulary.",
    },
    "hapax_legomena_ratio": {
        "category": "Lexical",
        "label": "Hapax Legomena Ratio",
        "description": "Proportion of words appearing only once, measuring vocabulary specificity.",
    },
    "vague_promising_freq": {
        "category": "Lexical",
        "label": "Vague / Over-Promising Vocabulary",
        "description": "Percentage of words matching high-hype or financial-lure terms (e.g., urgent, guaranteed, easy money, upfront fee).",
    },
    "avg_sentence_len": {
        "category": "Syntactic",
        "label": "Average Sentence Length",
        "description": "Mean number of words per sentence; deceptive postings often use short, punchy hype lines.",
    },
    "sentence_len_variance": {
        "category": "Syntactic",
        "label": "Sentence Length Variance",
        "description": "Variance in word counts across sentences, capturing structural uniformity vs. natural prose.",
    },
    "imperative_freq": {
        "category": "Syntactic",
        "label": "Imperative Construction Frequency",
        "description": "Proportion of sentences starting with direct action commands (e.g., 'Apply now', 'Send', 'Contact', 'Join').",
    },
    "exclamation_density": {
        "category": "Punctuation & Formatting",
        "label": "Exclamation Mark Density",
        "description": "Exclamation marks per 100 characters, measuring sensationalist urgency.",
    },
    "capitalization_ratio": {
        "category": "Punctuation & Formatting",
        "label": "Capitalization Ratio",
        "description": "Proportion of alphabetic characters in ALL CAPS.",
    },
    "free_email_flag": {
        "category": "Source Traceability",
        "label": "Free Email Provider Indicator",
        "description": "1 if a personal webmail address (Gmail, Yahoo, Outlook, etc.) is present; 0 otherwise.",
    },
    "flesch_kincaid": {
        "category": "Readability",
        "label": "Flesch-Kincaid Grade Level",
        "description": "Readability grade score based on sentence length and syllable complexity.",
    },
    "gunning_fog": {
        "category": "Readability",
        "label": "Gunning Fog Index",
        "description": "Estimated years of formal education needed to understand the posting text.",
    },
}

assert len(FEATURE_NAMES) == 12, f"Expected 12 stylometric features, got {len(FEATURE_NAMES)}"
assert set(FEATURE_NAMES) == set(FEATURE_METADATA.keys()), "FEATURE_NAMES and FEATURE_METADATA mismatch"
