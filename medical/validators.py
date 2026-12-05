"""
Input checks using string methods  (Unit 4.1)

Each function returns the cleaned value or raises a custom exception.
"""

import string

from medical.exceptions import (InvalidAgeError, InvalidBloodGroupError,
                                InvalidNameError, InvalidPhoneError, MedicalError)
from medical.utils import VALID_BLOOD_GROUPS


def clean_name(name):
    """'  rahul   shah ' -> 'Rahul Shah'"""
    name = name.strip()
    if len(name) < 2:
        raise InvalidNameError("Name must have at least 2 letters.")

    words = name.split()
    for word in words:
        if not word.isalpha():
            raise InvalidNameError(f"Name can only contain letters: '{word}'")

    return " ".join([w.capitalize() for w in words])


def validate_age(age):
    age = int(age)                         # typecasting
    if age < 0 or age > 120:               # logical operator
        raise InvalidAgeError(age)
    return age


def validate_phone(phone):
    phone = phone.strip()
    if not (phone.isnumeric() and len(phone) == 10):
        raise InvalidPhoneError(phone)
    return phone


def validate_blood_group(group):
    group = group.strip().upper()
    if group not in VALID_BLOOD_GROUPS:    # membership operator
        raise InvalidBloodGroupError(f"Invalid blood group: {group}")
    return group


def validate_username(username):
    username = username.strip().lower()
    if not username.isalnum():
        raise MedicalError("Username can only have letters and numbers.")
    return username


def password_strength(password):
    """Return 'Weak', 'Medium' or 'Strong'  (if-elif-else, islower/isupper)."""
    has_lower = has_upper = has_digit = False
    for ch in password:
        if ch.islower():
            has_lower = True
        elif ch.isupper():
            has_upper = True
        elif ch.isnumeric():
            has_digit = True

    score = has_lower + has_upper + has_digit   # True counts as 1
    if len(password) < 6 or score == 1:
        return "Weak"
    elif score == 2:
        return "Medium"
    else:
        return "Strong"


def clean_search_text(text):
    """Remove punctuation and extra spaces: ' Rahul, Shah!! ' -> 'rahul shah'
    (Unit 4.1: removing punctuation using translate())"""
    table = str.maketrans("", "", string.punctuation)
    return " ".join(text.translate(table).lower().split())
