"""Explainable red-flag engine.

Every rule says *why* it fired and *where* in the text, so the user sees
reasons instead of a bare percentage. Rules are combined with a "noisy-OR":
each independent red flag raises the risk, but no single weak flag can reach
"high risk" alone.

Honest limitation: rules are pattern based. A scammer who avoids these
patterns will not trigger them, and a genuine message can mention fees or
OTPs (we try to reduce false alarms with negation / "official portal" /
"anti-fraud warning" handling, but it is not perfect).
"""
import re
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

from .text import EMAIL_RE, FREE_MAIL_DOMAINS, SHORTENER_DOMAINS

F = re.I | re.U
CUR = r"(?:₹|\brs\.?|\binr\b|\$|\busd\b|\baed\b|\bgbp\b|\bcad\b|€|£)"
AMT = CUR + r"\s?\d[\d,]*(?:\.\d+)?"

Span = Tuple[int, int]


@dataclass
class Rule:
    id: str
    label: str
    explanation: str
    weight: float
    patterns: Sequence[str] = ()
    negatable: bool = False   # skip a match that is directly negated ("no registration fee")
    soften: bool = False      # reduce weight if text points to an official portal / has an anti-fraud warning
    finder: Optional[Callable[[str], List[Span]]] = None
    _compiled: list = field(default_factory=list, repr=False)

    def __post_init__(self):
        self._compiled = [re.compile(p, F) for p in self.patterns]

    def find(self, text: str) -> List[Span]:
        if self.finder:
            return self.finder(text)
        spans: List[Span] = []
        for rx in self._compiled:
            spans.extend(m.span() for m in rx.finditer(text))
        return spans


# --------------------------------------------------------------------------
# special finders
# --------------------------------------------------------------------------
BIG_BRANDS = (
    "amazon", "google", "microsoft", "meta", "facebook", "tesla", "apple", "tcs", "infosys",
    "wipro", "hcl", "accenture", "cognizant", "capgemini", "deloitte", "flipkart", "zomato",
    "swiggy", "paytm", "sbi", "hdfc", "icici", "reliance", "tata", "hindustan unilever",
    "ola", "uber", "netflix", "ibm", "oracle", "zoho",
)
_brand_rx = re.compile(r"\b(?:" + "|".join(re.escape(b) for b in BIG_BRANDS) + r")\b", F)


def _freemail_spans(text: str) -> List[Span]:
    return [m.span() for m in EMAIL_RE.finditer(text) if m.group(1).lower() in FREE_MAIL_DOMAINS]


def _freemail_with_brand(text: str) -> List[Span]:
    spans = _freemail_spans(text)
    if spans and _brand_rx.search(text):
        return spans + [m.span() for m in _brand_rx.finditer(text)]
    return []


def _freemail_alone(text: str) -> List[Span]:
    # only the weak "free e-mail" flag when no big brand is involved
    return [] if _brand_rx.search(text) else _freemail_spans(text)


_shortener_rx = re.compile(
    r"\b(?:" + "|".join(re.escape(d) for d in SHORTENER_DOMAINS) + r")(?:/\S*)?", F
)
_odd_tld_rx = re.compile(r"https?://[^\s]+\.(?:xyz|top|click|site|buzz|work|monster|icu|cfd)\b[^\s]*", F)


def _suspicious_links(text: str) -> List[Span]:
    return [m.span() for m in _shortener_rx.finditer(text)] + [m.span() for m in _odd_tld_rx.finditer(text)]


# --------------------------------------------------------------------------
# rules
# --------------------------------------------------------------------------
FEE_NOUNS = (
    r"registration|processing|security|training|verification|documentation|clearance|joining|"
    r"medical|uniform|kit|laptop|caution|guarantee|certificate|visa|agent|stamp duty|insurance|"
    r"booking|membership|screening|administrative|admin|id card|starter|shipping|delivery|"
    r"background verification|hall ticket"
)

