"""
Security helpers: password hashing (PBKDF2-SHA256 with a random salt),
OTP codes, temporary passwords and session timeout.
"""

import hashlib
import hmac
import secrets
import string
from datetime import datetime, timedelta

HASH_ITERATIONS = 120_000
DEFAULT_SESSION_TIMEOUT_MIN = 15
OTP_VALID_MINUTES = 10


def hash_password(password):
    """Return 'salt$hash'. The plain password is never stored."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(),
                                 HASH_ITERATIONS).hex()
    return f"{salt}${digest}"


def verify_password(password, stored):
    try:
        salt, digest = stored.split("$", 1)
    except (ValueError, AttributeError):
        return False
    check = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(),
                                HASH_ITERATIONS).hex()
    return hmac.compare_digest(check, digest)


def generate_otp():
    return "".join(secrets.choice(string.digits) for _ in range(6))


def otp_expiry():
    return datetime.now() + timedelta(minutes=OTP_VALID_MINUTES)


def generate_temp_password():
    """e.g. 'Temp4821xk' : letters + digits, satisfies password rules."""
    return ("Temp" + "".join(secrets.choice(string.digits) for _ in range(4))
            + "".join(secrets.choice(string.ascii_lowercase) for _ in range(2)))


def session_expired(last_activity, timeout_minutes=DEFAULT_SESSION_TIMEOUT_MIN):
    if last_activity is None:
        return False
    return datetime.now() - last_activity > timedelta(minutes=timeout_minutes)
