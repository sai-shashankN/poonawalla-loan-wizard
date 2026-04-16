from __future__ import annotations

import argparse
import json
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = PROJECT_ROOT / "data" / "ml_training.csv"
MODELS_DIR = PROJECT_ROOT / "models"
PRIMARY_CONFIG = {"max_iter": 200, "max_depth": 6, "random_state": 42}
CATEGORICAL_FEATURES = [
    "synthetic_profile_tier",
    "employment_type",
    "loan_purpose",
]
TARGETS = {
    "risk_model": {
        "target_column": "defaulted",
        "artifact_name": "risk_model.joblib",
        "positive_label": "default",
    },
    "propensity_model": {
        "target_column": "accepted_offer",
        "artifact_name": "propensity_model.joblib",
        "positive_label": "accept",
    },
}


def build_preprocessor(feature_columns: list[str]) -> ColumnTransformer:
    numeric_features = [feature for feature in feature_columns if feature not in CATEGORICAL_FEATURES]
    numeric_transformer = Pipeline(steps=[("imputer", SimpleImputer(strategy="median"))])
    categorical_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    return ColumnTransformer(
        transformers=[
            ("numeric", numeric_transformer, numeric_features),
            ("categorical", categorical_transformer, CATEGORICAL_FEATURES),
        ]
    )


def train_and_evaluate(dataset: pd.DataFrame) -> tuple[dict[str, object], dict[str, Pipeline]]:
    feature_columns = [
        column
        for column in dataset.columns
        if column not in {"defaulted", "accepted_offer"}
    ]
    X = dataset[feature_columns]
    metrics: dict[str, object] = {}
    models: dict[str, Pipeline] = {}

    for model_name, config in TARGETS.items():
        y = dataset[config["target_column"]]
        X_train, X_test, y_train, y_test = train_test_split(
            X,
            y,
            test_size=0.2,
            random_state=42,
            stratify=y,
        )
        preprocessor = build_preprocessor(feature_columns)
        candidates = {
            "hist_gradient_boosting": Pipeline(
                steps=[
                    ("preprocessor", deepcopy(preprocessor)),
                    ("classifier", HistGradientBoostingClassifier(**PRIMARY_CONFIG)),
                ]
            ),
            "logistic_regression": Pipeline(
                steps=[
                    ("preprocessor", deepcopy(preprocessor)),
                    ("classifier", LogisticRegression(max_iter=1000, class_weight="balanced")),
                ]
            ),
        }

        candidate_metrics: dict[str, dict[str, float]] = {}
        for candidate_name, pipeline in candidates.items():
            pipeline.fit(X_train, y_train)
            probabilities = pipeline.predict_proba(X_test)[:, 1]
            auc = roc_auc_score(y_test, probabilities)
            brier = brier_score_loss(y_test, probabilities)
            candidate_metrics[candidate_name] = {
                "roc_auc": round(float(auc), 4),
                "brier_score": round(float(brier), 4),
            }
            if candidate_name == "hist_gradient_boosting":
                models[model_name] = pipeline

        metrics[model_name] = {
            "target_column": config["target_column"],
            "selected_model": "hist_gradient_boosting",
            "candidates": candidate_metrics,
        }

    return metrics, models


def print_summary(metrics: dict[str, object]) -> None:
    header = f"{'Task':<18} {'Model':<24} {'ROC-AUC':<10} {'Brier':<10}"
    print(header)
    print("-" * len(header))
    for task_name, task_metrics in metrics.items():
        for model_name, values in task_metrics["candidates"].items():
            print(
                f"{task_name:<18} {model_name:<24} "
                f"{values['roc_auc']:<10.4f} {values['brier_score']:<10.4f}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Train ML models for risk and propensity scoring.")
    parser.add_argument("--dataset", type=Path, default=DATA_PATH)
    args = parser.parse_args()

    if not args.dataset.exists():
        raise FileNotFoundError(
            f"Training dataset not found at {args.dataset}. Run scripts/generate_training_data.py first."
        )

    dataset = pd.read_csv(args.dataset)
    metrics, models = train_and_evaluate(dataset)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    for model_name, pipeline in models.items():
        artifact_name = TARGETS[model_name]["artifact_name"]
        joblib.dump(pipeline, MODELS_DIR / artifact_name)

    metadata = {
        "trained_at": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "dataset_path": str(args.dataset),
        "feature_list": [
            column for column in dataset.columns if column not in {"defaulted", "accepted_offer"}
        ],
        "metrics": metrics,
    }
    (MODELS_DIR / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print_summary(metrics)
    print(f"\nSaved model artifacts to {MODELS_DIR}")


if __name__ == "__main__":
    main()