RULES: List[Rule] = [
    Rule(
        "upfront_fee", "Asks you to pay money first",
        "Real employers and scholarship bodies do not charge you to give you a job or a scholarship. "
        "Fees named like 'registration', 'security deposit', 'kit' or 'processing' are the classic scam pattern.",
        0.55,
        patterns=[
            r"\b(?:" + FEE_NOUNS + r")\s+(?:fee|fees|charges?|amount|deposit|money|payment)\b",
            r"\b(?:pay|send|transfer|deposit|remit|submit|kattunga|kudunga|pannunga)\b[^.\n!?]{0,45}?" + AMT,
            AMT + r"[\d,]*[^.\n!?]{0,25}?\b(?:deposit|pay|fee|charges?|advance|kattunga|kudunga|pannunga)\b",
            r"\b(?:caution|security|refundable)\s+(?:deposit|money|amount)\b",
            # A mandatory paid kit/package before joining is a strong upfront-payment signal.
            r"\b(?:purchase|buy|order)\b[^.\n!?]{0,80}?\b(?:starter\s+training|training|starter|joining|uniform|equipment)\s+(?:kit|package)\b[^.\n!?]{0,35}?\bfor\s+" + AMT,
            r"\b(?:must|required to|have to|need to)\s+(?:purchase|buy|order)\b[^.\n!?]{0,80}?\b(?:starter\s+training|training|starter|joining|uniform|equipment)\s+(?:kit|package)\b[^.\n!?]{0,35}?\bfor\s+" + AMT,
            r"\b(?:deposit|advance)\s+(?:pannunga|kudunga|kattunga)\b",
            r"முன்பணம்|பதிவு கட்டணம்|கட்டணம்\s+செலுத்த|பணம்\s+செலுத்த|செலுத்தவும்",
            r"\bpay\s+(?:\d[\d,]*\s?(?:lakh|lakhs|k|crore)?)\s+to\s+(?:our|the)\s+(?:officer|agent|manager)\b",
        ],
        negatable=True, soften=True,
    ),
    Rule(
        "refundable_promise", "Promises the money will be 'refunded'",
        "'Fully refundable' or 'returned after joining' is used to make an advance payment look safe. It is not.",
        0.30,
        patterns=[r"\brefundable\b", r"\bwill be (?:refunded|returned)\b", r"\breturned with (?:commission|profit)\b"],
        negatable=True, soften=True,
    ),
    Rule(
        "payment_channel", "Wants payment through UPI, wallet, gift cards or similar",
        "Companies do not collect joining or scholarship money on personal UPI / wallet / gift-card channels.",
        0.50,
        patterns=[
            r"\b(?:pay|send|transfer|deposit|remit|kattunga|kudunga|pannunga)\b[^.\n!?]{0,60}?"
            r"\b(?:upi|gpay|google pay|phonepe|paytm|bhim|western union|gift cards?|bitcoin|crypto|usdt)\b",
            r"\b(?:upi|gpay|google pay|phonepe|paytm)\b\s*(?:id|no\.?|number|:)?\s*\d{8,}",
            r"\bgift cards?\b",
            r"\bhr manager account\b|\bour (?:bank )?account\b|\baccount given below\b",
            r"\bmoney order\b",
        ],
        negatable=True, soften=True,
    ),
    Rule(
        "sensitive_info", "Asks for ID / bank details",
        "Aadhaar, PAN, passbook, card or bank-account details should only be given on a verified official portal "
        "after you have confirmed the offer is real.",
        0.55,
        patterns=[
            r"\b(?:send|share|submit|provide|enter|give|reply with|update|verify|keep ready|anuppunga|share pannunga)\b[^.\n!?]{0,70}?"
            r"(?:aadhaar|aadhar|pan card|\bpan\b|passport|passbook|bank (?:account|details|statement)|account number|"
            r"debit card|credit card|card number|expiry|\bcvv\b|net ?banking|ஆதார்|வங்கி கணக்கு)",
            r"(?:aadhaar|aadhar|passbook|account number|ஆதார்)[^.\n!?]{0,40}?\b(?:send|share|whatsapp|anuppunga)\b",
            r"\b(?:send|share|upload)\b[^.\n!?]{0,30}?\bwhatsapp\b[^.\n!?]{0,30}?(?:aadhaar|aadhar|pan|passbook)",
            r"\b(?:update|complete)\s+(?:your\s+)?kyc\b",
        ],
        negatable=True, soften=True,
    ),
    Rule(
        "otp_request", "Asks for an OTP",
        "An OTP is a one-time key to your account or money. No genuine recruiter or scholarship office needs it.",
        0.60,
        patterns=[
            r"\b(?:send|share|enter|give|tell|reply with|verify with|anuppunga|share pannunga)\b[^.\n!?]{0,40}?\botp\b",
            r"\botp\b[^.\n!?]{0,40}?\b(?:send|share|enter|verify|anuppunga)\b",
            r"\botp\b[^.\n!?]{0,25}?(?:sent|received|just sent)",
            r"ஓடிபி|\botp-?ஐ",
        ],
        negatable=True, soften=True,
    ),
    Rule(
        "guaranteed_no_process", "'Guaranteed' selection with no interview or exam",
        "Genuine hiring and scholarship selection involves an interview, test or documents review. "
        "'No interview, 100% guaranteed' means someone is selling you a fake result.",
        0.45,
        patterns=[
            r"\bno\s+(?:interview|exam|test)\b", r"\bwithout\s+(?:any\s+)?(?:interview|exam|test)\b",
            r"\b100\s?%\s?(?:guarantee|guaranteed|job guarantee|placement|visa|selection|safe|success)\b",
            r"\b100 percent (?:guarantee|guaranteed|visa|safe|success)\b",
            r"\bguaranteed\s+(?:job|selection|admission|income|placement|visa|return|returns)\b",
            r"\bdirect selection\b", r"\bback ?door\b", r"\bselection is (?:direct|confirmed)\b",
            r"\bno\s+(?:resume|qualifications?)\s+(?:needed|required)\b",
            r"\b(?:interview|exam|test)\s+(?:edhuvum\s+)?(?:illa|illai)\b",
            r"நேர்காணல் இல்லாமல்|தேர்வு இல்லாமல்",
        ],
    ),
    Rule(
        "unrealistic_pay", "Pay that is too good for the work",
        "Large daily/weekly pay for little or no skill is the bait in most work-from-home and task scams.",
        0.40,
        patterns=[
            r"\bearn(?:ing|s)?\s+(?:up to\s+)?" + CUR + r"\s?[\d,]+(?:\s?[-–]\s?[\d,]+)?\s*(?:per|/|a)\s*(?:day|daily|week|hour)\b",
            CUR + r"\s?[\d,]+\s*(?:per day|daily|a day|per week|per hour)\b",
            r"\bdaily\s+(?:income|earning|earnings|payment)\b",
            r"\b(?:\d{3,6})\s+per\s+day\b",
            r"\bno\s+investment\b",
            r"\b(?:double|2x|triple)\s+(?:your\s+)?(?:money|returns?)\b|\bdouble aagiduvanga\b|\bguaranteed profit\b",
            r"\bdaily\s+\d{3,6}\s+sambadh?ikalam\b|\bsambadh?ikalam\b|\bsambadikalam\b|சம்பாதிக்கலாம்",
            r"\b(?:work from home|wfh|online job)\b[^.\n!?]{0,60}?\b(?:earn|income)\b",
        ],
    ),
    Rule(
        "task_scam", "Looks like a 'tasks / likes / reviews' job scam",
        "Jobs that pay you to like videos, rate hotels or finish 'tasks' - and later ask for a deposit - are a "
        "well-known scam format. The first small payout is bait.",
        0.50,
        patterns=[
            r"\b(?:liking|like|rating|rate|reviewing)\s+(?:youtube|instagram|videos?|hotels?|reels?|google maps|products?)\b",
            r"\b(?:complete|finish|doing)\s+(?:\d+\s+)?(?:simple\s+|easy\s+)?tasks?\b",
            r"\b(?:prepaid|task)\s+(?:task|wallet)\b|\bunlock (?:higher|salary|level)\b",
            r"\bcopy\s*paste\b|\bsimple tasks?\b|\beasy work\b",
            r"\bvideo like panna\b",
        ],
    ),
    Rule(
        "pressure_tactics", "Creates artificial urgency",
        "Scammers rush you so you do not stop to verify. Genuine organisations give you time and a proper channel.",
        0.30,
        patterns=[
            r"\bhurry(?:\s+up)?\b", r"\blimited\s+seats?\b", r"\bonly\s+\d+\s+(?:seats?|vacancies|slots|posts)\s+(?:left|remaining)\b",
            r"\bseats?\s+(?:are\s+)?(?:closing|filling)\b", r"\blast date (?:is )?today\b", r"\btoday only\b",
            r"\b(?:expires?|expire)\s+today\b", r"\bwithin\s+(?:24|48|2)\s+hours?\b", r"\bact now\b",
            r"\b(?:payment|fee|deposit)\b[^.\n!?]{0,45}\b(?:must be paid|must be completed|complete(?:d)?|today|immediately|before joining)\b",
            r"\b(?:today|immediately)\b[^.\n!?]{0,35}\b(?:payment|fee|deposit)\b",
            r"\bonly\s+\d+\s+(?:seats?|vacancies)\s+left\b", r"\bmidnight\b", r"\bclosing in\b",
            r"\binnaiku last date\b|இன்று கடைசி",
            r"\bor your offer will be cancelled\b|\baccount will be blocked\b",
        ],
    ),
    Rule(
        "offplatform_contact", "Pushes you to WhatsApp / Telegram only",
        "Real recruiters use company e-mail or official portals. 'Contact only on WhatsApp/Telegram' hides the "
        "sender and keeps you off monitored channels.",
        0.30,
        patterns=[
            r"\btelegram\b",
            r"\b(?:contact|message|msg|reach|chat|call)\b[^.\n!?]{0,45}?\bwhatsapp\b",
            r"\bwhatsapp\s+only\b|\bonly\s+(?:on|via|through)\s+whatsapp\b|\bwhatsapp-?la\s+mattum\b|வாட்ஸ்அப்பில் மட்டும்",
            r"\bjoin\b[^.\n!?]{0,25}\bwhatsapp group\b",
        ],
    ),
    Rule(
        "freemail_big_brand", "Big-company name but a free e-mail address",
        "Amazon, Google, TCS etc. do not recruit from gmail/yahoo addresses. Check the sender domain carefully.",
        0.40, finder=_freemail_with_brand,
    ),
    Rule(
        "freemail_contact", "Contact is a free e-mail address",
        "Small employers do use Gmail, so this alone is a weak signal - but verify the company independently.",
        0.12, finder=_freemail_alone,
    ),
    Rule(
        "suspicious_link", "Contains a shortened or odd link",
        "Shortened links hide the real website. Official offers and scholarships point to the organisation's own domain.",
        0.45, finder=_suspicious_links,
    ),
    Rule(
        "click_to_claim", "Asks you to click a link to claim / verify",
        "Phishing messages push you to a link to 'claim', 'verify' or 'update' something so they can capture your details.",
        0.30,
        patterns=[r"\bclick\s+(?:on\s+)?(?:here|the link|this link|below|the short link)\b[^.\n!?]{0,40}?"
                  r"(?:claim|verify|update|kyc|pay|register|download|receive|enter)",
                  r"\b(?:claim|verify|update)\b[^.\n!?]{0,25}\b(?:at|using|via)\s+(?:the\s+)?link\b"],
    ),
    Rule(
        "prize_unsolicited", "Says you 'won' or were picked without applying",
        "You cannot win a scholarship or job in a lottery or lucky draw you never entered.",
        0.40,
        patterns=[r"\blucky\s+(?:draw|winner)\b", r"\blottery\b", r"\byou\s+(?:have\s+)?won\b",
                  r"\bwithout\s+(?:even\s+)?appl(?:ying|ication)\b", r"\bwin\s+a\s+full\s+scholarship\b"],
    ),
    Rule(
        "cheque_scam", "Cheque / equipment-purchase scam pattern",
        "'We'll mail you a cheque, deposit it and send the balance to our vendor' is a classic overpayment scam: "
        "the cheque bounces later and you lose the money you sent.",
        0.65,
        patterns=[
            r"\bche(?:que|ck)\b[^.\n]{0,100}?(?:deposit|vendor|equipment|balance|forward|transfer)",
            r"\b(?:deposit|cash)\b[^.\n]{0,40}?\bche(?:que|ck)\b",
            r"\b(?:purchase|buy)\b[^.\n]{0,50}?\bfrom\s+(?:our\s+)?(?:approved\s+)?vendor\b",
            r"\b(?:send|forward|transfer)\s+(?:the\s+)?(?:remaining|extra|excess|balance)\b",
            r"\bwrapped?\b[^.\n]{0,40}\b(?:car|vehicle)\b",
        ],
    ),
]
RULE_BY_ID = {r.id: r for r in RULES}

