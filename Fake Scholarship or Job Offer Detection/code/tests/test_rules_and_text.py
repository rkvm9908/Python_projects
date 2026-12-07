from app.ml.rules import analyze_rules
from app.ml.text import normalize_text
from app.services import analyze_text, combine, detect_offer_type, verdict_for


def ids(text):
    return {f["id"] for f in analyze_rules(text)["findings"]}


def test_normalize_keeps_signals_as_tokens():
    out = normalize_text("Mail hr@gmail.com or visit bit.ly/abc, pay Rs 2,500 now. Call 9876543210")
    for tok in ("tok_freemail", "tok_shorturl", "tok_money", "tok_phone"):
        assert tok in out


def test_normalize_handles_tamil_and_non_strings():
    assert "செலுத்தவும்" in normalize_text("பணம் செலுத்தவும்")
    assert normalize_text(None) == ""


def test_registration_fee_is_flagged():
    assert "upfront_fee" in ids("Pay Rs 1500 registration fee on UPI to confirm your joining")


def test_negated_fee_is_not_flagged():
    assert "upfront_fee" not in ids("Walk-in at our office. No registration fee. Bring your resume and ID proof.")


def test_negation_does_not_cross_sentences():
    # "no exam." must not cancel the request in the next sentence
    assert "sensitive_info" in ids("no interview no exam. salary 45000. send aadhar and bank passbook photo to confirm")


def test_official_portal_fee_is_softened_not_high():
    r = analyze_rules("The registration fee for the exam is Rs 1,000. Pay on the official website only.")
    assert r["rule_risk"] < 0.35


def test_cheque_scam_detected():
    assert "cheque_scam" in ids("We will mail you a cheque to buy equipment from our approved vendor. Deposit it and send the balance.")


def test_otp_request_detected_and_warning_ignored():
    assert "otp_request" in ids("Please share the OTP sent to your phone to verify your account")
    assert "otp_request" not in ids("Never share your OTP with anyone, we do not ask for it")


def test_shortener_and_freemail_brand():
    assert "suspicious_link" in ids("Download your letter at bit.ly/x1y2")
    assert "freemail_big_brand" in ids("Amazon hiring, send resume to amazon.jobs@gmail.com")


def test_tanglish_and_tamil_patterns():
    assert "upfront_fee" in ids("Joining-ku Rs 2000 deposit pannunga, udane offer letter anuppuvom")
    assert "upfront_fee" in ids("வேலையை உறுதி செய்ய ₹2,000 முன்பணம் செலுத்தவும்")


def test_clean_genuine_message_has_no_flags():
    t = ("Hi Meera, thank you for applying for the Backend Developer role. We would like to schedule an interview "
         "on Wednesday at 11:00 AM IST via Google Meet. Please confirm your availability.")
    assert analyze_rules(t)["findings"] == []


def test_combine_is_noisy_or_and_ml_is_gated():
    assert combine(0.0, 0.3)[0] == 0.0           # unsure model adds nothing
    assert combine(0.0, None)[0] == 0.0          # no model at all
    score, comp = combine(0.5, 1.0)
    assert comp == 0.8 and abs(score - 0.9) < 1e-9
    assert combine(0.0, 1.0)[0] < 0.85           # ML alone can't reach certainty


def test_verdict_thresholds():
    assert verdict_for(0.7) == "high" and verdict_for(0.4) == "suspicious" and verdict_for(0.1) == "low"


def test_offer_type():
    assert detect_offer_type("Free admission to the cricket match tomorrow") == "Unclear"
    assert detect_offer_type("Scholarship results announced, merit scholarship awarded") .startswith("Scholarship")
    assert detect_offer_type("Hiring for the Python role, send resume").startswith("Job")


def test_too_short_text():
    assert analyze_text("Job offer", None)["too_short"] is True


def test_rules_only_mode_works_without_model():
    r = analyze_text("Pay Rs 2500 registration fee on UPI. No interview, 100% guaranteed job. Hurry limited seats!", None)
    assert r["verdict"] == "high" and r["ml"]["available"] is False


def test_snippets_are_complete_and_not_duplicated():
    f = {x["id"]: x for x in analyze_rules("Pay Rs 1,500 registration fee on UPI 9876543210 to confirm")["findings"]}
    snips = f["upfront_fee"]["snippets"]
    assert any("1,500" in s for s in snips)                      # the amount is not cut to "Rs 1"
    assert len({s.lower() for s in snips}) == len(snips)         # no duplicates
