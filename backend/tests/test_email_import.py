import io, zipfile
from app.email_parser import parse_rfc822, parse_upload
from app.pii import PIIMasker

RAW = b"""From: Michael Sorensen <msorensen@inboxly.example>
To: Rachel Kim <rkim@northgatebank.example>
Cc: Ingrid Sorensen-Hale <ingrid.sh@mailbox.example>
Date: Tue, 20 Jan 2026 11:00:45 -0500
Subject: Re: My father's accounts
Message-ID: <b@inboxly.example>
In-Reply-To: <a@inboxly.example>
References: <a@inboxly.example>
Content-Type: text/plain; charset="UTF-8"

Rachel,

My father, Arne Sorensen, passed away. Ingrid and I need the account details.

Michael Sorensen
"""


def test_parse_rfc822_headers_threads_and_body():
    e = parse_rfc822(RAW, "email_004")
    assert e.email_id == "email_004"
    assert e.sender == "Michael Sorensen <msorensen@inboxly.example>"
    assert len(e.recipients) == 2 and "Ingrid Sorensen-Hale" in e.recipients[1]
    assert e.subject == "Re: My father's accounts"
    assert e.timestamp.isoformat() == "2026-01-20T16:00:45"  # normalised to UTC
    assert e.thread_id.startswith("THR-") and "inboxly" not in e.thread_id
    assert e.body.startswith("Rachel,")


def test_thread_id_shared_across_replies():
    first = RAW.replace(b"In-Reply-To: <a@inboxly.example>\nReferences: <a@inboxly.example>\n", b"").replace(b"<b@inboxly", b"<a@inboxly")
    assert parse_rfc822(first, "x").thread_id == parse_rfc822(RAW, "y").thread_id


def test_display_names_and_family_members_masked():
    e = parse_rfc822(RAW, "e")
    r = PIIMasker(use_presidio=False).mask_case(e.sender, e.recipients, e.subject, e.body)
    out = r.fields["body"] + " ".join(r.fields["recipients"]) + r.fields["sender"]
    for raw in ["Michael", "Sorensen", "Rachel", "Ingrid", "Arne", "inboxly", "@"]:
        assert raw not in out, (raw, out)
    body = r.fields["body"]
    # Arne Sorensen is a different person from Michael Sorensen
    import re
    assert len(set(re.findall(r"\[PERSON_\d{3}\]", body))) >= 4, body


def test_zip_upload_limits_and_skips():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("mail/email_001.txt", RAW)
        z.writestr("__MACOSX/._email_001.txt", b"junk")
        z.writestr("evil.exe", b"MZ")
    emails, errors = parse_upload("batch.zip", buf.getvalue(), id_prefix="T-")
    assert [e.email_id for e in emails] == ["T-email_001"]
    assert any("only .eml/.txt" in x["error"] for x in errors)
    assert parse_upload("x.zip", b"not a zip")[0] == []


def test_zip_upload_via_api(client, headers):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("email_101.txt", RAW)
        z.writestr("email_102.eml", RAW.replace(b"passed away", b"wants to wire funds urgently today and bypass the approval"))
    r = client.post("/api/emails/upload?id_prefix=REAL-", files={"file": ("emails.zip", buf.getvalue(), "application/zip")}, headers=headers)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ingested"] == 2 and {x["email_id"] for x in j["results"]} == {"REAL-email_101", "REAL-email_102"}
    d = client.get("/api/emails/REAL-email_101", headers=headers).json()
    assert d["thread_id"].startswith("THR-") and "Sorensen" not in d["body_masked"] and "Sorensen" not in d["sender_masked"]
