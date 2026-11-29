"""Unit tests for VendorFlow's deterministic checks. No network/AI needed."""
import validators as v


def test_gstin_check_digit_valid():
    g = "07AAKCS1234F1Z"
    ok, _ = v.check_gstin_format(g + v.gstin_check_digit(g))
    assert ok


def test_gstin_rejects_bad_check_digit():
    ok, msg = v.check_gstin_format("07AAKCS1234F1Z9")  # wrong last char
    assert not ok and "check digit" in msg


def test_pan_format():
    assert v.check_pan_format("AAKCS1234F")[0]
    assert not v.check_pan_format("AAKCS1234")[0]
    assert not v.check_pan_format("12345AAKCS")[0]


def test_ifsc_format():
    assert v.check_ifsc("HDFC0001234")[0]
    assert not v.check_ifsc("HDFC1234567")[0]   # 5th char must be 0


def test_pan_must_match_gstin():
    assert v.check_pan_in_gstin("07AAKCS1234F1ZK", "AAKCS1234F")[0]
    assert not v.check_pan_in_gstin("07AAKCS1234F1ZK", "BBBBB1234B")[0]


def test_state_code_match():
    assert v.check_state("07AAKCS1234F1ZK", "Delhi")[0]
    assert not v.check_state("29AABCC7890J1Z4", "Maharashtra")[0]  # 29 = Karnataka


def test_fuzzy_name_matching():
    # abbreviations and case should still match
    assert v.name_similarity("SHARMA TRADERS PVT LTD", "Sharma Traders Private Limited") >= 92
    assert v.name_similarity("PHOENIX INFOTECH LLP", "Coastal Foods Pvt Ltd") < 50


def test_duplicate_bank_account_is_caught():
    master = [{"vendor_id": "V001", "legal_name": "MEHTA ELECTRONICS PVT LTD",
               "gstin": "07AABCM1234E1Z5", "bank_account": "50100012345678"}]
    form = {"bank_account": "50100012345678", "gstin": "27AACFP3456H1Z7"}
    results = v.check_duplicates(form, master)
    assert any(not ok and sev == "critical" for ok, msg, sev in results)


def test_clean_vendor_has_no_duplicates():
    master = [{"vendor_id": "V001", "legal_name": "X", "gstin": "07AABCM1234E1Z5",
               "bank_account": "50100012345678"}]
    form = {"bank_account": "999999999999", "gstin": "27AACFP3456H1Z7"}
    assert all(ok for ok, msg, sev in v.check_duplicates(form, master))