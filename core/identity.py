import base64
import hashlib
import hmac
import re

from cryptography.fernet import Fernet
from django.conf import settings
from django.core.exceptions import ValidationError

ID_TYPES = [(name, name) for name in ("Aadhaar", "PAN", "Voter ID", "Driving Licence", "Passport")]

PATTERNS = {
    "PAN": r"[A-Z]{5}[0-9]{4}[A-Z]",
    "Voter ID": r"[A-Z]{3}[0-9]{7}",
    "Passport": r"[A-Z][0-9]{7}",
    "Driving Licence": r"[A-Z0-9]{10,18}",
}

_D = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9), (1, 2, 3, 4, 0, 6, 7, 8, 9, 5), (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7), (4, 0, 1, 2, 3, 9, 5, 6, 7, 8), (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2), (7, 6, 5, 9, 8, 2, 1, 0, 4, 3), (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
_P = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9), (1, 5, 7, 6, 2, 8, 3, 0, 9, 4), (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7), (9, 4, 5, 3, 1, 2, 6, 8, 7, 0), (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5), (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)


def valid_aadhaar(number: str) -> bool:
    if not re.fullmatch(r"[2-9][0-9]{11}", number):
        return False
    check = 0
    for i, digit in enumerate(reversed(number)):
        check = _D[check][_P[i % 8][int(digit)]]
    return check == 0


def normalise(value: str) -> str:
    return re.sub(r"[\s-]", "", value or "").upper()


def clean_id(id_type: str, value: str, label: str) -> str:
    value = normalise(value)
    if not id_type:
        raise ValidationError(f"Choose the government ID type for {label}.")
    ok = valid_aadhaar(value) if id_type == "Aadhaar" else re.fullmatch(PATTERNS.get(id_type, r"[A-Z0-9]{5,20}"), value)
    if not ok:
        raise ValidationError(f"{label}: that is not a valid {id_type} number.")
    return value


def _cipher() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(settings.FIELD_KEY.encode()).digest()))


def encrypt(value: str) -> str:
    return _cipher().encrypt(value.encode()).decode()


def decrypt(token: str) -> str:
    return _cipher().decrypt(token.encode()).decode() if token else ""


def fingerprint(id_type: str, value: str) -> str:
    return hmac.new(settings.FIELD_KEY.encode(), f"{id_type}:{value}".encode(), hashlib.sha256).hexdigest()
