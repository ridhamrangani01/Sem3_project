"""
Departments, doctors (profile, schedule, leave, slots), lab test catalogue,
wards and beds.
"""

from datetime import datetime

from medical import validators
from medical.exceptions import (DuplicateError, NotFoundError, ValidationError)
from medical.models import Doctor
from medical.services.core import audit
from medical.utils import WEEK_DAYS, time_to_minutes, today

# =====================================================================
#  Departments
# =====================================================================


def list_departments(db, active_only=False):
    query = ("SELECT d.*, (SELECT COUNT(*) FROM doctors x WHERE x.dept_id = d.dept_id "
             "AND x.is_active = 1) AS doctors FROM departments d")
    if active_only:
        query += " WHERE d.is_active = 1"
    return db.fetch_all(query + " ORDER BY d.name")


def save_department(db, actor, name, description="", dept_id=None, is_active=True):
    name = (name or "").strip().title()
    if len(name) < 2:
        raise ValidationError("Department name is required.")
    clash = db.fetch_one("SELECT dept_id FROM departments WHERE name = %s AND dept_id <> %s",
                         (name, dept_id or 0))
    if clash:
        raise DuplicateError(f"Department '{name}' already exists.")
    if dept_id:
        db.execute("UPDATE departments SET name=%s, description=%s, is_active=%s "
                   "WHERE dept_id=%s", (name, description, 1 if is_active else 0, dept_id))
        audit(db, actor, "UPDATE", "departments", dept_id, name)
        return dept_id
    new_id = db.execute("INSERT INTO departments (name, description) VALUES (%s, %s)",
                        (name, description))
    audit(db, actor, "CREATE", "departments", new_id, name)
    return new_id


# =====================================================================
#  Doctors
# =====================================================================
DOCTOR_QUERY = ("SELECT d.*, dp.name AS department FROM doctors d "
                "JOIN departments dp ON dp.dept_id = d.dept_id")


def list_doctors(db, dept_id=None, active_only=False):
    query, params = DOCTOR_QUERY + " WHERE 1=1", []
    if dept_id:
        query += " AND d.dept_id = %s"
        params.append(dept_id)
    if active_only:
        query += " AND d.is_active = 1 AND dp.is_active = 1"
    return [Doctor.from_row(r) for r in db.fetch_all(query + " ORDER BY d.name",
                                                       tuple(params))]


def get_doctor(db, doctor_id):
    row = db.fetch_one(DOCTOR_QUERY + " WHERE d.doctor_id = %s", (doctor_id,))
    if row is None:
        raise NotFoundError(f"Doctor {doctor_id} not found.")
    return Doctor.from_row(row)


def _check_schedule(working_days, start_time, end_time, slot_minutes):
    if not working_days:
        raise ValidationError("Select at least one working day.")
    if any(d not in WEEK_DAYS for d in working_days):
        raise ValidationError("Invalid working day.")
    if time_to_minutes(end_time) - time_to_minutes(start_time) < int(slot_minutes):
        raise ValidationError("End time must be after start time (at least one slot).")
    if int(slot_minutes) not in (10, 15, 20, 30, 45, 60):
        raise ValidationError("Slot length must be 10, 15, 20, 30, 45 or 60 minutes.")


def create_doctor(db, actor, user_id, name, dept_id, qualification, fee, phone, email,
                  working_days, start_time, end_time, slot_minutes):
    name = validators.clean_name(name)
    phone = validators.validate_phone(phone, required=False)
    email = validators.validate_email(email)
    fee = validators.positive_number(fee, "Fee", allow_zero=True)
    _check_schedule(working_days, start_time, end_time, slot_minutes)
    if user_id and db.fetch_one("SELECT doctor_id FROM doctors WHERE user_id = %s", (user_id,)):
        raise DuplicateError("This login is already linked to another doctor.")
    last = db.fetch_value("SELECT MAX(doctor_id) FROM doctors")
    number = int(last.split("-")[1]) + 1 if last else 1
    doctor_id = f"DOC-{number:03d}"
    db.execute("INSERT INTO doctors (doctor_id, user_id, name, dept_id, qualification, fee, "
               "phone, email, working_days, start_time, end_time, slot_minutes) "
               "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
               (doctor_id, user_id, name, dept_id, qualification, fee, phone, email,
                ",".join(working_days), start_time, end_time, int(slot_minutes)))
    audit(db, actor, "CREATE", "doctors", doctor_id, f"Dr. {name}")
    return doctor_id


