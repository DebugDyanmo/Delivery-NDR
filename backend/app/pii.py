"""PII helpers. Rule: raw phone numbers, emails and full addresses never go into
logs or LLM prompts. We use masked values or hashes instead."""
import hashlib
import logging
import re

from app.config import settings

PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
LONG_DIGITS = re.compile(r"(?<!\d)\d{5,}(?!\d)")


def mask_phone(text: str) -> str:
    """For stored chat text: phone numbers and emails are replaced."""
    return EMAIL.sub("[EMAIL]", PHONE.sub("[PHONE]", text))


def mask_for_llm(text: str) -> str:
    """Strictest masking, for any text that may be sent to a model or logged."""
    return LONG_DIGITS.sub("[NUM]", mask_phone(text))


def hash_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone)[-10:]
    return hashlib.sha256(f"{settings.pii_salt}|{digits}".encode()).hexdigest()


def show_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone)
    return "XXXXXX" + digits[-4:] if len(digits) >= 4 else "XXXX"


class PiiLogFilter(logging.Filter):
    """Safety net: even if someone logs a message by mistake, PII is masked."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = mask_for_llm(str(record.getMessage()))
        record.args = ()
        return True
