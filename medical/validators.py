"""
Input checks. Each function returns the cleaned value or raises ValidationError.
"""

import string

from medical.exceptions import ValidationError
from medical.utils import VALID_BLOOD_GROUPS, today


def clean_name(name, field="Name"):
    name = (name or "").strip()
    if len(name) < 2:
        raise ValidationError(f"{field} must have at least 2 letters.")
    for word in name.split():
        if not word.replace(".", "").replace("'", "").isalpha():
            raise ValidationError(f"{field} can only contain letters: '{word}'")
    return " ".join(w.capitalize() for w in name.split())


def validate_phone(phone, required=True):
    phone = (phone or "").strip()
    if phone == "" and not required:
        return ""
    if not (phone.isnumeric() and len(phone) == 10):
        raise ValidationError(f"Phone must be exactly 10 digits (got '{phone}').")
    return phone


def validate_email(email, required=False):
    email = (email or "").strip().lower()
    if email == "" and not required:
        return ""
    if (email.count("@") != 1 or "." not in email.split("@")[1]
            or " " in email or email.startswith("@")):
        raise ValidationError(f"Invalid email address: '{email}'")
    return email


def validate_dob(dob):
    if dob is None or dob > today():
        raise ValidationError("Date of birth cannot be in the future.")
    if today().year - dob.year > 120:
        raise ValidationError("Please check the date of birth.")
    return dob


def validate_blood_group(group):
    group = (group or "").strip().upper()
    if group not in VALID_BLOOD_GROUPS:
        raise ValidationError(f"Invalid blood group: {group}")
    return group


def validate_username(username):
    username = (username or "").strip().lower()
    if len(username) < 3 or not username.replace("_", "").replace(".", "").isalnum():
        raise ValidationError("Username: at least 3 characters; letters, numbers, "
                              "'.' and '_' only.")
    return username


def validate_password(password):
    """At least 6 characters with a letter and a number."""
    if len(password or "") < 6:
        raise ValidationError("Password must have at least 6 characters.")
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        raise ValidationError("Password must contain letters and numbers.")
    return password


def password_strength(password):
    has_lower = any(c.islower() for c in password)
    has_upper = any(c.isupper() for c in password)
    has_digit = any(c.isdigit() for c in password)
    has_symbol = any(c in string.punctuation for c in password)
    score = has_lower + has_upper + has_digit + has_symbol
    if len(password) < 6 or score <= 1:
        return "Weak"
    elif score == 2 or len(password) < 8:
        return "Medium"
    return "Strong"


def positive_number(value, field, allow_zero=False):
    value = float(value)
    if value < 0 or (value == 0 and not allow_zero):
        raise ValidationError(f"{field} must be greater than 0.")
    return value


def clean_search_text(text):
    table = str.maketrans("", "", string.punctuation)
    return " ".join((text or "").translate(table).lower().split())
