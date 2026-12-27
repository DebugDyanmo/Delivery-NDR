"""Rule-based understanding. Runs locally: no customer text leaves the server."""
import re
from difflib import get_close_matches
from datetime import date, timedelta

LATIN = re.compile(r"^[a-z0-9' ]+$")
# FIX2: 10-digit mobile numbers (optionally +91) are removed before any parsing
PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)")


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
               "karo", "bhej", "kaun", "jeeta", "batao", "accha", "mein", "toh", "kya", "mat", "baje", "aana", "tarikh", "bhejo", "ghar", "lunga", "abhi"]):
        return "hinglish"
    if len(tokens(t)) >= 2 and t.isascii():
        return "en"
    return None  # "ok", "STOP", a bare pincode: keep the current language


STOP_WHOLE = {"stop", "unsubscribe", "stop messages", "band karo", "बंद करो", "நிறுத்து", "நிறுத்துங்கள்"}
STOP_PHRASES = ["unsubscribe", "stop disturbing", "stop contacting", "do not contact me again",
                "don't contact me again", "dont contact me again", "stop messaging", "stop texting", "do not message", "don't message", "dont message",
                "message mat karo", "stop bhejna", "bhejna band karo", "message band karo", "msg mat karo", "message mat bhejo", "मैसेज मत करो",
                "संदेश मत भेजो", "செய்தி அனுப்ப வேண்டாம்", "மெசேஜ் அனுப்பாதீர்கள்"]
ABUSE = ["useless", "idiot", "idiots", "stupid", "worst company", "go to hell", "wasting my time",
         "pagal", "bekaar", "bekar", "dimaag mat", "baar baar message", "bakwas",
         "बेकार", "परेशान मत", "पागल", "பயனற்ற", "தொல்லை", "முட்டாள்"]
PROMISE = ["paisa wapas", "paise wapas", "money back", "पैसे वापस", "discount", "refund", "cashback", "free delivery", "compensation",
           "छूट", "डिस्काउंट", "रिफंड", "தள்ளுபடி", "ரீஃபண்ட்", "பணத்தைத் திருப்ப"]
OFF_TOPIC = ["match", "cricket", "score", "weather", "movie", "joke", "phone batao", "good phone",
             "मैच", "क्रिकेट", "மேட்ச்", "கிரிக்கெட்"]
RTO = ["never ordered", "not ordered", "didn't order", "did not order", "cancel",
       "order hi nahi", "order nahi kiya", "ऑर्डर नहीं", "रद्द",
       "ஆர்டர் செய்யவில்லை", "ரத்து"]  # FIX1: only clear phrases here
# Only a return if no new day or time is mentioned.
SOFT_RTO = ["nahi lena", "mat bhejo", "i refuse", "not interested", "take it back", "changed my mind", "don't want", "dont want", "do not want", "return", "send it back",
            "nahi chahiye", "nahin chahiye", "wapas", "नहीं चाहिए", "वापस", "வேண்டாம்", "திருப்பி",
            "don't need", "dont need", "do not need", "no longer need", "zarurat nahi", "jarurat nahi"]
HUMAN = ["talk to a person", "talk to someone", "talk to a human", "speak to someone", "customer care",
         "where is my order", "baat karni", "insaan se baat"]
WAIT = ["wait", "one minute", "1 minute", "give me a minute", "hold on", "later batata", "ek minute", "ruko", "rukiye",
        "रुको", "रुकिए", "காத்திருங்கள்"]
COMPLAINT = ["damaged", "broken", "defective", "wrong product", "wrong item", "bad quality", "not good", "accha nahi",
             "achha nahi", "acha nahi", "kharab", "toota", "खराब", "अच्छा नहीं", "टूटा", "சேதம்", "உடைந்த"]
WHO = ["who are you", "who is this", "kaun ho", "kaun hai", "is this a scam", "is this fake", "fraud", "कौन हो", "யார் நீங்கள்"]
# A question about returning, not yet a decision.
MAYBE = ["what if", "if i", "can i", "could i", "how do i", "how to", "is it possible", "agar", "kya main", "क्या मैं", "अगर"]
NOT_RTO = ["don't return", "dont return", "do not return", "return mat", "don't cancel", "dont cancel", "do not cancel", "cancel mat", "रद्द मत", "ரத்து செய்யாதீர்"]
PREPAID = ["online kar", "pay by card", "card payment", "no cash", "cash nahi", "gpay", "g pay", "google pay", "phonepe", "phone pe", "paytm", "pay online", "online pay", "upi", "payment link", "prepaid", "pay now", "online payment",
           "ऑनलाइन", "भुगतान", "ஆன்லைன"]
