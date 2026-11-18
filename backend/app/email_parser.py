"""Parse raw RFC-822 emails (.eml / .txt) and ZIP archives of them into EmailIn records.

Untrusted input: no attachment is executed or written to disk; ZIP members are read in
memory with count/size limits and path names are ignored except for their extension.
Only text/plain bodies are used (HTML parts are converted to rough text as a fallback).
"""
from __future__ import annotations

import email
import email.utils
import hashlib
import io
import re
import zipfile
from datetime import timezone
from email import policy
from typing import Dict, List, Optional, Tuple

from .schemas import EmailIn

MAX_MEMBERS = 2000
MAX_MEMBER_BYTES = 2_000_000
MAX_TOTAL_BYTES = 50_000_000
ALLOWED_EXT = (".eml", ".txt", ".msg.txt")

_TAG_RE = re.compile(r"<[^>]+>")
_MSGID_RE = re.compile(r"<([^>]+)>")


def _addr_list(msg, *headers: str) -> List[str]:
    vals: List[str] = []
    for h in headers:
        vals.extend(msg.get_all(h, []) or [])
    out = []
    for name, addr in email.utils.getaddresses([str(v) for v in vals]):
        if not addr:
            continue
        out.append(f"{name} <{addr}>" if name else addr)
    return out


def _body(msg) -> str:
    part = msg.get_body(preferencelist=("plain",)) if hasattr(msg, "get_body") else None
    if part is not None:
        try:
            return part.get_content().strip()
        except Exception:
            pass
    html = msg.get_body(preferencelist=("html",)) if hasattr(msg, "get_body") else None
    if html is not None:
        try:
            return _TAG_RE.sub(" ", html.get_content()).strip()
        except Exception:
            pass
    payload = msg.get_payload(decode=True)
    if isinstance(payload, bytes):
        return payload.decode("utf-8", errors="replace").strip()
    return str(msg.get_payload() or "").strip()


def _thread_id(msg) -> Optional[str]:
    refs = _MSGID_RE.findall(str(msg.get("References", "")))
    root = refs[0] if refs else None
    if not root:
        irt = _MSGID_RE.findall(str(msg.get("In-Reply-To", "")))
        root = irt[0] if irt else None
    if not root:
        mid = _MSGID_RE.findall(str(msg.get("Message-ID", "")))
        root = mid[0] if mid else None
    if not root:
        return None
    # Message-IDs can embed addresses/domains; store a stable hash, not the raw value.
    return "THR-" + hashlib.sha256(root.encode()).hexdigest()[:12].upper()


def parse_rfc822(raw: bytes, fallback_id: str, id_prefix: str = "") -> EmailIn:
    msg = email.message_from_bytes(raw, policy=policy.default)
    sender = (_addr_list(msg, "From") or ["unknown@unknown.invalid"])[0]
    recipients = _addr_list(msg, "To", "Cc") or ["undisclosed-recipients@unknown.invalid"]
    ts = None
    if msg.get("Date"):
        try:
            dt = email.utils.parsedate_to_datetime(str(msg["Date"]))
            ts = dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt
        except (TypeError, ValueError):
            ts = None
    body = _body(msg) or "(empty body)"
    stem = re.sub(r"[^A-Za-z0-9_\-\.]", "_", fallback_id)[:48]
    return EmailIn(
        email_id=f"{id_prefix}{stem}"[:64],
        sender=sender[:256],
        recipients=[r[:256] for r in recipients[:50]],
        subject=str(msg.get("Subject", ""))[:500],
        body=body[:20000],
        timestamp=ts,
        thread_id=_thread_id(msg),
    )


def parse_upload(filename: str, data: bytes, id_prefix: str = "") -> Tuple[List[EmailIn], List[Dict[str, str]]]:
    """Returns (emails, errors). Accepts a single .eml/.txt or a .zip of them."""
    name = (filename or "upload").lower()
    emails: List[EmailIn] = []
    errors: List[Dict[str, str]] = []
    if name.endswith(".zip"):
        try:
            zf = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            return [], [{"file": filename, "error": "not a valid ZIP archive"}]
        members = [i for i in zf.infolist() if not i.is_dir()]
        if len(members) > MAX_MEMBERS:
            return [], [{"file": filename, "error": f"too many files (max {MAX_MEMBERS})"}]
        total = 0
        for info in sorted(members, key=lambda i: i.filename):
            base = info.filename.rsplit("/", 1)[-1]
            if base.startswith(".") or "__MACOSX" in info.filename:
                continue
            if not base.lower().endswith(ALLOWED_EXT):
                errors.append({"file": base[:80], "error": "skipped: only .eml/.txt files are imported"})
                continue
            if info.file_size > MAX_MEMBER_BYTES:
                errors.append({"file": base[:80], "error": "skipped: file too large"})
                continue
            total += info.file_size
            if total > MAX_TOTAL_BYTES:
                errors.append({"file": base[:80], "error": "stopped: archive exceeds total size limit"})
                break
            try:
                emails.append(parse_rfc822(zf.read(info), base.rsplit(".", 1)[0], id_prefix))
            except Exception as exc:
                errors.append({"file": base[:80], "error": f"could not parse: {type(exc).__name__}"})
        return emails, errors
    if name.endswith(ALLOWED_EXT):
        try:
            return [parse_rfc822(data, filename.rsplit("/", 1)[-1].rsplit(".", 1)[0], id_prefix)], []
        except Exception as exc:
            return [], [{"file": filename[:80], "error": f"could not parse: {type(exc).__name__}"}]
    return [], [{"file": filename[:80], "error": "unsupported file type"}]
