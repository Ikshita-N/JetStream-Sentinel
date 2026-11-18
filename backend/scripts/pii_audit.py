"""Audit PII masking on a folder or ZIP of raw emails (.eml/.txt) WITHOUT ingesting them.

    python scripts/pii_audit.py path/to/emails.zip [--show]

Checks, per email, on the masked subject + body:
  * header display-name tokens (people named in From/To/Cc) still visible
  * email addresses, 6+ digit runs, residual-scan hits
  * remaining capitalised words that are not common English/finance words (possible names)
Prints aggregate counts; --show also prints each suspect token (local console only).
Nothing is written to disk.
"""
from __future__ import annotations

import argparse
import collections
import email.utils
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.email_parser import parse_upload  # noqa: E402
from app.pii import NOT_NAMES, PIIMasker, RE_PLACEHOLDER  # noqa: E402

COMMON = set("""
i a the and or but if to of in on at for from by with as is are was were be been it this that these those my your our their his her
re fw fwd hi hello dear thanks thank regards best cheers kind sincerely please yes no ok okay sure also just so then
monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december
q1 q2 q3 q4 ira roth rmd tod cd etf etfs llc inc ltd plc us usa uk eu nyse nasdaq sec finra fdic irs cpa cfp ceo cfo coo vp
account accounts bank banking banker private wealth advisor adviser client clients estate trust fund funds bond bonds stock stocks
shares market markets trading trade buy sell order orders price cash balance wire transfer payment portfolio review update
we you he she they let can will would could should may might must do does did have has had not don't i'm i'll i've it's that's
what when where why how who which there here now today tomorrow yesterday week month year morning afternoon evening
good great sorry happy glad sure absolutely understood noted urgent important confidential note attached please
""".split())
CAP = re.compile(r"\b[A-Z][a-z]{2,}\b")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--no-presidio", action="store_true")
    a = ap.parse_args()
    p = pathlib.Path(a.path)
    if p.is_dir():
        emails = []
        for f in sorted(p.iterdir()):
            if f.suffix.lower() in (".eml", ".txt"):
                emails += parse_upload(f.name, f.read_bytes())[0]
    else:
        emails, errs = parse_upload(p.name, p.read_bytes())
        for e in errs:
            print("parse:", e)
    masker = PIIMasker(use_presidio=not a.no_presidio)
    print(f"Emails: {len(emails)}   PII engine: {masker.presidio_status}")
    leaks = collections.Counter()
    suspects = collections.Counter()
    entity_totals = collections.Counter()
    clean = 0
    for e in emails:
        r = masker.mask_case(e.sender, e.recipients, e.subject, e.body)
        for k, v in r.entity_counts.items():
            entity_totals[k] += v
        text = RE_PLACEHOLDER.sub(" ", f"{r.fields['subject']}\n{r.fields['body']}")
        names = set()
        for raw in [e.sender] + e.recipients:
            disp, _ = email.utils.parseaddr(raw)
            names |= {t for t in re.split(r"[\s\-]+", disp) if len(t) > 2 and t[0].isupper()}
        found = False
        for n in names:
            if re.search(rf"\b{re.escape(n)}\b", text):
                leaks["header-name-visible"] += 1
                found = True
                if a.show:
                    print(f"  {e.email_id}: header name visible -> {n}")
        if "@" in text:
            leaks["email-address"] += 1
            found = True
        if re.search(r"\d{6,}", text):
            leaks["6+digit-run"] += 1
            found = True
        if r.residual_findings:
            leaks["residual-scan:" + ",".join(r.residual_findings)] += 1
            found = True
        for w in CAP.findall(text):
            if w.lower() not in COMMON and w.lower() not in NOT_NAMES:
                suspects[w] += 1
        clean += not found
    print("Entities masked:", dict(entity_totals))
    print(f"Emails with no detected leak: {clean}/{len(emails)}")
    print("Leak checks:", dict(leaks) or "none")
    print(f"Remaining capitalised words to eyeball ({len(suspects)} unique; companies/tickers/places expected):")
    print("  " + ", ".join(f"{w}({c})" for w, c in suspects.most_common(80)))


if __name__ == "__main__":
    main()
