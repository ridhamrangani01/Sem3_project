"""
Constants and small helper functions used everywhere.
"""

import math
import os
from datetime import date, datetime, timedelta

# ----- Paths -----
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILE = os.path.join(BASE_DIR, "config.txt")

# ----- Fixed choices (tuples never change) -----
ROLES = ("admin", "doctor", "receptionist", "pharmacist", "patient")
STAFF_ROLES = ("admin", "doctor", "receptionist", "pharmacist")
GENDERS = ("Male", "Female", "Other")
BLOOD_GROUPS = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")
VALID_BLOOD_GROUPS = frozenset(BLOOD_GROUPS)
WEEK_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MEDICINE_CATEGORIES = ("Tablet", "Capsule", "Syrup", "Injection", "Ointment", "Drops",
                       "Inhaler", "Other")
DOSAGES = ("1-0-1", "1-1-1", "1-0-0", "0-0-1", "0-1-0", "1-1-0", "0-1-1",
           "1-1-1-1", "SOS")
PAYMENT_MODES = ("Cash", "UPI", "Card")
APPT_STATUSES = ("Booked", "Waiting", "With Doctor", "Completed", "Cancelled", "No Show")
AUDIENCES = ("all", "doctor", "receptionist", "pharmacist", "patient")
FOLLOW_UP_DAYS = (0, 3, 5, 7, 10, 14, 30)

EXPIRY_ALERT_DAYS = 30


def read_config(path=CONFIG_FILE):
    """Read 'key=value' lines from config.txt into a dictionary."""
    settings = {}
    with open(path, "r") as f:
        for line in f.readlines():
            line = line.strip()
            if line == "" or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            settings[key.strip()] = value.strip()
    settings["port"] = int(settings.get("port", "3306"))
    return settings


# ----- Dates and times -----
def today():
    return date.today()


def now():
    return datetime.now()


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def weekday_name(d):
    return WEEK_DAYS[d.weekday()]


def age_from_dob(dob):
    t = date.today()
    return t.year - dob.year - ((t.month, t.day) < (dob.month, dob.day))


def time_to_minutes(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def minutes_to_time(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def make_slots(start, end, minutes):
    """'09:00','10:00',30 -> ['09:00','09:30']"""
    slots = []
    t = time_to_minutes(start)
    last = time_to_minutes(end)
    while t + minutes <= last:
        slots.append(minutes_to_time(t))
        t += minutes
    return slots


def days_between(start, end):
    return (end - start).days


def stay_days(admitted_at, discharged_at):
    """Any part of a day counts as a full day (minimum 1)."""
    hours = (discharged_at - admitted_at).total_seconds() / 3600
    return max(1, math.ceil(hours / 24))


def dates_back(n, end=None):
    end = end or date.today()
    return [end - timedelta(days=i) for i in range(n - 1, -1, -1)]


# ----- Formatting -----
def money(amount):
    return f"Rs. {float(amount or 0):,.2f}"


def mask_phone(phone):
    phone = phone or ""
    return phone[:2] + "*" * max(0, len(phone) - 4) + phone[-2:]


def doses_per_day(dosage):
    """'1-0-1' -> 2,  '1-1-1' -> 3,  'SOS' -> 1"""
    if "-" not in dosage:
        return 1
    return sum(int(x) for x in dosage.split("-") if x.isdigit())
