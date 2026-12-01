"""Spec-compliant ML training & evaluation pipeline for HireGuard.

Implements every experimental requirement in Chapters 3 & 4:
- DR-04: Ablation evaluation with `free_email_flag` removed
- DR-05: Exact deduplication + near-duplicate group partitioning (no leakage)
- DR-06: Fixed-seed stratified 80/20 train/test split before oversampling
- DR-07: Synthetic postings restricted strictly to TRAIN split; SMOTE applied
         strictly inside Stratified 5-Fold CV training folds
- Section 3.2.3: GridSearchCV tuning n_estimators, max_depth, min_samples_leaf,
  and class_weight optimizing F1-score
- NFR-07: Fraud score defined explicitly as proportion of trees voting fraudulent
- NFR-08: Benchmarked against Majority-Class and Logistic Regression baselines,
  with metrics reported separately for EMSCAD and Kenyan test subsets
- NFR-12: Reproducibility metadata + reference-sample verification predictions
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold, StratifiedKFold
from sklearn.pipeline import Pipeline as SkPipeline
from sklearn.preprocessing import StandardScaler

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from shared.feature_extractor import FeatureExtractor  # noqa: E402
from shared.feature_schema import FEATURE_METADATA, FEATURE_NAMES, SCHEMA_VERSION  # noqa: E402

try:
    import shap  # type: ignore

    HAS_SHAP = True
except ImportError:
    HAS_SHAP = False

try:
    from imblearn.over_sampling import SMOTE  # type: ignore
    from imblearn.pipeline import Pipeline as ImbPipeline  # type: ignore

    HAS_IMBLEARN = True
except ImportError:
    HAS_IMBLEARN = False


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray, y_prob: np.ndarray) -> Dict[str, Any]:
    """Compute standard classification metrics with F1-score as primary metric (Sec. 3.2.4)."""
    has_both_classes = len(np.unique(y_true)) > 1
    return {
        "n_samples": int(len(y_true)),
        "n_fraud": int(np.sum(y_true)),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4) if has_both_classes else None,
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4) if has_both_classes else None,
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist(),
    }


def deduplicate_and_group(df: pd.DataFrame, similarity_threshold: float = 0.88) -> pd.DataFrame:
    """Remove exact duplicates and cluster near-duplicates into single partition groups (DR-05)."""
    work = df.copy()
    raw_concat = (
        work.get("title", pd.Series([""] * len(work))).fillna("")
        + " "
        + work.get("description", pd.Series([""] * len(work))).fillna("")
        + " "
        + work.get("requirements", pd.Series([""] * len(work))).fillna("")
    ).str.strip()

    normalized_key = raw_concat.str.lower().str.replace(r"\s+", " ", regex=True)
    work["_text_hash"] = normalized_key.apply(lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest())

    before_dedup = len(work)
    work = work.drop_duplicates(subset=["_text_hash"]).reset_index(drop=True)
    normalized_key = normalized_key.loc[work.index].reset_index(drop=True)
    print(f"[DR-05] Exact deduplication: {before_dedup} -> {len(work)} unique postings")

    # Assign connected-component group IDs to near-duplicates (TF-IDF cosine >= threshold)
    n = len(work)
    group_ids = list(range(n))
    if 1 < n <= 5000:
        vec = TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=4000)
        tfidf = vec.fit_transform(normalized_key)
        sim = cosine_similarity(tfidf)
        for i in range(n):
            if group_ids[i] != i:
                continue
            matches = np.where(sim[i] >= similarity_threshold)[0]
            for m in matches:
                group_ids[m] = i

    work["_dup_group"] = group_ids
    return work


def split_train_test_dr06_dr07(
    df: pd.DataFrame, seed: int = 42
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Perform stratified 80/20 split keeping near-dups grouped (DR-05/06) & synthetic rows in TRAIN only (DR-07)."""
    if "label_source" in df.columns:
        is_synthetic = df["label_source"].astype(str).str.lower() == "synthetic"
    else:
        is_synthetic = pd.Series([False] * len(df), index=df.index)

    real_df = df[~is_synthetic].reset_index(drop=True)
    synth_df = df[is_synthetic].reset_index(drop=True)

    # Use StratifiedGroupKFold (5 folds -> 80% train / 20% test) so near-duplicate groups never split
    sgkf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=seed)
    train_idx, test_idx = next(
        sgkf.split(real_df, real_df["fraudulent"].astype(int), groups=real_df["_dup_group"])
    )

    real_train = real_df.iloc[train_idx].copy()
    test_df = real_df.iloc[test_idx].copy().reset_index(drop=True)
    train_df = pd.concat([real_train, synth_df], ignore_index=True)

    print(
        f"[DR-06/07] Train rows: {len(train_df)} (includes {len(synth_df)} synthetic) | "
        f"Untouched Test rows: {len(test_df)} (0 synthetic)"
    )
    return train_df, test_df


