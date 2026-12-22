"""
Generate a seed email dataset (phishing + legit) for training.
"""
from __future__ import annotations
import csv
import os
import random

random.seed(7)

PHISH_TEMPLATES = [
    ("URGENT: Your {brand} account has been suspended",
     "security@{brand}-verify.tk",
     "verify-now@gmail.com",
     "Dear customer, your {brand} account has been suspended due to unusual activity. "
     "Click http://{brand}-secure-login.tk/verify to reactivate within 24 hours or your "
     "account will be permanently closed."),
    ("Action required: Verify your {brand} account",
     "no-reply@{brand}.com",
     "noreply@accounts-update.com",
     "We detected unauthorized access. Confirm your identity immediately: "
     "http://{brand}-login-update.xyz/confirm?id=12345"),
    ("Your invoice #{num} is ready",
     "billing@docusign-secure.click",
     "billing@secure-mailer.com",
     "Please review your attached invoice and confirm payment at "
     "http://docusign-pdf.top/view/{num}"),
    ("Hi, are you available?",
     "ceo@gmail.com",
     "ceo@gmail.com",
     "Need you to quickly purchase 5 Apple gift cards for a client. "
     "Send the codes back. Time sensitive."),
    ("You have won $1,000,000",
     "claims@lottery-intl.tk",
     "",
     "Congratulations! To claim your prize, send your full name and bank details to this email."),
]

LEGIT_TEMPLATES = [
    ("Quarterly report attached",
     "cfo@yourcompany.com",
     "",
     "Hi team, attached is the Q3 report. Let me know if you have questions. - CFO"),
    ("Re: Lunch on Friday?",
     "alex@gmail.com",
     "",
     "Sure, 12:30 at the usual place?"),
    ("Your GitHub digest",
     "noreply@github.com",
     "",
     "Here are the latest updates from your watched repositories. View on github.com."),
    ("Meeting notes from yesterday",
     "pm@yourcompany.com",
     "",
     "Notes attached. Action items highlighted. Let me know if I missed anything."),
    ("Flight confirmation",
     "confirmation@aa.com",
     "",
     "Your flight AA1234 on Dec 15 is confirmed. Check in at aa.com 24 hours before departure."),
]

BRANDS = ["paypal", "apple", "google", "microsoft", "amazon", "docusign", "wellsfargo", "chase"]


def render(tpl, subs):
    out = []
    for s in tpl:
        try:
            out.append(s.format(**subs))
        except KeyError:
            out.append(s)
    return tuple(out)


def main(n_phish: int = 2000, n_legit: int = 2000, out: str = "data/raw/emails_seed.csv") -> None:
    rows = [("subject", "sender", "reply_to", "body", "label")]
    for _ in range(n_phish):
        subs = {"brand": random.choice(BRANDS), "num": random.randint(10000, 99999)}
        tpl = random.choice(PHISH_TEMPLATES)
        s, f, rt, b = render(tpl, subs)
        rows.append((s, f, rt, b, 1))
    for _ in range(n_legit):
        s, f, rt, b = random.choice(LEGIT_TEMPLATES)
        rows.append((s, f, rt, b, 0))
    random.shuffle(rows[1:])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerows(rows)
    print(f"wrote {len(rows)-1} emails to {out}")


if __name__ == "__main__":
    import sys
    args = sys.argv[1:]
    main(int(args[0]) if args else 2000, int(args[1]) if len(args) > 1 else 2000)
