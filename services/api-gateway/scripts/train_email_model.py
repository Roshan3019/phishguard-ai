"""
Train the email phishing classifier.
- TF-IDF on (subject + body + sender)
- + a few structural features
- → Logistic Regression
- Persists {vectorizer, classifier, version} bundle for the API.
"""
from __future__ import annotations
import hashlib
import json
import os
import sys
import time
from collections import Counter

import joblib
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score, classification_report, f1_score, precision_score,
    recall_score, roc_auc_score,
)
from sklearn.model_selection import train_test_split

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.ml.email_features import extract_email_features, extract_email_text  # noqa: E402

DATA_PATH = "data/raw/emails_seed.csv"
MODEL_PATH = "data/models/email_lr.joblib"
METRICS_PATH = "data/models/email_lr_metrics.json"

STRUCT_FEATS = [
    "num_urgency_keywords", "reply_to_mismatch", "display_name_mismatch",
    "spf_fail", "dkim_fail", "dmarc_fail", "num_urls_in_body",
    "max_embedded_url_risk",
]


def main() -> None:
    t0 = time.time()
    print(f"[{time.time()-t0:5.1f}s] loading dataset...")
    df = pd.read_csv(DATA_PATH).fillna("")
    df["dict"] = df.apply(lambda r: {
        "subject": r["subject"], "sender": r["sender"], "reply_to": r["reply_to"], "body": r["body"],
    }, axis=1)
    print(f"[{time.time()-t0:5.1f}s] {len(df)} rows, label dist: {Counter(df['label'])}")

    print(f"[{time.time()-t0:5.1f}s] featurizing...")
    texts = [extract_email_text(d) for d in df["dict"]]
    struct = pd.DataFrame([extract_email_features(d) for d in df["dict"]])[STRUCT_FEATS].fillna(0)

    X_train_t, X_test_t, y_train, y_test, s_train, s_test = train_test_split(
        texts, df["label"].values, struct, test_size=0.2, random_state=42, stratify=df["label"],
    )

    print(f"[{time.time()-t0:5.1f}s] fitting TF-IDF...")
    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_df=0.95, sublinear_tf=True)
    X_train_text = vec.fit_transform(X_train_t)
    X_test_text = vec.transform(X_test_t)

    X_train = hstack([X_train_text, csr_matrix(s_train.values)]).tocsr()
    X_test = hstack([X_test_text, csr_matrix(s_test.values)]).tocsr()

    print(f"[{time.time()-t0:5.1f}s] training Logistic Regression...")
    clf = LogisticRegression(C=4.0, max_iter=2000, n_jobs=-1)
    clf.fit(X_train, y_train)

    proba = clf.predict_proba(X_test)[:, 1]
    pred = (proba >= 0.5).astype(int)
    metrics = {
        "auc": float(roc_auc_score(y_test, proba)),
        "accuracy": float(accuracy_score(y_test, pred)),
        "precision": float(precision_score(y_test, pred)),
        "recall": float(recall_score(y_test, pred)),
        "f1": float(f1_score(y_test, pred)),
        "n_train": int(len(y_train)),
        "n_test": int(len(y_test)),
        "version": "1.0." + hashlib.sha1(str(time.time()).encode()).hexdigest()[:6],
    }
    print(json.dumps(metrics, indent=2))
    print(classification_report(y_test, pred, target_names=["legit", "phish"]))

    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    joblib.dump(
        {
            "vectorizer": vec,
            "classifier": clf,
            "struct_features": STRUCT_FEATS,
            "version": metrics["version"],
        },
        MODEL_PATH,
    )
    with open(METRICS_PATH, "w") as f:
        json.dump(metrics, f, indent=2)
    print(f"[{time.time()-t0:5.1f}s] saved to {MODEL_PATH}")


if __name__ == "__main__":
    main()
