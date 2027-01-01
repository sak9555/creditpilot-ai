"""Remove personal data before text is sent to any hosted (non-local) model."""
import re

PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
PHONE = re.compile(r"\b(?:\+91[- ]?)?[6-9]\d{9}\b")
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")


def redact(text, names=()):
    text = PAN.sub("[PAN]", text)
    text = PHONE.sub("[PHONE]", text)
    text = EMAIL.sub("[EMAIL]", text)
    for n in names:
        if n:
            text = re.sub(re.escape(n), "[NAME]", text, flags=re.I)
    return text
