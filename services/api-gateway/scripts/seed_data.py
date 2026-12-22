"""
Generate a seed phishing/legitimate URL dataset for training and demo.
This stands in for the Airflow-ingested PhishTank / Tranco pipeline in dev.
"""
from __future__ import annotations
import csv
import os
import random

random.seed(42)

BRANDS = ["paypal", "apple", "google", "microsoft", "amazon", "facebook", "netflix",
          "dropbox", "docusign", "wellsfargo", "chase", "bankofamerica", "office365",
          "icloud", "fedex", "ups", "usps", "stripe", "coinbase"]

TLD_LEGIT = ["com", "org", "net", "edu", "gov", "io", "co", "uk", "de", "ca", "au"]
TLD_PHISH = ["zip", "top", "xyz", "click", "country", "kim", "work", "loan", "review",
             "tk", "gq", "cf", "ml", "ga", "pw", "cc", "ws"]

SUSPICIOUS_WORDS = ["login", "verify", "secure", "update", "account", "confirm", "password",
                    "billing", "support", "signin", "authenticate", "unlock", "reactivate",
                    "limited", "suspended", "urgent", "click", "webscr"]


def legit_url() -> str:
    domain = random.choice(BRANDS + ["github", "stackoverflow", "wikipedia", "reddit",
                                      "nytimes", "mozilla", "openai", "anthropic",
                                      "booking", "airbnb", "expedia", "amazon", "stripe"])
    tld = random.choice(TLD_LEGIT)
    path = random.choice(["", "/", "/about", "/products", "/docs", "/blog", "/help",
                          "/account/login", "/search?q=hello", "/index.html"])
    scheme = random.choice(["https", "https", "https", "http"])
    return f"{scheme}://{domain}.{tld}{path}"


def phish_url() -> str:
    brand = random.choice(BRANDS)
    tld = random.choice(TLD_PHISH)
    word = random.choice(SUSPICIOUS_WORDS)
    style = random.choice([
        # brand-in-subdomain pattern
        lambda: f"http://{brand}-{word}-login.{random_string(8)}.{tld}/{word}",
        # brand-lookalike domain
        lambda: f"http://{brand}{random_digit()}{random_string(4)}.{tld}/{word}",
        # IP address host
        lambda: f"http://{random.randint(1,255)}.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(0,255)}/{word}.php",
        # @ symbol trick
        lambda: f"http://safe-bank.com@{brand}-{word}.{tld}/login",
        # lots of dashes
        lambda: f"http://{brand}-secure-account-verify-{random_string(5)}.{tld}/signin",
        # punycode/IDN
        lambda: f"http://xn--{brand[:4]}-{word}-{random_string(6)}.{tld}/{word}",
        # high entropy
        lambda: f"http://{random_string(15)}.{tld}/{word}/{random_string(8)}.exe",
        # subdomain chain
        lambda: f"http://{word}.{brand}.{random_string(6)}.{tld}/verify",
    ])
    return style()


def random_string(n: int) -> str:
    return "".join(random.choices("abcdefghijklmnopqrstuvwxyz0123456789", k=n))


def random_digit() -> str:
    return str(random.randint(0, 9))


def main(n_legit: int = 3000, n_phish: int = 3000, out: str = "data/raw/urls_seed.csv") -> None:
    rows = [("url", "label")]
    for _ in range(n_legit):
        rows.append((legit_url(), 0))
    for _ in range(n_phish):
        rows.append((phish_url(), 1))
    random.shuffle(rows[1:])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerows(rows)
    print(f"wrote {len(rows)-1} URLs to {out}")


if __name__ == "__main__":
    import sys
    args = sys.argv[1:]
    n_legit = int(args[0]) if len(args) > 0 else 3000
    n_phish = int(args[1]) if len(args) > 1 else 3000
    main(n_legit, n_phish)
