"""
Appointments: book, reschedule, cancel, queue / tokens, reminders.

Status flow:  Booked -> Waiting (checked in, token given) -> With Doctor -> Completed
              Booked / Waiting -> Cancelled or No Show
"""

from datetime import datetime, timedelta

from medical.exceptions import (DoctorNotAvailableError, NotFoundError,
                                SlotNotAvailableError, ValidationError)
from medical.services import hospital
from medical.services.core import audit, notify_patient, notify_user
from medical.utils import today

APPT_QUERY = """
    SELECT a.*, p.name AS patient_name, p.phone AS patient_phone, p.dob, p.gender,
           p.allergies, d.name AS doctor_name, d.fee, dp.name AS department
    FROM appointments a
    JOIN patients p ON p.patient_id = a.patient_id
    JOIN doctors d ON d.doctor_id = a.doctor_id
    JOIN departments dp ON dp.dept_id = d.dept_id
"""


def get_appointment(db, appt_id):
    row = db.fetch_one(APPT_QUERY + " WHERE a.appt_id = %s", (appt_id,))
    if row is None:
        raise NotFoundError(f"Appointment #{appt_id} not found.")
    return row


def list_appointments(db, day=None, doctor_id=None, patient_id=None, statuses=None,
                      date_from=None, date_to=None, limit=1000):
    query, params = APPT_QUERY + " WHERE 1=1", []
    if day:
        query += " AND a.appt_date = %s"
        params.append(day)
    if date_from:
        query += " AND a.appt_date >= %s"
        params.append(date_from)
    if date_to:
        query += " AND a.appt_date <= %s"
        params.append(date_to)
    if doctor_id:
        query += " AND a.doctor_id = %s"
        params.append(doctor_id)
    if patient_id:
        query += " AND a.patient_id = %s"
        params.append(patient_id)
    if statuses:
        query += " AND a.status IN (" + ",".join(["%s"] * len(statuses)) + ")"
        params.extend(statuses)
    query += f" ORDER BY a.appt_date DESC, a.time_slot LIMIT {int(limit)}"
    return db.fetch_all(query, tuple(params))


def _check_slot(db, doctor_id, day, slot, ignore_appt_id=None):
    doctor = hospital.get_doctor(db, doctor_id)
    if not doctor.is_active:
        raise DoctorNotAvailableError(f"Dr. {doctor.name} is not taking appointments.")
    if day < today():
        raise ValidationError("Cannot book a date in the past.")
    if day > today() + timedelta(days=90):
        raise ValidationError("Appointments can be booked up to 90 days ahead.")
    if not doctor.works_on(day):
        raise DoctorNotAvailableError(f"Dr. {doctor.name} does not work on {day:%A}. "
                                      f"Working days: {doctor.days_text()}")
    if hospital.doctor_on_leave(db, doctor_id, day):
        raise DoctorNotAvailableError(f"Dr. {doctor.name} is on leave on {day}.")
    if slot not in hospital.free_slots(db, doctor_id, day, ignore_appt_id):
        raise SlotNotAvailableError(f"The {slot} slot on {day} is not available. "
                                    "Please choose another slot.")
    return doctor


def book(db, actor, patient_id, doctor_id, day, slot, reason="", is_follow_up=False):
    doctor = _check_slot(db, doctor_id, day, slot)
    clash = db.fetch_one("SELECT appt_id FROM appointments WHERE patient_id = %s AND "
                         "appt_date = %s AND time_slot = %s AND status NOT IN "
                         "('Cancelled','No Show')", (patient_id, day, slot))
    if clash:
        raise SlotNotAvailableError("The patient already has an appointment at this time.")
    appt_id = db.execute(
        "INSERT INTO appointments (patient_id, doctor_id, appt_date, time_slot, reason, "
        "is_follow_up, booked_by) VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (patient_id, doctor_id, day, slot, (reason or "").strip()[:255],
         1 if is_follow_up else 0, actor.username))
    audit(db, actor, "CREATE", "appointments", appt_id,
          f"{patient_id} with {doctor_id} on {day} {slot}")
    notify_patient(db, patient_id, "Appointment confirmed",
                   f"Appointment #{appt_id} with Dr. {doctor.name} ({doctor.department}) "
                   f"on {day:%d %b %Y} at {slot}.")
    if doctor.user_id:
        notify_user(db, doctor.user_id, "New appointment",
                    f"#{appt_id} on {day:%d %b} at {slot}" + (" (follow-up)" if is_follow_up else ""))
    return appt_id


