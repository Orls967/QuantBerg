from qb.extract.pii import nik_hash, mask_name, email_ok, email_domain, phone_last3


def test_mask_name():
    assert mask_name("Budi Santoso") == "B*** S******"
    assert mask_name(None) is None


def test_nik_hash_deterministic_hex64():
    h = nik_hash("3171012345678901")
    assert h == nik_hash(" 3171012345678901 ")
    assert len(h) == 64 and all(c in "0123456789abcdef" for c in h)
    assert nik_hash("") is None


def test_email_validation():
    assert email_ok("budi@gmail.com")
    assert not email_ok("budi@")
    assert not email_ok("budi.gmail.com")
    assert email_domain("Budi@GMAIL.com") == "gmail.com"
    assert email_domain("budi@") is None
    assert phone_last3("081234567890") == "890"
