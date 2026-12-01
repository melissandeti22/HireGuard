"""OOAD FeatureExtractor component for HireGuard.

Computes the 12 stylometric and source-traceability features defined in
Section 2.6, Section 3.2.2, FR-07, DR-08, and DR-09:
1. Lexical: ttr, avg_word_length, hapax_legomena_ratio, vague_promising_freq
2. Syntactic: avg_sentence_len, sentence_len_variance, imperative_freq
3. Punctuation & Formatting (pre-lowercasing per DR-08): exclamation_density,
   capitalization_ratio, free_email_flag
4. Readability: flesch_kincaid, gunning_fog
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Dict, List, Optional

from shared.feature_schema import FEATURE_NAMES, SCHEMA_VERSION
from shared.preprocessor import PreprocessedText, Preprocessor

try:
    import textstat  # type: ignore

    HAS_TEXTSTAT = True
except ImportError:
    HAS_TEXTSTAT = False

# Free webmail providers (Vidros et al., 2017; Naudé et al., 2023)
FREE_EMAIL_RE = re.compile(
    r"[a-zA-Z0-9._%+-]+@(?:gmail|yahoo|hotmail|outlook|live|aol|protonmail|proton|mail|yandex|gmx)\.(?:com|net|org|me|co\.uk)\b",
    re.IGNORECASE,
)

# Vague, over-promising, and recruitment-lure vocabulary (Section 2.2.1, 2.6, 3.2.2)
VAGUE_PROMISING_TERMS = {
    "urgent",
    "urgently",
    "immediate",
    "immediately",
    "guaranteed",
    "attractive",
    "unlimited",
    "easy",
    "quick",
    "fast",
    "daily",
    "weekly",
    "free",
    "bonus",
    "earn",
    "earning",
    "earnings",
    "cash",
    "money",
    "income",
    "profits",
    "deposit",
    "registration",
    "fee",
    "fees",
    "whatsapp",
    "telegram",
    "crypto",
    "bitcoin",
    "usdt",
    "mpesa",
    "till",
    "paybill",
    "slots",
    "hurry",
    "act",
}

VAGUE_PHRASE_RE = re.compile(
    r"\b(?:"
    r"no\s+experience(?:\s+needed|\s+required)?|"
    r"work\s+from\s+home|"
    r"make\s+money|"
    r"easy\s+money|"
    r"quick\s+cash|"
    r"immediate\s+start|"
    r"guaranteed\s+(?:income|pay|earnings)|"
    r"registration\s+fee|"
    r"training\s+fee|"
    r"processing\s+fee|"
    r"upfront\s+(?:fee|payment|deposit)|"
    r"refundable\s+deposit"
    r")\b",
    re.IGNORECASE,
)

# Common imperative verbs opening recruitment call-to-action sentences
IMPERATIVE_STARTERS = {
    "apply",
    "send",
    "submit",
    "contact",
    "call",
    "text",
    "whatsapp",
    "message",
    "inbox",
    "dm",
    "click",
    "visit",
    "join",
    "register",
    "earn",
    "start",
    "act",
    "hurry",
    "grab",
    "secure",
    "book",
    "reserve",
    "pay",
    "remit",
    "fill",
    "complete",
    "forward",
    "email",
    "chat",
}

VOWEL_GROUP_RE = re.compile(r"[aeiouy]+", re.IGNORECASE)


def count_syllables(word: str) -> int:
    """Estimate English syllable count for Flesch-Kincaid and Gunning Fog formulas."""
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    groups = VOWEL_GROUP_RE.findall(w)
    return max(1, len(groups))


class FeatureExtractor:
    """Stateless OOAD FeatureExtractor matching HireGuard Class Diagram (Section 3.5.4)."""

    def __init__(self, preprocessor: Optional[Preprocessor] = None) -> None:
        self.preprocessor = preprocessor or Preprocessor()

    def extract_lexical(self, tokens: List[str], normalized_text: str) -> Dict[str, float]:
        """Compute lexical richness and vague/over-promising vocabulary metrics."""
        n_tokens = len(tokens)
        if n_tokens == 0:
            return {
                "ttr": 0.0,
                "avg_word_length": 0.0,
                "hapax_legomena_ratio": 0.0,
                "vague_promising_freq": 0.0,
            }

        counts = Counter(tokens)
        ttr = len(counts) / n_tokens
        avg_word_len = sum(len(tok) for tok in tokens) / n_tokens
        hapax_count = sum(1 for freq in counts.values() if freq == 1)
        hapax_ratio = hapax_count / n_tokens

        single_hits = sum(1 for tok in tokens if tok in VAGUE_PROMISING_TERMS)
        phrase_hits = len(VAGUE_PHRASE_RE.findall(normalized_text))
        vague_freq = ((single_hits + phrase_hits) / n_tokens) * 100.0

        return {
            "ttr": round(float(ttr), 4),
            "avg_word_length": round(float(avg_word_len), 4),
            "hapax_legomena_ratio": round(float(hapax_ratio), 4),
            "vague_promising_freq": round(float(vague_freq), 4),
        }

    def extract_syntactic(self, sentences: List[str], tokens: List[str]) -> Dict[str, float]:
        """Compute sentence length statistics and imperative sentence frequency."""
        if not sentences:
            n_tok = len(tokens)
            return {
                "avg_sentence_len": float(n_tok),
                "sentence_len_variance": 0.0,
                "imperative_freq": 0.0,
            }

        sent_lengths: List[int] = []
        imperative_count = 0

        for sent in sentences:
            sent_tokens = self.preprocessor.tokenize(sent.lower())
            if not sent_tokens:
                continue
            sent_lengths.append(len(sent_tokens))
            if sent_tokens[0] in IMPERATIVE_STARTERS:
                imperative_count += 1

        if not sent_lengths:
            return {
                "avg_sentence_len": 0.0,
                "sentence_len_variance": 0.0,
                "imperative_freq": 0.0,
            }

        mean_len = sum(sent_lengths) / len(sent_lengths)
        variance = sum((length - mean_len) ** 2 for length in sent_lengths) / len(sent_lengths)
        imperative_freq = (imperative_count / len(sent_lengths)) * 100.0

        return {
            "avg_sentence_len": round(float(mean_len), 4),
            "sentence_len_variance": round(float(variance), 4),
            "imperative_freq": round(float(imperative_freq), 4),
        }

    def extract_punctuation_and_traceability(self, normalized_cased_text: str) -> Dict[str, float]:
        """Compute case, exclamation density, and free email indicator BEFORE lowercasing (DR-08)."""
        total_chars = len(normalized_cased_text)
        excl_count = normalized_cased_text.count("!")
        exclamation_density = (excl_count / total_chars) * 100.0 if total_chars > 0 else 0.0

        alpha_chars = [ch for ch in normalized_cased_text if ch.isalpha()]
        capitalization_ratio = (
            sum(1 for ch in alpha_chars if ch.isupper()) / len(alpha_chars)
            if alpha_chars
            else 0.0
        )

        free_email_flag = 1.0 if FREE_EMAIL_RE.search(normalized_cased_text) else 0.0

        return {
            "exclamation_density": round(float(exclamation_density), 4),
            "capitalization_ratio": round(float(capitalization_ratio), 4),
            "free_email_flag": float(free_email_flag),
        }

    def extract_readability(
        self, normalized_cased_text: str, sentences: List[str], tokens: List[str]
    ) -> Dict[str, float]:
        """Compute Flesch-Kincaid Grade Level and Gunning Fog Index (Section 2.2.1, 3.2.2)."""
        if HAS_TEXTSTAT and len(tokens) >= 5:
            try:
                fk = float(textstat.flesch_kincaid_grade(normalized_cased_text))
                gf = float(textstat.gunning_fog(normalized_cased_text))
                if not (math.isnan(fk) or math.isnan(gf)):
                    return {
                        "flesch_kincaid": round(max(0.0, fk), 4),
                        "gunning_fog": round(max(0.0, gf), 4),
                    }
            except Exception:
                pass

        n_words = max(1, len(tokens))
        n_sents = max(1, len(sentences))
        syllables = sum(count_syllables(tok) for tok in tokens)
        complex_words = sum(1 for tok in tokens if count_syllables(tok) >= 3)

        fk_grade = 0.39 * (n_words / n_sents) + 11.8 * (syllables / n_words) - 15.59
        gunning_fog = 0.4 * ((n_words / n_sents) + 100.0 * (complex_words / n_words))

        return {
            "flesch_kincaid": round(max(0.0, float(fk_grade)), 4),
            "gunning_fog": round(max(0.0, float(gunning_fog)), 4),
        }

    def build_vector(
        self,
        raw_text: str,
        preprocessed: Optional[PreprocessedText] = None,
        enforce_bounds: bool = False,
    ) -> Dict[str, float]:
        """Extract all 12 ordered stylometric features as a dictionary keyed by FEATURE_NAMES."""
        prep = preprocessed or self.preprocessor.process(raw_text, enforce_bounds=enforce_bounds)

        # DR-08: Extract case/punctuation/email features from normalized cased text first
        punct_feats = self.extract_punctuation_and_traceability(prep.normalized_cased_text)
        lexical_feats = self.extract_lexical(prep.tokens, prep.normalized_cased_text)
        syntactic_feats = self.extract_syntactic(prep.sentences, prep.tokens)
        readability_feats = self.extract_readability(
            prep.normalized_cased_text, prep.sentences, prep.tokens
        )

        combined = {
            **lexical_feats,
            **syntactic_feats,
            **punct_feats,
            **readability_feats,
        }
        return {name: float(combined[name]) for name in FEATURE_NAMES}


def extract_stylometric_features(
    title: str = "",
    description: str = "",
    requirements: str = "",
    benefits: str = "",
    company_profile: str = "",
    contact_email: str = "",
) -> Dict[str, float]:
    """Convenience helper assembling job fields (DR-02) and returning the 12-feature vector."""
    parts = [
        (title or "").strip(),
        (description or "").strip(),
        (requirements or "").strip(),
        (benefits or "").strip(),
        (company_profile or "").strip(),
        (contact_email or "").strip(),
    ]
    combined_text = "\n".join(p for p in parts if p)
    extractor = FeatureExtractor()
    return extractor.build_vector(combined_text, enforce_bounds=False)


def features_to_list(features: Dict[str, float]) -> List[float]:
    """Return ordered numeric feature vector matching FEATURE_NAMES (DR-09)."""
    missing = [name for name in FEATURE_NAMES if name not in features]
    if missing:
        raise ValueError(f"Missing required features for schema v{SCHEMA_VERSION}: {missing}")
    return [float(features[name]) for name in FEATURE_NAMES]