# --------------------------------------------------------------------------
# context helpers
# --------------------------------------------------------------------------
_BEFORE_NEG = re.compile(
    r"\b(?:no|not|never|without|zero|nil|free|don'?t|do not|won'?t)\b(?:[ \t]+\w+){0,3}[ \t,]*$", F)
_AFTER_NEG = re.compile(
    r"^\W*(?:is |are |will be |at any stage )?(?:not (?:required|charged|applicable|needed|collected)|free|waived|nil|"
    r"illa(?:i)?|இல்லை|தேவையில்லை)", F)
_WARNING = re.compile(
    r"\b(?:never|do(?:es)? not|don'?t)\s+(?:ask|charge|collect|accept|demand|request)[^.\n]{0,50}?"
    r"(?:money|payment|fees?|otp|bank|passwords?)\b"
    r"|\b(?:no|zero)\s+(?:fees?|charges?|payment)\b[^.\n]{0,30}"
    r"|\bdo not (?:pay|share|send)\s+(?:anyone|any\s+money|these details|your (?:otp|password|pin))"
    r"|\bbeware of (?:fraud|fake|scam)"
    r"|\bno (?:payment|fee) is (?:required|charged)"
    r"|\bpayment edhuvum kekka maattom\b|கட்டணம் எதுவும் இல்லை|கட்டணம் இல்லை",
    F)