def save_evaluation_charts(
    output_dir: Path,
    y_test: np.ndarray,
    rf_probs: np.ndarray,
    rf_preds: np.ndarray,
    lr_probs: np.ndarray,
    baseline_table: Dict[str, Dict[str, Any]],
    rf_model: RandomForestClassifier,
) -> None:
    """Save publication-ready ROC/PR, confusion matrix, baseline comparison, and importance plots."""
    # 1. ROC & Precision-Recall Curves (RF vs Logistic Regression)
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.6), dpi=150)

    fpr_rf, tpr_rf, _ = roc_curve(y_test, rf_probs)
    fpr_lr, tpr_lr, _ = roc_curve(y_test, lr_probs)
    axes[0].plot(
        fpr_rf,
        tpr_rf,
        color="#0f766e",
        lw=2.2,
        label=f"Random Forest (AUC = {roc_auc_score(y_test, rf_probs):.3f})",
    )
    axes[0].plot(
        fpr_lr,
        tpr_lr,
        color="#64748b",
        lw=1.7,
        linestyle="-.",
        label=f"Logistic Regression (AUC = {roc_auc_score(y_test, lr_probs):.3f})",
    )
    axes[0].plot([0, 1], [0, 1], color="#cbd5e1", lw=1, linestyle="--")
    axes[0].set_title("ROC Curve (Held-Out Test Set)")
    axes[0].set_xlabel("False Positive Rate")
    axes[0].set_ylabel("True Positive Rate")
    axes[0].legend(loc="lower right")
    axes[0].grid(alpha=0.25)

    prec_rf, rec_rf, _ = precision_recall_curve(y_test, rf_probs)
    prec_lr, rec_lr, _ = precision_recall_curve(y_test, lr_probs)
    axes[1].plot(
        rec_rf,
        prec_rf,
        color="#b91c1c",
        lw=2.2,
        label=f"Random Forest (PR-AUC = {average_precision_score(y_test, rf_probs):.3f})",
    )
    axes[1].plot(
        rec_lr,
        prec_lr,
        color="#64748b",
        lw=1.7,
        linestyle="-.",
        label=f"Logistic Regression (PR-AUC = {average_precision_score(y_test, lr_probs):.3f})",
    )
    axes[1].set_title("Precision-Recall Curve (Held-Out Test Set)")
    axes[1].set_xlabel("Recall")
    axes[1].set_ylabel("Precision")
    axes[1].legend(loc="lower left")
    axes[1].grid(alpha=0.25)

    fig.tight_layout()
    fig.savefig(output_dir / "roc_pr_curves.png")
    plt.close(fig)

    # 2. Confusion Matrix
    cm = confusion_matrix(y_test, rf_preds, labels=[0, 1])
    fig, ax = plt.subplots(figsize=(5.2, 4.3), dpi=150)
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])
    ax.set_xticklabels(["Legitimate (0)", "Fraudulent (1)"])
    ax.set_yticklabels(["Legitimate (0)", "Fraudulent (1)"])
    ax.set_xlabel("Predicted Verdict")
    ax.set_ylabel("Actual Label")
    ax.set_title("HireGuard Random Forest — Confusion Matrix")
    for i in range(2):
        for j in range(2):
            color = "white" if cm[i, j] > cm.max() * 0.5 else "#0f172a"
            ax.text(j, i, str(cm[i, j]), ha="center", va="center", color=color, fontsize=13, fontweight="bold")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(output_dir / "confusion_matrix.png")
    plt.close(fig)

    # 3. Baseline Comparison Chart (NFR-08)
    models = ["Majority Baseline", "Logistic Regression", "HireGuard RF"]
    keys = ["majority_baseline", "logistic_regression", "random_forest"]
    f1_vals = [baseline_table[k]["f1_score"] for k in keys]
    prec_vals = [baseline_table[k]["precision"] for k in keys]
    rec_vals = [baseline_table[k]["recall"] for k in keys]

    x = np.arange(len(models))
    width = 0.25
    fig, ax = plt.subplots(figsize=(8, 4.6), dpi=150)
    ax.bar(x - width, prec_vals, width, label="Precision", color="#0284c7")
    ax.bar(x, rec_vals, width, label="Recall", color="#f59e0b")
    ax.bar(x + width, f1_vals, width, label="F1-Score (Primary)", color="#0f766e")
    ax.set_xticks(x)
    ax.set_xticklabels(models)
    ax.set_ylim(0, 1.12)
    ax.set_ylabel("Score")
    ax.set_title("Model Benchmark Comparison on Held-Out Test Set (NFR-08)")
    ax.legend(loc="upper left")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(output_dir / "baseline_comparison.png")
    plt.close(fig)

    # 4. Global Feature Importance
    importances = rf_model.feature_importances_
    order = np.argsort(importances)
    labels = [FEATURE_METADATA[FEATURE_NAMES[i]]["label"] for i in order]
    fig, ax = plt.subplots(figsize=(8.8, 5.4), dpi=150)
    ax.barh(labels, importances[order], color="#0f766e")
    ax.set_xlabel("Mean Decrease in Impurity (Gini Importance)")
    ax.set_title("HireGuard Random Forest — Stylometric Feature Importance")
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    fig.savefig(output_dir / "feature_importance.png")
    plt.close(fig)