def update_doctor(db, actor, doctor_id, **fields):
    """Admin edits any field; a doctor edits only the schedule (UI decides)."""
    doctor = get_doctor(db, doctor_id)
    allowed = {"name", "dept_id", "qualification", "fee", "phone", "email", "working_days",
               "start_time", "end_time", "slot_minutes", "is_active", "signature_path"}
    clean = {}
    for key, value in fields.items():
        if key not in allowed:
            raise ValidationError(f"Cannot change '{key}'.")
        if key == "name":
            value = validators.clean_name(value)
        elif key == "phone":
            value = validators.validate_phone(value, required=False)
        elif key == "email":
            value = validators.validate_email(value)
        elif key == "fee":
            value = validators.positive_number(value, "Fee", allow_zero=True)
        elif key == "working_days":
            value = ",".join(value)
        elif key == "is_active":
            value = 1 if value else 0
        clean[key] = value
    days = clean.get("working_days", doctor.days_text()).split(",")
    _check_schedule([d for d in days if d], clean.get("start_time", doctor.start_time),
                    clean.get("end_time", doctor.end_time),
                    clean.get("slot_minutes", doctor.slot_minutes))
    if not clean:
        return
    sets = ", ".join(f"{k} = %s" for k in clean)
    db.execute(f"UPDATE doctors SET {sets} WHERE doctor_id = %s",
               tuple(clean.values()) + (doctor_id,))
    audit(db, actor, "UPDATE", "doctors", doctor_id, ", ".join(clean.keys()))


def doctor_on_leave(db, doctor_id, day):
    return db.fetch_one("SELECT leave_id FROM doctor_leaves WHERE doctor_id = %s AND "
                        "leave_date = %s", (doctor_id, day)) is not None


def list_leaves(db, doctor_id, upcoming_only=True):
    query = "SELECT * FROM doctor_leaves WHERE doctor_id = %s"
    if upcoming_only:
        query += " AND leave_date >= CURDATE()"
    return db.fetch_all(query + " ORDER BY leave_date", (doctor_id,))


def add_leave(db, actor, doctor_id, leave_date, reason, cancel_booked=False):
    """Block a day. Returns the number of appointments that were on that day."""
    from medical.services import appointments as appts   # avoid circular import
    if leave_date < today():
        raise ValidationError("Leave date cannot be in the past.")
    if doctor_on_leave(db, doctor_id, leave_date):
        raise DuplicateError(f"Leave already added for {leave_date}.")
    booked = db.fetch_all("SELECT appt_id FROM appointments WHERE doctor_id = %s AND "
                          "appt_date = %s AND status IN ('Booked','Waiting')",
                          (doctor_id, leave_date))
    with db.transaction():
        db.execute("INSERT INTO doctor_leaves (doctor_id, leave_date, reason) "
                   "VALUES (%s, %s, %s)", (doctor_id, leave_date, reason))
        if cancel_booked:
            for a in booked:
                appts.cancel(db, actor, a["appt_id"], "Doctor on leave")
    audit(db, actor, "CREATE", "doctor_leaves", doctor_id, f"{leave_date}: {reason}")
    return len(booked)


def remove_leave(db, actor, leave_id):
    row = db.fetch_one("SELECT * FROM doctor_leaves WHERE leave_id = %s", (leave_id,))
    if row:
        db.execute("DELETE FROM doctor_leaves WHERE leave_id = %s", (leave_id,))
        audit(db, actor, "DELETE", "doctor_leaves", row["doctor_id"], str(row["leave_date"]))


def free_slots(db, doctor_id, day, ignore_appt_id=None):
    """Available time slots: working day, not on leave, not booked, not in the past."""
    doctor = get_doctor(db, doctor_id)
    if not doctor.is_active or not doctor.works_on(day) or doctor_on_leave(db, doctor_id, day):
        return []
    if day < today():
        return []
    rows = db.fetch_all("SELECT time_slot FROM appointments WHERE doctor_id = %s AND "
                        "appt_date = %s AND status NOT IN ('Cancelled','No Show') "
                        "AND appt_id <> %s", (doctor_id, day, ignore_appt_id or 0))
    taken = {r["time_slot"] for r in rows}
    slots = [s for s in doctor.all_slots() if s not in taken]
    if day == today():
        now = datetime.now().strftime("%H:%M")
        slots = [s for s in slots if s > now]
    return slots