_OFFICIAL = re.compile(
    r"\b(?:official|secured?|hr|employee|candidate|applicant|admission|placement|goaps|nsp|college|university|"
    r"applicant)\s+(?:website|portal|web portal|erp portal)\b|\.gov\.in\b|\.nic\.in\b|\.ac\.in\b|\.edu\b"
    r"|\bnational scholarship portal\b|அதிகாரப்பூர்வ", F)
_INFORMAL = re.compile(
    r"\b(?:whatsapp|telegram|upi|gpay|google pay|phonepe|paytm|bhim|gift cards?)\b|\b(?:" +
    "|".join(re.escape(d) for d in SHORTENER_DOMAINS) + r")\b", F)


def _directly_negated(text: str, span: Span) -> bool:
    s, e = span
    before = text[max(0, s - 32):s]
    after = text[e:e + 45]
    return bool(_BEFORE_NEG.search(before) or _AFTER_NEG.search(after))


def _merge(spans: List[Tuple[int, int, str]]) -> List[Tuple[int, int, List[str]]]:
    """Merge overlapping spans, keeping the set of rule ids that touch each segment."""
    if not spans:
        return []
    spans = sorted(spans)
    merged: List[list] = []
    for s, e, rid in spans:
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
            if rid not in merged[-1][2]:
                merged[-1][2].append(rid)
        else:
            merged.append([s, e, [rid]])
    return [(s, e, ids) for s, e, ids in merged]


