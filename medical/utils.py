"""
Helper functions  (Unit 1: basics, Unit 3: functions, Unit 6/7: files & datetime)
"""

import math
import os
from datetime import date, datetime, timedelta

# ----- Global variables (Unit 3.3: Local vs Global) -----
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILE = os.path.join(BASE_DIR, "config.txt")
HOSPITAL_NAME = "City Care Hospital"

# ----- Tuples: fixed choices that never change (Unit 4.2) -----
GENDERS = ("Male", "Female", "Other")
BLOOD_GROUPS = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")
VALID_BLOOD_GROUPS = frozenset(BLOOD_GROUPS)  # frozenset (Unit 5.3)
TIME_SLOTS = ("09:00", "09:30", "10:00", "10:30", "11:00", "11:30",
              "12:00", "14:00", "14:30", "15:00", "15:30", "16:00")
WEEK_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
SPECIALIZATIONS = ("General Physician", "Cardiologist", "Dermatologist",
                   "Orthopedic", "Pediatrician", "Neurologist", "ENT")
MEDICINE_CATEGORIES = ("Tablet", "Syrup", "Capsule", "Injection", "Ointment")

SENIOR_AGE = 60
SENIOR_DISCOUNT = 0.10      # 10 %
ROOM_CHARGE_PER_DAY = 1500
LOW_STOCK_LIMIT = 10


def read_config(path=CONFIG_FILE):
    """
    Read 'key=value' lines from config.txt and return a dictionary.
    Lines starting with # are comments.  (Unit 6: read file, Unit 4: split/strip)
    """
    global HOSPITAL_NAME   # we change the global variable here (Unit 3.3)
    settings = {}
    with open(path, "r") as f:
        for line in f.readlines():
            line = line.strip()
            if line == "" or line.startswith("#"):
                continue                       # skip blank lines and comments
            if "=" not in line:                # membership operator
                continue
            key, value = line.split("=", 1)
            settings[key.strip()] = value.strip()

    settings["port"] = int(settings.get("port", "3306"))   # typecasting
    HOSPITAL_NAME = settings.get("hospital_name", HOSPITAL_NAME)
    return settings


def generate_id(prefix, last_id=None, width=3):
    """
    Make the next ID.  generate_id("P", "P007") -> "P008"
    Uses slicing, int() typecasting and zfill.
    """
    if last_id is None:
        number = 0
    else:
        number = int(last_id[len(prefix):])   # "P007"[1:] -> "007" -> 7
    number += 1
    return prefix + str(number).zfill(width)


def ward_letter(n):
    """0 -> 'A', 1 -> 'B' ...  (Unit 1: chr / ord)"""
    return chr(ord("A") + n % 26)


def today():
    return date.today()


def today_str():
    return date.today().strftime("%Y-%m-%d")


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def weekday_name(d):
    """date -> 'Mon' / 'Tue' ..."""
    return WEEK_DAYS[d.weekday()]


def days_between(start, end):
    return (end - start).days


def last_n_dates(n):
    """List of the last n dates, oldest first."""
    return [today() - timedelta(days=i) for i in range(n - 1, -1, -1)]


def room_days(hours_stayed):
    """Any part of a day counts as a full day.  (math library)"""
    return math.ceil(hours_stayed / 24)


def stay_in_weeks_and_days(days):
    """Arithmetic operators // and %"""
    return days // 7, days % 7


def senior_discount(amount, age):
    """Ternary operator (Unit 1.3)."""
    rate = SENIOR_DISCOUNT if age >= SENIOR_AGE else 0
    return round(amount * rate, 2)


def money(amount):
    return f"Rs. {float(amount):,.2f}"


def mask_phone(phone):
    """'9876543210' -> '98765*****'  (string slicing)"""
    return phone[:5] + "*" * (len(phone) - 5)
