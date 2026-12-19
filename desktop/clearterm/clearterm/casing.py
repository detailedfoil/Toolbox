"""Turns SHOUTING TERMINAL TEXT into normal sentence case, without touching anything that matters.

Kept exactly as read:
  - anything with a digit in it (codes, prices, quantities, dates, sizes: LB-014, £18.40, 110MM, SN8)
  - short letter groups with no vowels (BSP, XX, SN) and known abbreviations (VAT, PVC, SKU)
  - anything the reader wasn't sure of (shown as the original pixels instead)
Everything else is lower-cased, with a capital at the start of each label, heading or sentence.
"""
import re

ACRONYMS = {
    "VAT", "PVC", "PE", "BSP", "SKU", "UK", "ID", "OK", "CCTV", "EAN", "UPC", "POS", "ETA", "PO",
    "SO", "GRN", "LED", "USB", "HDMI", "PIN", "PDF", "EU", "GB", "NI", "ROI", "HSE", "COSHH", "PPE",
    "UPVC", "MDF", "OSB", "PIR", "RCD", "MCB", "SDS", "HSS", "DIY", "TV", "AC", "DC", "IP", "PTFE",
    "ABS", "HDPE", "LDPE", "MDPE", "PP", "PSI", "BS", "EN", "ISO", "CE", "UKCA", "RRP", "YTD",
    "MTD", "WTD", "EOD", "SOD", "C&C", "A/C", "N/A", "I",
}
NAME_LABELS = re.compile(r"\b(NAME|CUSTOMER|ACCOUNT|CONTACT|ATTENTION|ATTN|TOWN|CITY|COUNTY|ADDRESS|STREET|SUPPLIER|BRANCH NAME|STAFF|USER|OPERATOR)\b", re.I)
VOWELS = set("AEIOUYÀÁÂÄÈÉÊËÌÍÎÏÒÓÔÖÙÚÛÜ")
WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+")


def is_code(token):
    """True for anything that should be shown exactly as typed in the terminal."""
    t = token.strip("()[]{}.,;:!?\"'")
    if not t:
        return False
    if any(ch.isdigit() for ch in t):
        return True
    letters = "".join(ch for ch in t if ch.isalpha())
    if not letters:
        return True
    if letters.upper() in ACRONYMS or t.upper() in ACRONYMS:
        return True
    if t.isupper() and len(letters) <= 3 and not (set(letters.upper()) & VOWELS):
        return True
    # letters and arrows or plus signs between them: PVC→PE, A+B
    if re.search(r"[→←+&/]", t) and all(p.upper() in ACRONYMS or len(p) <= 3 for p in re.split(r"[→←+&/]", t) if p):
        return True
    return False


def _lower_word(token):
    if is_code(token):
        return token
    # hyphenated words: END-OF-DAY -> end-of-day, but keep any code parts
    if "-" in token:
        return "-".join(_lower_word(p) if p else p for p in token.split("-"))
    return token.lower()


def _cap_first(s):
    for i, ch in enumerate(s):
        if ch.isalpha():
            return s[:i] + ch.upper() + s[i + 1:]
        if ch.isnumeric():
            return s
    return s


def sentence(text, title=False):
    """Sentence case for a label, heading or description. `title` also capitalises after ' / '."""
    if not text or not any(ch.isalpha() for ch in text):
        return text
    if not _shouting(text):
        return text  # already mixed case: leave it alone
    parts = re.split(r"(\s+)", text)
    out = [p if p.isspace() or not p else _lower_word(p) for p in parts]
    s = "".join(out)
    pieces = re.split(r"(: |\. |\? |! " + (r"| / | - " if title else "") + r")", s)
    return "".join(_cap_first(p) if i % 2 == 0 else p for i, p in enumerate(pieces))


def menu_label(text):
    """Use sentence case in menu descriptions, including title-cased menus.
    Shortcuts are separate pieces and are never passed through this function.
    """
    def word(match):
        token = match.group()
        if is_code(token) or "\x00" in token:
            return token
        def lower(m):
            part = m.group()
            if is_code(part) or part in ("END", "GRP") or (not part.isupper() and not part.istitle()):
                return part
            return part.lower()
        return WORD.sub(lower, token)
    return _cap_first(re.sub(r"\S+", word, text))


def name_case(text):
    """Title Case for a person's or company's name (TEST ACCOUNT -> Test Account)."""
    if not _shouting(text):
        return text
    parts = re.split(r"(\s+)", text)
    out = []
    for p in parts:
        if p.isspace() or not p or is_code(p):
            out.append(p)
        else:
            out.append("-".join(w[:1].upper() + w[1:].lower() if w else w for w in p.split("-")))
    return "".join(out)


def _shouting(text):
    letters = [ch for ch in text if ch.isalpha()]
    return bool(letters) and sum(1 for ch in letters if ch.isupper()) >= 0.8 * len(letters)


def wants_name_case(label):
    return bool(label and NAME_LABELS.search(label))


def wordy(text):
    """True when a value reads as words (a description) rather than a code or number."""
    words = [w for w in text.split() if w]
    if not words:
        return False
    plain = [w for w in words if not is_code(w) and len(WORD.sub("", w)) <= 1 and len(w) >= 2]
    return len(plain) >= max(1, len(words) // 2)