def _snippets(text: str, spans: List[Span], limit: int = 3) -> List[str]:
    """Readable evidence: longest spans first, skip ones contained in another, no duplicates."""
    uniq = sorted(set(spans), key=lambda sp: (sp[0] - sp[1], sp[0]))
    kept: List[Span] = []
    for s, e in uniq:
        if not any(s >= ks and e <= ke for ks, ke in kept):
            kept.append((s, e))
    kept.sort()
    out, seen = [], set()
    for s, e in kept:
        snip = text[s:e].strip()[:90]
        if snip.lower() not in seen:
            seen.add(snip.lower())
            out.append(snip)
    return out[:limit]


def analyze_rules(text: str) -> dict:
    official = bool(_OFFICIAL.search(text))
    informal = bool(_INFORMAL.search(text))
    warning = bool(_WARNING.search(text))

    findings = []
    all_spans: List[Tuple[int, int, str]] = []
    notes: List[str] = []
    survive = 1.0

    for rule in RULES:
        spans = rule.find(text)
        if rule.negatable:
            spans = [sp for sp in spans if not _directly_negated(text, sp)]
        if not spans:
            continue
        weight = rule.weight
        softened = None
        if rule.soften:
            if warning:
                weight *= 0.3
                softened = "The message itself contains an anti-fraud warning / says no fee is charged."
            elif official and not informal:
                weight *= 0.4
                softened = "It mentions an official portal/website and no informal payment channel - still open that site yourself, do not use links from the message."
        survive *= (1.0 - weight)
        findings.append({
            "id": rule.id,
            "label": rule.label,
            "explanation": rule.explanation,
            "weight": round(weight, 3),
            "softened": softened,
            "spans": sorted(set(spans)),
            "snippets": _snippets(text, spans),
        })
        all_spans.extend((s, e, rule.id) for s, e in spans)

    findings.sort(key=lambda f: f["weight"], reverse=True)
    if warning:
        notes.append("The text contains an anti-fraud warning (for example 'we never ask for payment'). "
                     "Scammers copy such lines too, so still verify the sender.")
    return {
        "findings": findings,
        "rule_risk": round(1.0 - survive, 4),
        "spans": _merge(all_spans),
        "notes": notes,
    }
