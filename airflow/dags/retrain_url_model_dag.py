"""
Weekly retrain DAG for the URL classifier.

Pulls fresh data → extracts features (same code as serving) → trains →
evaluates against the promotion gate → if pass, registers in MLflow →
triggers shadow-mode evaluation.
"""
from __future__ import annotations
from datetime import datetime, timedelta
import os
import sys

from airflow import DAG
from airflow.operators.python import PythonOperator, BranchPythonOperator
from airflow.operators.bash import BashOperator

# Pipeline code lives with the service so train/serve code paths are identical
sys.path.insert(0, "/opt/airflow/dags/_pipeline")

default_args = {
    "owner": "ml-team",
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "email_on_failure": True,
    "email": ["ml-alerts@phishguard.dev"],
}

PROMOTION_GATE = {
    "min_auc": 0.985,
    "max_fpr": 0.01,
    "min_recall": 0.95,
}


def pull_fresh_data(**ctx):
    """Pull PhishTank, Tranco, URLhaus. In production: S3 -> DataFrame."""
    import pandas as pd
    # demo: re-run the seed
    os.system("python /app/scripts/seed_data.py 5000 5000")
    return "data/raw/urls_seed.csv"


def train_and_evaluate(**ctx):
    import json
    import subprocess
    res = subprocess.run(
        ["python", "/app/scripts/train_url_model.py"],
        capture_output=True, text=True, env={**os.environ, "PYTHONPATH": "/app"},
    )
    if res.returncode != 0:
        raise RuntimeError(f"training failed: {res.stderr}")
    metrics = json.load(open("/app/data/models/url_xgb_metrics.json"))
    ctx["ti"].xcom_push(key="metrics", value=metrics)
    return metrics


def passes_promotion_gate(**ctx) -> str:
    metrics = ctx["ti"].xcom_pull(key="metrics")
    if metrics["auc"] >= PROMOTION_GATE["min_auc"] and metrics["recall"] >= PROMOTION_GATE["min_recall"]:
        return "register_staging"
    return "log_skip"


def register_staging(**ctx):
    """Register the model in MLflow with stage='staging'."""
    import mlflow
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://mlflow:5000"))
    with mlflow.start_run() as run:
        m = ctx["ti"].xcom_pull(key="metrics")
        mlflow.log_metrics({k: m[k] for k in ("auc", "precision", "recall", "f1")})
        mlflow.xgboost.log_model(
            xgb_model=__import__("joblib").load("/app/data/models/url_xgb.joblib")["model"],
            artifact_path="model",
            registered_model_name="url_xgb_model",
        )
        client = mlflow.tracking.MlflowClient()
        client.set_model_version_tag(
            name="url_xgb_model",
            version=run.info.run_id,
            key="stage", value="staging",
        )


def log_skip(**ctx):
    print("Promotion gate NOT met — model remains in 'archived'.")


def notify_shadow_mode(**ctx):
    """Trigger GitHub Action for shadow-mode evaluation via repository_dispatch."""
    import requests
    gh_token = os.environ.get("GITHUB_TOKEN", "")
    repo = os.environ.get("GITHUB_REPO", "phishguard/url-model")
    if not gh_token:
        print("no GITHUB_TOKEN — skipping dispatch")
        return
    requests.post(
        f"https://api.github.com/repos/{repo}/dispatches",
        headers={"Authorization": f"token {gh_token}", "Accept": "application/vnd.github.everest-preview+json"},
        json={"event_type": "shadow-mode-start", "client_payload": {"model": "url_xgb"}},
        timeout=10,
    )


with DAG(
    dag_id="retrain_url_model",
    description="Weekly URL model retraining + promotion gate",
    default_args=default_args,
    schedule_interval="0 4 * * 1",  # every Monday 04:00 UTC
    start_date=datetime(2025, 1, 6),
    catchup=False,
    max_active_runs=1,
    tags=["ml", "retrain", "url"],
) as dag:
    t1 = PythonOperator(task_id="pull_fresh_data", python_callable=pull_fresh_data)
    t2 = PythonOperator(task_id="train_and_evaluate", python_callable=train_and_evaluate)
    t3 = BranchPythonOperator(task_id="passes_gate", python_callable=passes_promotion_gate)
    t4a = PythonOperator(task_id="register_staging", python_callable=register_staging)
    t4b = PythonOperator(task_id="log_skip", python_callable=log_skip)
    t5 = PythonOperator(task_id="notify_shadow_mode", python_callable=notify_shadow_mode, trigger_rule="none_failed")

    t1 >> t2 >> t3
    t3 >> [t4a, t4b]
    t4a >> t5