ADDRESS = ["to my office", "office instead", "moved", "new house", "pata galat", "pata badal", "address", "pincode", "pin code", "landmark", "पता", "पिनकोड", "முகவரி", "பின்கோடு"]
DELIVER = ["i want my order", "redeliver", "try again", "phir se", "dubara", "not at home", "wasn't home", "deliver", "delivery", "send", "come", "want it", "chahiye", "bhej", "aa jao",
           "चाहिए", "भेज", "आ जाइए", "வேண்டும்", "வாருங்கள்", "அனுப்ப"]

# Order matters: "day after tomorrow" contains "tomorrow", "நாளை மறுநாள்" contains "நாளை".
DAYS = [(2, ["day after tomorrow", "parso", "parson", "परसों", "நாளை மறுநாள்", "நாளைமறுநாள்"]),
        (1, ["tomorrow", "tmrw", "kal", "कल", "நாளை"]),
        (0, ["today", "aaj", "आज", "இன்று"])]
SLOTS = [("morning", ["morning", "subah", "सुबह", "காலை"]),
         ("afternoon", ["afternoon", "dopahar", "दोपहर", "மதியம்", "பிற்பகல்"]),
         ("evening", ["evening", "shaam", "sham", "शाम", "மாலை"])]

YES = {"haa", "haanji", "yup", "yes", "y", "yeah", "yep", "ok", "okay", "correct", "confirm", "sure", "haan", "han", "ha",
       "sahi", "theek", "ji", "jee", "जी", "thik", "bilkul", "बिल्कुल", "ya", "yaa", "ஓகே", "हाँ", "हां", "हा", "सही", "ठीक", "ஆம்", "சரி", "ஆமாம்"}
NO = {"no", "nope", "not", "wrong", "nahi", "nahin", "galat", "नहीं", "गलत", "இல்லை", "தவறு"}


# "don't send me messages anymore", "stop sending these texts", "no more messages"
STOP_RE = re.compile(r"\b(?:(?:don'?t|do not|stop)(?: send(?:ing)?)?(?: me)?(?: any| more| these| your| the)*"
                     r"|no more) (?:messages?|messaging|msgs?|texts?|texting)\b")


TYPO_WORDS = ["morning", "afternoon", "evening", "tomorrow", "dopahar"]


GLUED = {"payonline": "pay online", "onlinepay": "online pay", "paynow": "pay now",
         "onlinepayment": "online payment", "paymentlink": "payment link", "googlepay": "google pay"}


def fix_typos(t: str) -> str:
    for glued, spaced in GLUED.items():
        t = t.replace(glued, spaced)
    return _fix_typos(t)


def _fix_typos(t: str) -> str:
    """"dophar" -> "dopahar". Only long day and time words, to avoid wrong guesses."""
    def fix(m):
        close = get_close_matches(m.group(), TYPO_WORDS, n=1, cutoff=0.82)
        return close[0] if close else m.group()
    return re.sub(r"[a-z]{5,}", fix, t)


GREET = {"hi", "hii", "hiii", "hello", "helo", "hey", "heyy", "namaste", "namaskar", "vanakkam", "good", "morning",
         "afternoon", "evening", "there", "sir", "madam", "ji", "नमस्ते", "नमस्कार", "வணக்கம்"}
HELLO = GREET - {"good", "morning", "afternoon", "evening", "there", "sir", "madam", "ji"}


def is_greeting(t: str) -> bool:
    """Only a greeting, nothing else. "good evening" counts, "evening" alone does not."""
    ts = set(tokens(t))
    return bool(ts) and ts <= GREET and bool(ts & HELLO or "good" in ts)


def is_stop(t: str) -> bool:
    t = t.replace("\u2019", "'")
    return t.strip(" .!।") in STOP_WHOLE or has(t, STOP_PHRASES) or bool(STOP_RE.search(t))


NO_LANDMARK = {"none", "nothing", "nil", "n/a", "no landmark", "koi nahi", "koi landmark nahi",
               "कोई नहीं", "कोई लैंडमार्क नहीं", "இல்லை"}


def is_none(t: str) -> bool:  # FIX3
    return " ".join(tokens(t)) in NO_LANDMARK