def reschedule(db, actor, appt_id, new_day, new_slot):
    a = get_appointment(db, appt_id)
    if a["status"] != "Booked":
        raise ValidationError(f"Only 'Booked' appointments can be rescheduled "
                              f"(this one is {a['status']}).")
    _check_slot(db, a["doctor_id"], new_day, new_slot, ignore_appt_id=appt_id)
    db.execute("UPDATE appointments SET appt_date = %s, time_slot = %s WHERE appt_id = %s",
               (new_day, new_slot, appt_id))
    audit(db, actor, "UPDATE", "appointments", appt_id,
          f"rescheduled {a['appt_date']} {a['time_slot']} -> {new_day} {new_slot}")
    notify_patient(db, a["patient_id"], "Appointment rescheduled",
                   f"#{appt_id} with Dr. {a['doctor_name']} is now on {new_day:%d %b %Y} "
                   f"at {new_slot}.")


def cancel(db, actor, appt_id, reason=""):
    a = get_appointment(db, appt_id)
    if a["status"] not in ("Booked", "Waiting"):
        raise ValidationError(f"Cannot cancel an appointment that is {a['status']}.")
    db.execute("UPDATE appointments SET status = 'Cancelled', token_no = NULL "
               "WHERE appt_id = %s", (appt_id,))
    audit(db, actor, "UPDATE", "appointments", appt_id, f"cancelled. {reason}")
    notify_patient(db, a["patient_id"], "Appointment cancelled",
                   f"#{appt_id} with Dr. {a['doctor_name']} on {a['appt_date']:%d %b} at "
                   f"{a['time_slot']} was cancelled. {reason}")


# ---------------------------------------------------------------------
#  Queue and tokens
# ---------------------------------------------------------------------
def check_in(db, actor, appt_id):
    a = get_appointment(db, appt_id)
    if a["appt_date"] != today():
        raise ValidationError("Only today's appointments can be checked in.")
    if a["status"] != "Booked":
        raise ValidationError(f"Appointment is already {a['status']}.")
    with db.transaction():
        token = int(db.fetch_value("SELECT COALESCE(MAX(token_no), 0) FROM appointments "
                                   "WHERE doctor_id = %s AND appt_date = %s",
                                   (a["doctor_id"], a["appt_date"]), 0)) + 1
        db.execute("UPDATE appointments SET status = 'Waiting', token_no = %s, "
                   "checked_in_at = %s WHERE appt_id = %s", (token, datetime.now(), appt_id))
    audit(db, actor, "UPDATE", "appointments", appt_id, f"checked in, token {token}")
    return token


def set_status(db, actor, appt_id, status):
    allowed = {"Waiting": ("With Doctor", "No Show"), "With Doctor": ("Completed", "Waiting"),
               "Booked": ("No Show",)}
    a = get_appointment(db, appt_id)
    if status not in allowed.get(a["status"], ()):
        raise ValidationError(f"Cannot change status from {a['status']} to {status}.")
    db.execute("UPDATE appointments SET status = %s WHERE appt_id = %s", (status, appt_id))
    audit(db, actor, "UPDATE", "appointments", appt_id, f"{a['status']} -> {status}")


def queue(db, doctor_id=None, day=None):
    rows = list_appointments(db, day=day or today(), doctor_id=doctor_id,
                             statuses=("Booked", "Waiting", "With Doctor", "Completed"))
    order = {"With Doctor": 0, "Waiting": 1, "Booked": 2, "Completed": 3}
    return sorted(rows, key=lambda r: (order[r["status"]], r["token_no"] or 999,
                                       r["time_slot"]))


def call_next(db, actor, doctor_id):
    """Doctor calls the next waiting patient (lowest token)."""
    busy = db.fetch_one("SELECT appt_id FROM appointments WHERE doctor_id = %s AND "
                        "appt_date = %s AND status = 'With Doctor'", (doctor_id, today()))
    if busy:
        raise ValidationError("Finish the current patient first.")
    nxt = db.fetch_one("SELECT appt_id, token_no FROM appointments WHERE doctor_id = %s AND "
                       "appt_date = %s AND status = 'Waiting' ORDER BY token_no LIMIT 1",
                       (doctor_id, today()))
    if not nxt:
        raise ValidationError("No patient is waiting.")
    set_status(db, actor, nxt["appt_id"], "With Doctor")
    return nxt["appt_id"], nxt["token_no"]


# ---------------------------------------------------------------------
#  Reminders
# ---------------------------------------------------------------------
def send_reminders(db, actor, day):
    rows = list_appointments(db, day=day, statuses=("Booked",))
    for a in rows:
        notify_patient(db, a["patient_id"], "Appointment reminder",
                       f"Reminder: appointment with Dr. {a['doctor_name']} on "
                       f"{a['appt_date']:%d %b %Y} at {a['time_slot']}. Please arrive 10 "
                       "minutes early.")
    audit(db, actor, "NOTIFY", "appointments", str(day), f"{len(rows)} reminders sent")
    return len(rows)
