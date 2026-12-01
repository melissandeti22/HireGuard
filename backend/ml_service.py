# Model inference & explainability service with Windows App Control SHAP fallback.

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import joblib
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from shared.feature_extractor import FeatureExtractor  # noqa: E402
from shared.feature_schema import FEATURE_METADATA, FEATURE_NAMES  # noqa: E402

try:
    import shap  # type: ignore

    HAS_SHAP = True
except ImportError:
    HAS_SHAP = False


class HireGuardMLService:
    # Loads serialized Random Forest artifacts and executes real-time stylometric scoring.

    def __init__(self, model_dir: str | Path) -> None:
        self.model_dir = Path(model_dir)
        self.model_path = self.model_dir / "random_forest_model.joblib"
        self.metadata_path = self.model_dir / "model_metadata.json"

        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Trained model artifact not found at {self.model_path}. Run Drop 1 ml.train first."
            )

        self.model = joblib.load(self.model_path)
        self.metadata: Dict[str, Any] = (
            json.loads(self.metadata_path.read_text(encoding="utf-8"))
            if self.metadata_path.exists()
            else {}
        )
        self.model_version = self.metadata.get("model_version", "rf-stylometric-v1")
        self.threshold = float(self.metadata.get("decision_threshold", 0.50))
        self.extractor = FeatureExtractor()

        self.explainer = None
        self.explainer_backend = "gini_directional_fallback"
        if HAS_SHAP:
            try:
                self.explainer = shap.TreeExplainer(self.model)
                self.explainer_backend = "shap_tree_explainer"
            except Exception:
                self.explainer = None
                self.explainer_backend = "gini_directional_fallback"

        self.nfr12_verified = self._verify_reference_samples()

    def _verify_reference_samples(self) -> bool:
        # Verify loaded model reproduces saved NFR-12 reference scores within tolerance.
        refs = self.metadata.get("reference_verification_samples_nfr12", [])
        if not refs:
            return True
        for sample in refs:
            vec = np.asarray([sample["feature_vector"]], dtype=float)
            df_vec = pd.DataFrame(vec, columns=FEATURE_NAMES)
            prob = float(self.model.predict_proba(df_vec)[0, 1])
            if abs(prob - float(sample["expected_tree_vote_score"])) > 1e-4:
                return False
        return True

    def _extract_feature_dict(self, full_text: str) -> Dict[str, float]:
        if hasattr(self.extractor, "build_vector"):
            raw = self.extractor.build_vector(full_text, enforce_bounds=False)
        elif hasattr(self.extractor, "extract_features"):
            raw = self.extractor.extract_features(full_text)
        else:
            raise AttributeError("FeatureExtractor must expose build_vector() or extract_features().")
        return {name: float(raw.get(name, 0.0)) for name in FEATURE_NAMES}

    @staticmethod
    def _format_plain_explanation(fname: str, label: str, val: float, increases_risk: bool) -> str:
        direction_phrase = "pushed the score toward Fraudulent" if increases_risk else "supported a Legitimate verdict"
        if fname == "free_email_flag":
            state = "uses a personal free email domain (e.g., Gmail/Yahoo)" if val >= 0.5 else "uses no free personal webmail address"
            return f"Posting {state}, which {direction_phrase}."
        if fname == "vague_promising_freq":
            return f"Vague/hype lure density is {val:.2f}%, which {direction_phrase}."
        if fname == "imperative_freq":
            return f"{val:.1f}% of sentences start with direct action commands, which {direction_phrase}."
        if fname == "exclamation_density":
            return f"Exclamation density is {val:.2f} per 100 chars, which {direction_phrase}."
        if fname == "capitalization_ratio":
            return f"ALL-CAPS character ratio is {val * 100:.1f}%, which {direction_phrase}."
        return f"{label} measured {val:.2f}, which {direction_phrase}."

    def _compute_contributions(self, df_row: pd.DataFrame, feat_dict: Dict[str, float]) -> List[Dict[str, Any]]:
        contributions: List[Dict[str, Any]] = []
        if self.explainer is not None:
            try:
                shap_vals = self.explainer.shap_values(df_row)
                if isinstance(shap_vals, list):
                    vals = np.asarray(shap_vals[1])[0]
                elif getattr(shap_vals, "ndim", 2) == 3:
                    vals = np.asarray(shap_vals[0, :, 1])
                else:
                    vals = np.asarray(shap_vals)[0]

                for idx, fname in enumerate(FEATURE_NAMES):
                    meta = FEATURE_METADATA.get(fname, {})
                    contributions.append(
                        {
                            "feature": fname,
                            "label": meta.get("label", fname),
                            "value": round(feat_dict[fname], 4),
                            "impact": round(float(vals[idx]), 4),
                            "direction": "increases_risk" if vals[idx] > 0 else "decreases_risk",
                            "explanation": self._format_plain_explanation(fname, meta.get("label", fname), feat_dict[fname], bool(vals[idx] > 0)),
                        }
                    )
                contributions.sort(key=lambda x: abs(x["impact"]), reverse=True)
                return contributions[:5]
            except Exception:
                pass

        importances = getattr(self.model, "feature_importances_", np.ones(len(FEATURE_NAMES)) / len(FEATURE_NAMES))
        for idx, fname in enumerate(FEATURE_NAMES):
            meta = FEATURE_METADATA.get(fname, {})
            val = feat_dict[fname]
            weight = float(importances[idx])
            signed_impact = weight * (1.0 if val > 0 else -0.25)
            contributions.append(
                {
                    "feature": fname,
                    "label": meta.get("label", fname),
                    "value": round(val, 4),
                    "impact": round(signed_impact, 4),
                    "direction": "increases_risk" if signed_impact > 0 else "decreases_risk",
                    "explanation": self._format_plain_explanation(fname, meta.get("label", fname), val, bool(signed_impact > 0)),
                }
            )
        contributions.sort(key=lambda x: abs(x["impact"]), reverse=True)
        return contributions[:5]

    def analyze_posting(
        self,
        title: str = "",
        description: str = "",
        requirements: str = "",
        benefits: str = "",
        company_profile: str = "",
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        combined_text = "\n".join(
            part.strip()
            for part in [title, description, requirements, benefits, company_profile]
            if part and part.strip()
        )
        feat_dict = self._extract_feature_dict(combined_text)
        df_row = pd.DataFrame([[feat_dict[f] for f in FEATURE_NAMES]], columns=FEATURE_NAMES)

        fraud_score = float(self.model.predict_proba(df_row)[0, 1])
        is_fraud = fraud_score >= self.threshold
        verdict = "Fraudulent" if is_fraud else "Legitimate"
        if fraud_score >= 0.70:
            risk_band = "High"
        elif fraud_score >= self.threshold:
            risk_band = "Moderate"
        else:
            risk_band = "Low"

        top_indicators = self._compute_contributions(df_row, feat_dict)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        return {
            "fraud_score": round(fraud_score, 4),
            "verdict": verdict,
            "risk_band": risk_band,
            "decision_threshold": self.threshold,
            "feature_vector": {k: round(v, 4) for k, v in feat_dict.items()},
            "top_indicators": top_indicators,
            "explainer_backend": self.explainer_backend,
            "model_version": self.model_version,
            "inference_ms": round(elapsed_ms, 2),
        }