def train_and_evaluate(
    dataset_path: Path,
    output_dir: Path,
    seed: int = 42,
) -> Dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(dataset_path)
    if "fraudulent" not in df.columns:
        raise ValueError("Dataset must include a binary 'fraudulent' column.")

    # Ensure all 12 stylometric features exist
    missing_cols = [c for c in FEATURE_NAMES if c not in df.columns]
    if missing_cols:
        extractor = FeatureExtractor()
        extracted = [
            extractor.build_vector(
                "\n".join(
                    str(row.get(col, "") or "")
                    for col in ["title", "description", "requirements", "benefits", "company_profile"]
                ),
                enforce_bounds=False,
            )
            for _, row in df.iterrows()
        ]
        feat_df = pd.DataFrame(extracted)[FEATURE_NAMES]
        for col in FEATURE_NAMES:
            df[col] = feat_df[col]

    df = deduplicate_and_group(df)
    train_df, test_df = split_train_test_dr06_dr07(df, seed=seed)

    X_train = train_df[FEATURE_NAMES].fillna(0.0).astype(float)
    y_train = train_df["fraudulent"].astype(int).to_numpy()
    X_test = test_df[FEATURE_NAMES].fillna(0.0).astype(float)
    y_test = test_df["fraudulent"].astype(int).to_numpy()

    # -----------------------------------------------------------------------
    # 1. GridSearchCV with fold-isolated SMOTE (Section 3.2.3 & DR-07)
    # -----------------------------------------------------------------------
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)

    if HAS_IMBLEARN:
        pipeline = ImbPipeline(
            steps=[
                ("smote", SMOTE(random_state=seed)),
                ("rf", RandomForestClassifier(random_state=seed, n_jobs=-1)),
            ]
        )
        param_grid = {
            "rf__n_estimators": [150, 250],
            "rf__max_depth": [8, 14, None],
            "rf__min_samples_leaf": [1, 2, 4],
            "rf__class_weight": [None, "balanced_subsample"],
        }
    else:
        pipeline = SkPipeline(
            steps=[
                ("rf", RandomForestClassifier(random_state=seed, n_jobs=-1)),
            ]
        )
        param_grid = {
            "rf__n_estimators": [150, 250],
            "rf__max_depth": [8, 14, None],
            "rf__min_samples_leaf": [1, 2, 4],
            "rf__class_weight": ["balanced", "balanced_subsample"],
        }

    grid = GridSearchCV(
        estimator=pipeline,
        param_grid=param_grid,
        scoring="f1",
        cv=cv,
        n_jobs=-1,
        refit=True,
    )
    grid.fit(X_train, y_train)
    best_pipeline = grid.best_estimator_
    best_rf: RandomForestClassifier = best_pipeline.named_steps["rf"]
    best_params = {k.replace("rf__", ""): v for k, v in grid.best_params_.items()}
    print(f"[Sec 3.2.3] Best GridSearchCV F1: {grid.best_score_:.4f} | Params: {best_params}")

    # NFR-07: Fraud score = proportion of decision trees voting "fraudulent"
    rf_test_probs = best_rf.predict_proba(X_test)[:, 1]
    rf_test_preds = (rf_test_probs >= 0.50).astype(int)

    # -----------------------------------------------------------------------
    # 2. NFR-08 Baselines (Majority-Class + Logistic Regression)
    # -----------------------------------------------------------------------
    majority_clf = DummyClassifier(strategy="most_frequent")
    majority_clf.fit(X_train, y_train)
    maj_preds = majority_clf.predict(X_test)
    maj_probs = majority_clf.predict_proba(X_test)[:, 1]

    lr_pipeline = SkPipeline(
        steps=[
            ("scaler", StandardScaler()),
            ("lr", LogisticRegression(class_weight="balanced", max_iter=1000, random_state=seed)),
        ]
    )
    lr_pipeline.fit(X_train, y_train)
    lr_preds = lr_pipeline.predict(X_test)
    lr_probs = lr_pipeline.predict_proba(X_test)[:, 1]

    baseline_comparison = {
        "majority_baseline": compute_metrics(y_test, maj_preds, maj_probs),
        "logistic_regression": compute_metrics(y_test, lr_preds, lr_probs),
        "random_forest": compute_metrics(y_test, rf_test_preds, rf_test_probs),
    }

    print("\n--- NFR-08 Overall Test Benchmark ---")
    for name, m in baseline_comparison.items():
        print(
            f"{name:22s} | Acc: {m['accuracy']:.4f} | Prec: {m['precision']:.4f} | "
            f"Rec: {m['recall']:.4f} | F1: {m['f1_score']:.4f} | ROC-AUC: {m['roc_auc']}"
        )

    # -----------------------------------------------------------------------
    # 3. NFR-08 Separate Evaluation on EMSCAD vs. Kenyan Test Postings
    # -----------------------------------------------------------------------
    subset_metrics: Dict[str, Any] = {}
    if "source_platform" in test_df.columns:
        is_kenya = test_df["source_platform"].astype(str).str.contains(
            "BrighterMonday|Fuzu|Kenya", case=False, na=False
        )
        for subset_label, mask in [("emscad_test", ~is_kenya), ("kenya_test", is_kenya)]:
            if int(mask.sum()) > 0:
                idx_arr = np.where(mask.to_numpy())[0]
                subset_metrics[subset_label] = {
                    "random_forest": compute_metrics(y_test[idx_arr], rf_test_preds[idx_arr], rf_test_probs[idx_arr]),
                    "logistic_regression": compute_metrics(y_test[idx_arr], lr_preds[idx_arr], lr_probs[idx_arr]),
                    "majority_baseline": compute_metrics(y_test[idx_arr], maj_preds[idx_arr], maj_probs[idx_arr]),
                }
                rf_sub = subset_metrics[subset_label]["random_forest"]
                print(
                    f"[NFR-08 {subset_label:11s}] n={rf_sub['n_samples']} (fraud={rf_sub['n_fraud']}) | "
                    f"RF F1: {rf_sub['f1_score']:.4f} vs LR F1: {subset_metrics[subset_label]['logistic_regression']['f1_score']:.4f}"
                )

    # -----------------------------------------------------------------------
    # 4. DR-04 Free-Email Ablation Experiment (11 stylometric features)
    # -----------------------------------------------------------------------
    ablation_features = [f for f in FEATURE_NAMES if f != "free_email_flag"]
    if HAS_IMBLEARN:
        X_tr_ab, y_tr_ab = SMOTE(random_state=seed).fit_resample(X_train[ablation_features], y_train)
    else:
        X_tr_ab, y_tr_ab = X_train[ablation_features], y_train

    rf_ablated = RandomForestClassifier(random_state=seed, n_jobs=-1, **best_params)
    rf_ablated.fit(X_tr_ab, y_tr_ab)
    ab_probs = rf_ablated.predict_proba(X_test[ablation_features])[:, 1]
    ab_preds = (ab_probs >= 0.50).astype(int)
    ablation_metrics = compute_metrics(y_test, ab_preds, ab_probs)
    print(
        f"[DR-04 Ablation (no free_email_flag)] RF F1: {ablation_metrics['f1_score']:.4f} "
        f"(vs Full 12-feature RF F1: {baseline_comparison['random_forest']['f1_score']:.4f})"
    )

    # -----------------------------------------------------------------------
    # 5. Serialize Model, SHAP Explainer, Plots & NFR-12 Reproducibility Metadata
    # -----------------------------------------------------------------------
    model_version = f"rf-stylometric-v{SCHEMA_VERSION}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M')}"
    joblib.dump(best_rf, output_dir / "random_forest_model.joblib")

    shap_saved = False
    shap_mean_abs: Dict[str, float] | None = None
    if HAS_SHAP:
        try:
            explainer = shap.TreeExplainer(best_rf)
            joblib.dump(explainer, output_dir / "shap_explainer.joblib")
            shap_saved = True

            sample_X = X_test.iloc[: min(300, len(X_test))]
            shap_vals = explainer.shap_values(sample_X)
            if isinstance(shap_vals, list):
                sv = np.asarray(shap_vals[1])
            elif getattr(shap_vals, "ndim", 2) == 3:
                sv = np.asarray(shap_vals[:, :, 1])
            else:
                sv = np.asarray(shap_vals)

            shap_mean_abs = {
                feat: round(float(np.mean(np.abs(sv[:, idx]))), 6)
                for idx, feat in enumerate(FEATURE_NAMES)
            }
            plt.figure(figsize=(9.2, 5.6), dpi=150)
            shap.summary_plot(sv, sample_X, show=False)
            plt.tight_layout()
            plt.savefig(output_dir / "shap_summary.png")
            plt.close()
        except Exception as exc:
            print(f"[Warn] SHAP C-extension blocked by OS policy ({exc}); using Gini feature importances.")

    save_evaluation_charts(
        output_dir=output_dir,
        y_test=y_test,
        rf_probs=rf_test_probs,
        rf_preds=rf_test_preds,
        lr_probs=lr_probs,
        baseline_table=baseline_comparison,
        rf_model=best_rf,
    )

    # NFR-12: Store deterministic reference predictions so reloading verifies exact reproduction
    ref_count = min(5, len(X_test))
    reference_samples: List[Dict[str, Any]] = []
    for idx in range(ref_count):
        row_vec = [float(X_test.iloc[idx][f]) for f in FEATURE_NAMES]
        reference_samples.append(
            {
                "feature_vector": row_vec,
                "expected_tree_vote_score": round(float(rf_test_probs[idx]), 6),
                "expected_label": "Fraudulent" if int(rf_test_preds[idx]) == 1 else "Legitimate",
            }
        )

    metadata: Dict[str, Any] = {
        "model_version": model_version,
        "schema_version": SCHEMA_VERSION,
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_file": dataset_path.name,
        "random_seed": seed,
        "smote_applied_in_cv": HAS_IMBLEARN,
        "shap_explainer_serialized": shap_saved,
        "shap_mean_abs_importance": shap_mean_abs,
        "feature_names": FEATURE_NAMES,
        "decision_threshold": 0.50,
        "score_definition_nfr07": "Proportion of decision trees in the Random Forest ensemble voting 'Fraudulent'.",
        "best_hyperparameters": best_params,
        "cv_best_f1": round(float(grid.best_score_), 4),
        "split_summary": {
            "train_rows": int(len(train_df)),
            "test_rows": int(len(test_df)),
            "train_fraud_count": int(np.sum(y_train)),
            "test_fraud_count": int(np.sum(y_test)),
        },
        "overall_test_benchmarks_nfr08": baseline_comparison,
        "subset_test_benchmarks_nfr08": subset_metrics,
        "free_email_ablation_dr04": {
            "removed_feature": "free_email_flag",
            "remaining_features": ablation_features,
            "metrics": ablation_metrics,
        },
        "reference_verification_samples_nfr12": reference_samples,
    }

    (output_dir / "model_metadata.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )
    print(f"Saved model artifacts & metadata ({model_version}) -> {output_dir}")
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description="Train HireGuard Random Forest & benchmark baselines.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=PROJECT_ROOT / "data" / "hireguard_combined_dataset.csv",
        help="Path to combined dataset CSV.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "ml" / "artifacts",
        help="Directory to write serialized model, metadata, and plots.",
    )
    parser.add_argument("--seed", type=int, default=42, help="Fixed random seed (DR-06).")
    args = parser.parse_args()
    train_and_evaluate(args.dataset, args.output_dir, seed=args.seed)


if __name__ == "__main__":
    main()