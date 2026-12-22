"""
Train the URL phishing classifier.

- Loads seed URL dataset.
- Extracts the same lexical features the API uses (train/serve parity).
- Trains an XGBoost model.
- Time-based + domain-grouped split to prevent leakage.
- Logs metrics to a JSON sidecar; saves model + feature list + version.
"""
from __future__ import annotations
import hashlib
import json
import os
import sys
import time
from collections import Counter, defaultdict

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score, classification_report, f1_score, precision_score,
    recall_score, roc_auc_score,
)
from sklearn.model_selection import GroupKFold, train_test_split
from xgboost import XGBClassifier

# import feature extractor (shared with serving)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.ml.extractors import extract_url_features  # noqa: E402

DATA_PATH = "data/raw/urls_seed.csv"
MODEL_PATH = "data/models/url_xgb.joblib"
VECTORIZER_PATH = "data/models/url_vectorizer.joblib"
METRICS_PATH = "data/models/url_xgb_metrics.json"


def load_dataset() -> pd.DataFrame:
    df = pd.read_csv(DATA_PATH)
    df = df.dropna(subset=["url"]).reset_index(drop=True)
    return df


def featurize(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    feats = pd.DataFrame([extract_url_features(u) for u in df["url"]])
    # drop string-typed fields (would need a separate embedding path for the SLD/TLD)
    drop_cols = [c for c in feats.columns if feats[c].dtype == "object"]
    feats_num = feats.drop(columns=drop_cols)
    feats_num = feats_num.fillna(0)
    return feats_num, list(feats_num.columns)


def time_and_domain_split(df: pd.DataFrame, feats: pd.DataFrame, test_size: float = 0.2):
    """
    Domain-grouped split: no domain appears in both train and test.
    This is a strict stand-in for the production "time + domain" split.
    """
    df["_domain"] = df["url"].str.extract(r"://([^/]+)")[0].fillna("")
    df["_domain_root"] = df["_domain"].str.split(".").str[-2:].str.join(".")
    train_idx, test_idx = next(
        GroupKFold(n_splits=int(1 / test_size)).split(feats, df["label"], groups=df["_domain_root"])
    )
    return train_idx, test_idx


def main() -> None:
    t0 = time.time()
    print(f"[{time.time()-t0:5.1f}s] loading dataset...")
    df = load_dataset()
    print(f"[{time.time()-t0:5.1f}s] {len(df)} rows, label dist: {Counter(df['label'])}")

    print(f"[{time.time()-t0:5.1f}s] extracting features...")
    feats, feature_names = featurize(df)
    print(f"[{time.time()-t0:5.1f}s] {feats.shape[1]} features")

    print(f"[{time.time()-t0:5.1f}s] splitting (domain-grouped)...")
    train_idx, test_idx = time_and_domain_split(df.copy(), feats, test_size=0.2)
    X_train, X_test = feats.iloc[train_idx], feats.iloc[test_idx]
    y_train, y_test = df["label"].iloc[train_idx], df["label"].iloc[test_idx]
    print(f"[{time.time()-t0:5.1f}s] train={len(X_train)} test={len(X_test)}")

    print(f"[{time.time()-t0:5.1f}s] training XGBoost...")
    model = XGBClassifier(
        n_estimators=300,
        max_depth=6,
        learning_rate=0.1,
        subsample=0.9,
        colsample_bytree=0.9,
        eval_metric="logloss",
        n_jobs=-1,
        random_state=42,
    )
    model.fit(X_train, y_train)

    print(f"[{time.time()-t0:5.1f}s] evaluating...")
    proba = model.predict_proba(X_test)[:, 1]
    pred = (proba >= 0.5).astype(int)
    metrics = {
        "auc": float(roc_auc_score(y_test, proba)),
        "accuracy": float(accuracy_score(y_test, pred)),
        "precision": float(precision_score(y_test, pred)),
        "recall": float(recall_score(y_test, pred)),
        "f1": float(f1_score(y_test, pred)),
        "n_train": int(len(X_train)),
        "n_test": int(len(X_test)),
        "features": feature_names,
        "version": "1.0." + hashlib.sha1(str(time.time()).encode()).hexdigest()[:6],
    }
    print(json.dumps(metrics, indent=2))
    print(classification_report(y_test, pred, target_names=["legit", "phish"]))

    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    joblib.dump(
        {
            "model": model,
            "features": feature_names,
            "version": metrics["version"],
        },
        MODEL_PATH,
    )
    # We still save a "vectorizer" placeholder for API symmetry with email model
    joblib.dump({"version": metrics["version"]}, VECTORIZER_PATH)
    with open(METRICS_PATH, "w") as f:
        json.dump(metrics, f, indent=2)
    print(f"[{time.time()-t0:5.1f}s] saved to {MODEL_PATH}")


if __name__ == "__main__":
    main()