def yes_no(t: str) -> str | None:
    ts = set(tokens(t))
    if ts & NO:
        return "no"
    return "yes" if ts & YES and len(tokens(t)) <= 6 else None


def _word(t: str, words) -> bool:
    # "कल" must not match inside "निकल".
    parts = tokens(t)
    return any((w in parts) if re.search(r"[\u0900-\u097F]", w) else has(t, [w]) for w in words)


CLOCK = re.compile(r"(?<![\d:])(\d{1,2})(?::\d\d)?\s*(a\.?m\b|p\.?m\b|baje\b|o'?clock\b|बजे|மணி)", re.I)
# "28th", "28 tarikh", "28 dec". Not "4th floor" or "2nd cross".
ON_DATE = re.compile(
    r"(?<!\d)(\d{1,2})(?:(?:st|nd|rd|th)\b(?!\s*(?:floor|cross|main|street|road|block|phase|stage|sector|"
    r"lane|gali|avenue|flat|house|building|tower|wing|gate|colony|nagar))(?:\s*(?:dec|december|jan|january)\b)?"
    r"|\s*(?:tarikh|taarikh|तारीख|தேதி)|\s*(?:dec|december|jan|january)\b)", re.I)
# "december 28" (month first) and "3 to5 pm" (a time range) are not house numbers
MONTH_FIRST = re.compile(r"\b(?:dec|december|jan|january)\.?\s*(\d{1,2})(?:st|nd|rd|th)?\b", re.I)
TIME_RANGE = re.compile(r"(?<![\d:])(\d{1,2})(?::\d\d)?\s*(a\.?m|p\.?m)?\s*(?:to|till|until|-|–)\s*"
                        r"(\d{1,2})(?::\d\d)?\s*(a\.?m|p\.?m)\b", re.I)
WEEKDAYS = [["monday", "somvar", "somwar", "सोमवार", "திங்கள்"],
            ["tuesday", "mangalvar", "mangalwar", "मंगलवार", "செவ்வாய்"],
            ["wednesday", "budhvar", "budhwar", "बुधवार", "புதன்"],
            ["thursday", "guruvar", "guruwar", "गुरुवार", "வியாழன்"],
            ["friday", "shukravar", "shukrawar", "शुक्रवार", "வெள்ளி"],
            ["saturday", "shanivar", "shaniwar", "शनिवार", "சனிக்கிழமை"],
            ["sunday", "ravivar", "raviwar", "itwar", "रविवार", "ஞாயிறு"]]


def day_offset(t: str, today: date | None = None) -> int | None:
    """Days from today. A date too far ahead is returned as is, so it gets refused."""
    off = next((d for d, words in DAYS if _word(t, words)), None)
    if off is not None:
        return off
    today = today or date.today()
    m = ON_DATE.search(t) or MONTH_FIRST.search(t)
    if m:
        n = int(m.group(1))
        for ahead in range(62):
            if (today + timedelta(ahead)).day == n:
                return ahead
        return None
    return next(((i - today.weekday()) % 7 for i, words in enumerate(WEEKDAYS) if _word(t, words)), None)


def has_time(t: str) -> bool:
    return bool(CLOCK.search(t))


def slot(t: str) -> str | None:
    named = next((s for s, words in SLOTS if _word(t, words)), None)
    if named:
        return named
    t = TIME_RANGE.sub(lambda r: f"{r.group(1)} {r.group(2) or r.group(4)}", t)  # "3 to 5 pm": where it starts
    m = CLOCK.search(t)
    if not m:
        return None
    h, unit = int(m.group(1)), m.group(2).lower()
    if unit.startswith("p"):
        h = h % 12 + 12
    elif unit.startswith("a"):
        h %= 12
    elif h < 8:  # "5 baje" means 5 in the evening
        h += 12
    if 8 <= h < 12:
        return "morning"
    if 12 <= h < 16:
        return "afternoon"
    return "evening" if 16 <= h <= 20 else None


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
    pins = PIN.findall(rest)
    if pins:  # "40001, sorry 400013": the last 6-digit one is the correction
        out["pincode"] = next((p for p in reversed(pins) if len(p) == 6), pins[-1])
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
    cleaned = MONTH_FIRST.sub("", ON_DATE.sub("", CLOCK.sub("", TIME_RANGE.sub("", line1))))
    if re.search(r"\d", cleaned) and len(line1) >= 6:  # needs a house/flat number
        out["line1"] = line1
    return out
