import re
from app.pii import PIIMasker, luhn_ok

M = PIIMasker(use_presidio=False)


def mask(body, sender="john.smith@bank.example", recips=("sarah.lee@bank.example",), subject="s"):
    return M.mask_case(sender, list(recips), subject, body)


def test_example_from_brief():
    r = mask("John Smith asked me to transfer funds from account 1234567890.")
    assert r.fields["body"] == "[PERSON_001] asked me to transfer funds from account [ACCOUNT_001]."


def test_all_identifier_types_masked():
    body = ("Call Priya Shah on +44 20 7946 0123 or 07700 900456. Email priya.shah@external.example. "
            "Card 4111 1111 1111 1111, IBAN GB29 NWBK 6016 1331 9268 19, sort code 40-11-62, "
            "NI number AB 12 34 56 C, SSN 123-45-6789, passport AB1234567, address 14 Harrow Lane, Reading, RG1 2AB.")
    r = mask(body)
    out = r.fields["body"]
    for raw in ["Priya", "Shah", "7946", "900456", "@external", "4111", "NWBK", "40-11-62", "AB 12", "123-45", "AB1234567", "Harrow", "RG1"]:
        assert raw not in out, (raw, out)
    for t in ["PERSON", "PHONE", "EMAIL", "CARD", "ACCOUNT", "SORT_CODE", "GOV_ID", "ADDRESS"]:
        assert re.search(rf"\[{t}_\d{{3}}\]", out), t
    assert r.privacy_gate_passed


def test_consistent_placeholders_and_aliases():
    r = mask("Oliver Bennett said hi. Later Oliver called again; Bennett is out.", sender="x.y@bank.example")
    out = r.fields["body"]
    ph = re.findall(r"\[PERSON_\d{3}\]", out)
    assert len(set(ph)) == 1 and len(ph) == 3, out


def test_sender_relationship_preserved():
    r = mask("Thanks,\nJohn", sender="john.smith@bank.example")
    assert "[PERSON_001]" in r.fields["body"]
    assert r.fields["sender"] == "[EMAIL_001]"


def test_mappings_contain_originals_for_vault_only():
    r = mask("Account 99887766 belongs to Emily Carter.")
    originals = {m["original_value"] for m in r.mappings}
    assert "99887766" in originals and "Emily Carter" in originals
    assert "99887766" not in r.fields["body"]


def test_benign_text_not_over_masked():
    body = "The Q3 results were announced on Monday. Revenue rose 3% to 1,250 million."
    assert mask(body).fields["body"] == body


def test_luhn():
    assert luhn_ok("4111111111111111")
    assert not luhn_ok("4111111111111112")


def test_residual_scan_blocks_unmasked_digits():
    assert "LONG_DIGIT_SEQUENCE" in PIIMasker.residual_scan("ref 123456789012 here")
    assert PIIMasker.residual_scan("[ACCOUNT_001] and [PERSON_002]") == []


def test_missed_identifier_audit_on_seed_dataset():
    """Every planted identifier in the synthetic dataset must be masked."""
    from app.seed_data import build_dataset, PEOPLE
    names = {p for pair in PEOPLE for p in pair}
    for row in build_dataset():
        r = M.mask_case(row["sender"], row["recipients"], row["subject"], row["body"])
        body = r.fields["body"]
        assert "@" not in body
        assert not re.search(r"\d{8,}", body), (row["email_id"], body)
        assert "7946" not in body and "07700" not in body
        leaked = [n for n in names if re.search(rf"\b{n}\b", body)]
        assert not leaked, (row["email_id"], leaked, body)
