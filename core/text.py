"""توحيد النص العربي للبحث."""
import re

_TASHKEEL = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
_SPACES = re.compile(r"\s+")
_LETTERS = str.maketrans(
    {
        "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
        "ة": "ه",
        "ى": "ي", "ئ": "ي",
        "ؤ": "و",
        "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4",
        "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9",
    }
)


def normalize_arabic(text):
    """صيدلية/صيدليه، أحمد/احمد، مستشفى/مستشفي كلهم يبقوا نفس الكلمة."""
    if not text:
        return ""
    text = _TASHKEEL.sub("", str(text))
    text = text.translate(_LETTERS).lower()
    return _SPACES.sub(" ", text).strip()
