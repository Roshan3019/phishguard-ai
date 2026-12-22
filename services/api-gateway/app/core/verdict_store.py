"""
Thread-safe in-memory verdict & feedback store for real-time dashboard analytics.
Works in both full-stack mode and no-DB local development mode.
"""
from __future__ import annotations

import re
import threading
from collections import Counter, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

_KNOWN_BRANDS = [
    ("paypal", "PayPal"),
    ("paypa1", "PayPal"),
    ("microsoft", "Microsoft 365"),
    ("office365", "Microsoft 365"),
    ("google", "Google"),
    ("apple", "Apple"),
    ("amazon", "Amazon"),
    ("amaz0n", "Amazon"),
    ("docusign", "DocuSign"),
    ("chase", "Chase"),
    ("dhl", "DHL"),
    ("netflix", "Netflix"),
    ("stripe", "Stripe"),
    ("github", "GitHub"),
    ("bank", "Banking"),
]


class VerdictStore:
    def __init__(self, maxlen: int = 2000) -> None:
        self._lock = threading.Lock()
        self._items: deque[dict[str, Any]] = deque(maxlen=maxlen)
        self._seq = 1000

    def record(
        self,
        *,
        target_type: str,
        target_hash: str,
        display_target: str,
        verdict: str,
        confidence: float,
        model_version: str,
        reason_codes: list[dict[str, Any]],
        cached: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            self._seq += 1
            entry = {
                "id": self._seq,
                "target_type": target_type,
                "target_hash": target_hash,
                "url": display_target,
                "verdict": verdict,
                "confidence": round(float(confidence), 4),
                "model_version": model_version,
                "reason_codes": reason_codes,
                "cached": cached,
                "analyst_status": None,
                "corrected_label": None,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            self._items.appendleft(entry)
            return dict(entry)

    def apply_feedback(self, target_hash: str, corrected_label: str) -> bool:
        with self._lock:
            updated = False
            for item in self._items:
                if item["target_hash"] == target_hash:
                    item["corrected_label"] = corrected_label
                    item["analyst_status"] = (
                        "confirmed" if corrected_label == item["verdict"] else "overridden"
                    )
                    updated = True
            return updated

    def recent(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(item) for item in list(self._items)[:limit]]

    def summary(self, model_version: str) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        cutoff_24h = now - timedelta(hours=24)
        cutoff_7d = now - timedelta(days=7)

        days = [(now - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(13, -1, -1)]
        daily: dict[str, dict[str, int]] = {
            d: {"phishing": 0, "suspicious": 0, "legit": 0} for d in days
        }

        verdicts_24h = 0
        phishing_24h = 0
        suspicious_24h = 0
        legit_24h = 0
        fp_7d = 0
        fn_7d = 0
        total_7d = 0
        brand_counts: Counter[str] = Counter()

        with self._lock:
            snapshot = list(self._items)

        for item in snapshot:
            ts = datetime.fromisoformat(item["created_at"])
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            day_key = ts.strftime("%Y-%m-%d")
            v = item["verdict"]

            if day_key in daily:
                if v == "phishing":
                    daily[day_key]["phishing"] += 1
                elif v == "suspicious":
                    daily[day_key]["suspicious"] += 1
                else:
                    daily[day_key]["legit"] += 1

            if ts >= cutoff_24h:
                verdicts_24h += 1
                if v == "phishing":
                    phishing_24h += 1
                elif v == "suspicious":
                    suspicious_24h += 1
                else:
                    legit_24h += 1

                if v in ("phishing", "suspicious"):
                    lower_target = item["url"].lower()
                    for pattern, brand in _KNOWN_BRANDS:
                        if re.search(rf"\b{re.escape(pattern)}|{re.escape(pattern)}", lower_target):
                            brand_counts[brand] += 1
                            break

            if ts >= cutoff_7d:
                total_7d += 1
                corr = item.get("corrected_label")
                if corr:
                    if v in ("phishing", "suspicious") and corr == "legitimate":
                        fp_7d += 1
                    elif v == "legitimate" and corr in ("phishing", "suspicious"):
                        fn_7d += 1

        series = [
            {
                "date": d,
                "total": daily[d]["phishing"] + daily[d]["suspicious"] + daily[d]["legit"],
                "phishing": daily[d]["phishing"],
                "suspicious": daily[d]["suspicious"],
                "legit": daily[d]["legit"],
            }
            for d in days
        ]

        top_brands = [
            {"brand": brand, "count": count}
            for brand, count in brand_counts.most_common(5)
        ]

        return {
            "totals": {
                "verdicts_24h": verdicts_24h,
                "phishing_24h": phishing_24h,
                "suspicious_24h": suspicious_24h,
                "legit_24h": legit_24h,
                "total_all_time": len(snapshot),
                "fpr_7d": round(fp_7d / total_7d, 4) if total_7d else 0.0,
                "fnr_7d": round(fn_7d / total_7d, 4) if total_7d else 0.0,
            },
            "series": series,
            "top_brands": top_brands,
            "model_version": model_version,
        }


verdict_store = VerdictStore()
