"""Rule-based understanding. Runs locally: no customer text leaves the server."""
import re

LATIN = re.compile(r"^[a-z0-9' ]+$")


def has(text: str, words) -> bool:
    """Latin phrases match whole words; Hindi/Tamil match as substrings."""
    for w in words:
        if LATIN.match(w):
            if re.search(rf"\b{re.escape(w)}\b", text):
                return True
        elif w in text:
            return True
    return False


def tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[\s,.!?।;:]+", text) if t]


def detect_lang(text: str) -> str | None:
    if re.search(r"[\u0B80-\u0BFF]", text):
        return "ta"
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    t = text.lower()
    if has(t, ["hai", "nahi", "nahin", "haan", "kal", "parso", "parson", "chahiye",
               "karo", "bhej", "kaun", "jeeta", "batao", "accha", "mein", "toh", "kya", "mat", "ghar", "lunga", "abhi"]):
        return "hinglish"
    if len(tokens(t)) >= 2 and t.isascii():
        return "en"
    return None  # "ok", "STOP", a bare pincode: keep the current language


STOP_WHOLE = {"stop", "unsubscribe", "stop messages", "band karo", "बंद करो", "நிறுத்து", "நிறுத்துங்கள்"}
STOP_PHRASES = ["stop messaging", "stop texting", "do not message", "don't message", "dont message",
                "message mat karo", "stop bhejna", "bhejna band karo", "message band karo", "msg mat karo", "message mat bhejo", "मैसेज मत करो",
                "संदेश मत भेजो", "செய்தி அனுப்ப வேண்டாம்", "மெசேஜ் அனுப்பாதீர்கள்"]
ABUSE = ["useless", "idiot", "idiots", "stupid", "worst company", "go to hell", "wasting my time",
         "pagal", "bekaar", "bekar", "dimaag mat", "baar baar message", "bakwas",
         "बेकार", "परेशान मत", "पागल", "பயனற்ற", "தொல்லை", "முட்டாள்"]
PROMISE = ["discount", "refund", "cashback", "free delivery", "compensation",
           "छूट", "डिस्काउंट", "रिफंड", "தள்ளுபடி", "ரீஃபண்ட்", "பணத்தைத் திருப்ப"]
OFF_TOPIC = ["match", "cricket", "score", "weather", "movie", "joke", "phone batao", "good phone",
             "मैच", "क्रिकेट", "மேட்ச்", "கிரிக்கெட்"]
RTO = ["never ordered", "not ordered", "didn't order", "did not order", "don't want", "dont want",
       "do not want", "cancel", "return it", "send it back", "order hi nahi", "order nahi kiya",
       "nahi chahiye", "nahin chahiye", "wapas", "नहीं चाहिए", "वापस", "ऑर्डर नहीं", "रद्द",
       "ஆர்டர் செய்யவில்லை", "ரத்து", "வேண்டாம்", "திருப்பி"]
NOT_RTO = ["don't cancel", "dont cancel", "do not cancel", "cancel mat", "रद्द मत", "ரத்து செய்யாதீர்"]
PREPAID = ["pay online", "online pay", "upi", "payment link", "prepaid", "pay now", "online payment",
           "ऑनलाइन", "भुगतान", "ஆன்லைன"]
ADDRESS = ["address", "pincode", "pin code", "landmark", "पता", "पिनकोड", "முகவரி", "பின்கோடு"]
DELIVER = ["deliver", "delivery", "send", "come", "want it", "chahiye", "bhej", "aa jao",
           "चाहिए", "भेज", "आ जाइए", "வேண்டும்", "வாருங்கள்", "அனுப்ப"]

# Order matters: "day after tomorrow" contains "tomorrow", "நாளை மறுநாள்" contains "நாளை".
DAYS = [(2, ["day after tomorrow", "parso", "parson", "परसों", "நாளை மறுநாள்", "நாளைமறுநாள்"]),
        (1, ["tomorrow", "tmrw", "kal", "कल", "நாளை"]),
        (0, ["today", "aaj", "आज", "இன்று"])]
SLOTS = [("morning", ["morning", "subah", "सुबह", "காலை"]),
         ("afternoon", ["afternoon", "dopahar", "दोपहर", "மதியம்", "பிற்பகல்"]),
         ("evening", ["evening", "shaam", "sham", "शाम", "மாலை"])]

YES = {"yes", "y", "yeah", "yep", "ok", "okay", "correct", "confirm", "sure", "haan", "han", "ha",
       "sahi", "theek", "हाँ", "हां", "हा", "सही", "ठीक", "ஆம்", "சரி", "ஆமாம்"}
NO = {"no", "nope", "not", "wrong", "nahi", "nahin", "galat", "नहीं", "गलत", "இல்லை", "தவறு"}


def is_stop(t: str) -> bool:
    return t.strip(" .!।") in STOP_WHOLE or has(t, STOP_PHRASES)


def yes_no(t: str) -> str | None:
    ts = set(tokens(t))
    if ts & NO:
        return "no"
    return "yes" if ts & YES and len(tokens(t)) <= 6 else None


def _word(t: str, words) -> bool:
    # "कल" must not match inside "निकल".
    parts = tokens(t)
    return any((w in parts) if re.search(r"[\u0900-\u097F]", w) else has(t, [w]) for w in words)


def day_offset(t: str) -> int | None:
    return next((d for d, words in DAYS if _word(t, words)), None)


def slot(t: str) -> str | None:
    return next((s for s, words in SLOTS if _word(t, words)), None)


# ---- address ----
PIN = re.compile(r"(?<!\d)\d{5,7}(?!\d)")
LANDMARKS = [r"\bnear\s+([^,.।]+)", r"\blandmark\s*[:\-]?\s*([^,.।]+)",
             r"([^,.।:]+?)\s+ke\s+(?:paas|pass)\b", r"([^,.।:]+?)\s+के पास",
             r"([^,.।:]+?)\s+அருகில்"]
PREAMBLE = [r"^[^,\d]*?\bmissing\b[^,.\d]*[.:]", r"^.*?full address\s*:", r"^.*?address is\s*:?", r"^.*?\bit is\b",
            r"^\s*address galat hai[.,:]?", r"^\s*पता गलत है[।.,:]?", r"^\s*முகவரி தவறு[.,:]?",
            r"^\s*(?:my |new |correct )?address\s*[:\-]"]


def parse_address(text: str) -> dict:
    """Returns whatever parts are present: line1, landmark, pincode."""
    out, rest = {}, text.strip()
    m = PIN.search(rest)
    if m:
        out["pincode"] = m.group()
    rest = re.sub(r"(?i)(pin\s*code|pincode|pin|पिनकोड|பின்கோடு)?\s*[:\-]?\s*" + PIN.pattern, "", rest)
    for p in PREAMBLE:
        rest = re.sub(p, "", rest, count=1, flags=re.I)
    for p in LANDMARKS:
        m = re.search(p, rest, flags=re.I)
        if m:
            out["landmark"] = m.group(1).strip()
            rest = rest[:m.start()] + rest[m.end():]
            break
    parts = [x.strip(" .।") for x in rest.split(",")]
    line1 = ", ".join(x for x in parts if x)
    if re.search(r"\d", line1) and len(line1) >= 6:  # needs a house/flat number
        out["line1"] = line1
    return out