def doctor_slot_board(db, doctor_id, day):
    """For the reception slot view: every slot with its status."""
    doctor = get_doctor(db, doctor_id)
    if not doctor.works_on(day):
        return [], f"Dr. {doctor.name} does not work on {day:%A}."
    if doctor_on_leave(db, doctor_id, day):
        return [], f"Dr. {doctor.name} is on leave on {day}."
    rows = db.fetch_all("SELECT a.time_slot, a.status, p.name FROM appointments a JOIN "
                        "patients p ON p.patient_id = a.patient_id WHERE a.doctor_id = %s "
                        "AND a.appt_date = %s AND a.status NOT IN ('Cancelled','No Show')",
                        (doctor_id, day))
    booked = {r["time_slot"]: r for r in rows}
    board = []
    for s in doctor.all_slots():
        if s in booked:
            board.append({"Time": s, "Status": booked[s]["status"],
                          "Patient": booked[s]["name"]})
        else:
            free = day > today() or (day == today() and s > datetime.now().strftime("%H:%M"))
            board.append({"Time": s, "Status": "Free" if free else "Past", "Patient": ""})
    return board, ""


# =====================================================================
#  Lab test catalogue
# =====================================================================
def list_lab_tests(db, active_only=True):
    query = "SELECT * FROM lab_tests"
    if active_only:
        query += " WHERE is_active = 1"
    return db.fetch_all(query + " ORDER BY name")


def save_lab_test(db, actor, name, price, test_id=None, is_active=True):
    name = (name or "").strip()
    if len(name) < 2:
        raise ValidationError("Test name is required.")
    price = validators.positive_number(price, "Price")
    if db.fetch_one("SELECT test_id FROM lab_tests WHERE name = %s AND test_id <> %s",
                    (name, test_id or 0)):
        raise DuplicateError(f"Lab test '{name}' already exists.")
    if test_id:
        db.execute("UPDATE lab_tests SET name=%s, price=%s, is_active=%s WHERE test_id=%s",
                   (name, price, 1 if is_active else 0, test_id))
        audit(db, actor, "UPDATE", "lab_tests", test_id, name)
        return test_id
    new_id = db.execute("INSERT INTO lab_tests (name, price) VALUES (%s, %s)", (name, price))
    audit(db, actor, "CREATE", "lab_tests", new_id, name)
    return new_id


# =====================================================================
#  Wards and beds
# =====================================================================
def list_wards(db):
    return db.fetch_all(
        "SELECT w.*, COUNT(b.bed_id) AS beds, COALESCE(SUM(b.is_occupied), 0) AS occupied "
        "FROM wards w LEFT JOIN beds b ON b.ward_id = w.ward_id GROUP BY w.ward_id "
        "ORDER BY w.name")


def save_ward(db, actor, name, ward_type, charge_per_day, beds_count):
    name = (name or "").strip().title()
    if len(name) < 2:
        raise ValidationError("Ward name is required.")
    charge = validators.positive_number(charge_per_day, "Charge per day")
    if int(beds_count) < 1:
        raise ValidationError("A ward needs at least 1 bed.")
    if db.fetch_one("SELECT ward_id FROM wards WHERE name = %s", (name,)):
        raise DuplicateError(f"Ward '{name}' already exists.")
    with db.transaction():
        ward_id = db.execute("INSERT INTO wards (name, ward_type, charge_per_day) "
                             "VALUES (%s, %s, %s)", (name, ward_type, charge))
        prefix = name[:1].upper()
        for i in range(1, int(beds_count) + 1):
            db.execute("INSERT INTO beds (ward_id, bed_no) VALUES (%s, %s)",
                       (ward_id, f"{prefix}-{i:02d}"))
    audit(db, actor, "CREATE", "wards", ward_id, f"{name} with {beds_count} beds")
    return ward_id


def free_beds(db):
    return db.fetch_all("SELECT b.bed_id, b.bed_no, w.name AS ward, w.ward_type, "
                        "w.charge_per_day FROM beds b JOIN wards w ON w.ward_id = b.ward_id "
                        "WHERE b.is_occupied = 0 ORDER BY w.name, b.bed_no")
