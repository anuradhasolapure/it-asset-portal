"""SOP-Asset-01 PII guard: detect PII values and PII field keys in request payloads."""
import json
import re

PII_ERROR_CODE = "PII_DETECTED"

PII_KEYS = {"name", "email", "phone", "employee_name", "user_email", "address"}

PII_VALUE_PATTERNS = [
    re.compile(r"[A-Za-z0-9_.+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9.-]+"),                 # email
    re.compile(r"(?<![\w-])(?:\+?\d{1,3}[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?![\w-])"),  # phone
    re.compile(r"(?<![\w-])\d{10}(?![\w-])"),                                        # bare 10-digit phone
    re.compile(r"(?<![\w-])\d{3}-\d{2}-\d{4}(?![\w-])"),                             # SSN
    re.compile(r"(?<![A-Za-z0-9])[A-Z]{5}\d{4}[A-Z](?![A-Za-z0-9])"),                # PAN
    re.compile(r"(?<![\w-])\d{4}[\s-]?\d{4}[\s-]?\d{4}(?![\w-])"),                   # Aadhaar
    re.compile(r"\b(?:EMP|USR)-\d+\b", re.IGNORECASE),                               # employee/user IDs
]


def _iter_items(obj):
    """Yield (key, value) pairs and bare string values from nested JSON."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k, None
            yield from _iter_items(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _iter_items(v)
    elif isinstance(obj, str):
        yield None, obj


def contains_pii_text(text: str) -> bool:
    return any(p.search(text) for p in PII_VALUE_PATTERNS)


def contains_pii(payload) -> bool:
    for key, value in _iter_items(payload):
        if key is not None and (str(key).lower() in PII_KEYS or contains_pii_text(str(key))):
            return True
        if value is not None and contains_pii_text(value):
            return True
    return False


def body_contains_pii(raw: bytes) -> bool:
    """Check a raw request body; falls back to a text scan when it is not JSON."""
    if not raw:
        return False
    text = raw.decode("utf-8", errors="ignore")
    try:
        return contains_pii(json.loads(text))
    except ValueError:
        return contains_pii_text(text)
