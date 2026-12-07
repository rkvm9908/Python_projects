"""Text normalisation shared by training and prediction.

Important: this module's functions are referenced by the pickled vectorizer,
so keep the names (`normalize_text`, `TOKEN_PATTERN`) stable.

Unlike the old version, we do NOT throw away links, e-mails, amounts and phone
numbers. For scam detection they are the strongest signals, so each one is
replaced with a placeholder token (tok_shorturl, tok_freemail, tok_money ...).
"""
import re
import unicodedata

FREE_MAIL_DOMAINS = (
    "gmail.com", "yahoo.com", "yahoo.in", "yahoo.co.in", "hotmail.com", "outlook.com",
    "rediffmail.com", "proton.me", "protonmail.com", "ymail.com", "aol.com", "live.com",
    "mail.com", "icloud.com",
)
SHORTENER_DOMAINS = (
    "bit.ly", "tinyurl.com", "cutt.ly", "rb.gy", "is.gd", "goo.gl", "t.ly",
    "shorturl.at", "ow.ly", "tiny.cc", "rebrand.ly", "tr.ee", "s.id",
)

_shorteners = "|".join(re.escape(d) for d in SHORTENER_DOMAINS)
EMAIL_RE = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)", re.I | re.U)
URL_RE = re.compile(
    r"(?:https?://|www\.)[^\s<>\"']+|\b(?:" + _shorteners + r")/[^\s<>\"']*", re.I
)
PHONE_RE = re.compile(
    r"(?:\+?91[\s-]?)?\b[6-9]\d[\dxX*]{6,8}\d{0,2}\b|\b\d{3,4}[-\s][\dxX]{3,4}[-\s]\d{4}\b", re.I
)
MONEY_RE = re.compile(
    r"(?:₹|\brs\.?|\binr\b|\$|\busd\b|\baed\b|\bgbp\b|\bcad\b|\beur\b|€|£)\s?\d[\d,]*(?:\.\d+)?"
    r"(?:\s?(?:k|lakhs?|lpa|crores?|million)\b)?"
    r"|\b\d[\d,]*\s?(?:rupees|dollars|pounds)\b",
    re.I,
)
LONG_NUMBER_RE = re.compile(r"\d{4,}")

# \w covers Latin letters/digits/_ ; the explicit range covers Tamil script
# including vowel signs, which plain \w would split into fragments.
TOKEN_PATTERN = r"(?u)[\w\u0B80-\u0BFF]{2,}"
_STRIP_RE = re.compile(r"[^\w\u0B80-\u0BFF\s]")


def _email_token(match: re.Match) -> str:
    domain = match.group(1).lower()
    return " tok_freemail " if domain in FREE_MAIL_DOMAINS else " tok_email "


def _url_token(match: re.Match) -> str:
    url = match.group(0).lower()
    if any(d in url for d in SHORTENER_DOMAINS):
        return " tok_shorturl "
    return " tok_url "


def normalize_text(text) -> str:
    if not isinstance(text, str):
        return ""
    text = unicodedata.normalize("NFKC", text).lower()
    text = EMAIL_RE.sub(_email_token, text)
    text = URL_RE.sub(_url_token, text)
    text = MONEY_RE.sub(" tok_money ", text)
    text = PHONE_RE.sub(" tok_phone ", text)
    text = LONG_NUMBER_RE.sub(" tok_num ", text)
    text = _STRIP_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()
