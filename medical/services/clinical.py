"""
Clinical work: vitals, consultation (diagnosis + notes + prescription + lab orders
+ follow-up), patient history, lab results.
"""

from datetime import datetime, timedelta

from medical import files
from medical.exceptions import NotFoundError, ValidationError
from medical.models import PrescriptionItem
from medical.services import appointments as appts
from medical.services import hospital
from medical.services.core import audit, notify_patient, notify_role, notify_user
from medical.utils import today

# =====================================================================
#  Vitals
# =====================================================================


def _check_bp(bp):
    bp = (bp or "").strip()
    if not bp:
        return ""
    parts = bp.split("/")
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        raise ValidationError("BP must look like 120/80.")
    sys_bp, dia_bp = int(parts[0]), int(parts[1])
    if not (50 <= sys_bp <= 260 and 30 <= dia_bp <= 160 and sys_bp > dia_bp):
        raise ValidationError("BP values look wrong. Example: 120/80.")
    return bp


def record_vitals(db, actor, patient_id, appt_id=None, bp="", sugar=None, weight=None,
                  temperature=None, pulse=None):
    bp = _check_bp(bp)
    checks = (("Sugar", sugar, 20, 600), ("Weight", weight, 0.5, 300),
              ("Temperature", temperature, 90, 110), ("Pulse", pulse, 30, 220))
    for label, value, low, high in checks:
        if value not in (None, 0, 0.0) and not (low <= float(value) <= high):
            raise ValidationError(f"{label} must be between {low} and {high}.")
    values = [v if v not in (0, 0.0) else None for v in (sugar, weight, temperature, pulse)]
    if not bp and all(v is None for v in values):
        raise ValidationError("Enter at least one vital.")
    vital_id = db.execute(
        "INSERT INTO vitals (patient_id, appt_id, bp, sugar, weight, temperature, pulse, "
        "recorded_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
        (patient_id, appt_id, bp or None, *values, actor.username))
    audit(db, actor, "CREATE", "vitals", vital_id, patient_id)
    return vital_id


def vitals_history(db, patient_id, limit=20):
    return db.fetch_all("SELECT * FROM vitals WHERE patient_id = %s ORDER BY recorded_at "
                        f"DESC LIMIT {int(limit)}", (patient_id,))


# =====================================================================
#  Consultation
# =====================================================================
def complete_consultation(db, actor, appt_id, diagnosis, notes, items, advice,
                          lab_test_ids, follow_up_days=0, book_follow_up=True):
    """
    Save everything from one consultation in ONE transaction.
    items: list of PrescriptionItem
    Returns dict with visit_id, presc_id, follow_up appointment id (or None).
    """
    a = appts.get_appointment(db, appt_id)
    if a["status"] not in ("Waiting", "With Doctor", "Booked"):
        raise ValidationError(f"This appointment is {a['status']}.")
    if a["appt_date"] != today():
        raise ValidationError("Consultation can only be done on the appointment day.")
    if len((diagnosis or "").strip()) < 2:
        raise ValidationError("Please enter a diagnosis.")
    if db.fetch_one("SELECT visit_id FROM visits WHERE appt_id = %s", (appt_id,)):
        raise ValidationError("This consultation is already saved.")
    for it in items:
        if not isinstance(it, PrescriptionItem) or it.duration_days < 1:
            raise ValidationError("Each medicine needs a duration of at least 1 day.")

    follow_date = today() + timedelta(days=int(follow_up_days)) if follow_up_days else None
    result = {"visit_id": None, "presc_id": None, "follow_up_appt": None, "lab_orders": 0}
    with db.transaction():
        visit_id = db.execute(
            "INSERT INTO visits (appt_id, patient_id, doctor_id, diagnosis, notes, "
            "follow_up_date) VALUES (%s,%s,%s,%s,%s,%s)",
            (appt_id, a["patient_id"], a["doctor_id"], diagnosis.strip()[:255],
             (notes or "").strip(), follow_date))
        result["visit_id"] = visit_id
        if items:
            presc_id = db.execute(
                "INSERT INTO prescriptions (visit_id, patient_id, doctor_id, instructions) "
                "VALUES (%s,%s,%s,%s)", (visit_id, a["patient_id"], a["doctor_id"],
                                         (advice or "").strip()))
            for it in items:
                db.execute("INSERT INTO prescription_items (presc_id, medicine_name, dosage, "
                           "duration_days, quantity, instructions) VALUES (%s,%s,%s,%s,%s,%s)",
                           (presc_id, *it.to_tuple()))
            result["presc_id"] = presc_id
        for test_id in lab_test_ids:
            db.execute("INSERT INTO lab_orders (visit_id, patient_id, doctor_id, test_id) "
                       "VALUES (%s,%s,%s,%s)", (visit_id, a["patient_id"], a["doctor_id"],
                                                test_id))
        result["lab_orders"] = len(lab_test_ids)
        db.execute("UPDATE appointments SET status = 'Completed' WHERE appt_id = %s", (appt_id,))

    audit(db, actor, "CREATE", "visits", result["visit_id"],
          f"appt #{appt_id}: {diagnosis[:60]} | {len(items)} medicines | "
          f"{len(lab_test_ids)} lab tests")

    if follow_date and book_follow_up:
        slot = _first_free_slot_from(db, a["doctor_id"], follow_date)
        if slot:
            result["follow_up_appt"] = appts.book(db, actor, a["patient_id"], a["doctor_id"],
                                                  slot[0], slot[1], "Follow-up",
                                                  is_follow_up=True)
            result["follow_up_date"] = slot[0]
    if result["presc_id"]:
        notify_patient(db, a["patient_id"], "Prescription ready",
                       "Your prescription is ready. Show your Patient ID at the pharmacy.",
                       ("In-app",))
        notify_role(db, "pharmacist", "New prescription",
                    f"Prescription #{result['presc_id']} for {a['patient_id']}")
    if lab_test_ids:
        notify_role(db, "receptionist", "Lab tests ordered",
                    f"{len(lab_test_ids)} test(s) for {a['patient_id']}")
    return result


def _first_free_slot_from(db, doctor_id, start_day, search_days=14):
    for i in range(search_days):
        day = start_day + timedelta(days=i)
        slots = hospital.free_slots(db, doctor_id, day)
        if slots:
            return day, slots[0]
    return None


# =====================================================================
#  History
# =====================================================================
def visit_history(db, patient_id):
    visits = db.fetch_all(
        "SELECT v.*, d.name AS doctor_name, dp.name AS department, a.appt_date, a.time_slot "
        "FROM visits v JOIN doctors d ON d.doctor_id = v.doctor_id "
        "JOIN departments dp ON dp.dept_id = d.dept_id "
        "LEFT JOIN appointments a ON a.appt_id = v.appt_id "
        "WHERE v.patient_id = %s ORDER BY v.created_at DESC", (patient_id,))
    for v in visits:
        v["prescription"] = get_prescription_by_visit(db, v["visit_id"])
        v["labs"] = db.fetch_all(
            "SELECT lo.*, lt.name AS test_name FROM lab_orders lo JOIN lab_tests lt "
            "ON lt.test_id = lo.test_id WHERE lo.visit_id = %s", (v["visit_id"],))
    return visits


def get_prescription_by_visit(db, visit_id):
    p = db.fetch_one("SELECT * FROM prescriptions WHERE visit_id = %s", (visit_id,))
    if p:
        p["items"] = db.fetch_all("SELECT * FROM prescription_items WHERE presc_id = %s "
                                  "ORDER BY item_id", (p["presc_id"],))
    return p


def get_prescription(db, presc_id):
    p = db.fetch_one(
        "SELECT pr.*, p.name AS patient_name, d.name AS doctor_name, v.diagnosis, "
        "v.follow_up_date FROM prescriptions pr JOIN patients p ON p.patient_id = pr.patient_id "
        "JOIN doctors d ON d.doctor_id = pr.doctor_id JOIN visits v ON v.visit_id = pr.visit_id "
        "WHERE pr.presc_id = %s", (presc_id,))
    if p is None:
        raise NotFoundError(f"Prescription #{presc_id} not found.")
    p["items"] = db.fetch_all("SELECT * FROM prescription_items WHERE presc_id = %s "
                              "ORDER BY item_id", (presc_id,))
    return p


def list_prescriptions(db, patient_id=None, statuses=None):
    query = ("SELECT pr.*, p.name AS patient_name, d.name AS doctor_name, v.diagnosis "
             "FROM prescriptions pr JOIN patients p ON p.patient_id = pr.patient_id "
             "JOIN doctors d ON d.doctor_id = pr.doctor_id "
             "JOIN visits v ON v.visit_id = pr.visit_id WHERE 1=1")
    params = []
    if patient_id:
        query += " AND pr.patient_id = %s"
        params.append(patient_id)
    if statuses:
        query += " AND pr.status IN (" + ",".join(["%s"] * len(statuses)) + ")"
        params.extend(statuses)
    return db.fetch_all(query + " ORDER BY pr.presc_id DESC", tuple(params))


# =====================================================================
#  Lab orders and results
# =====================================================================
LAB_QUERY = ("SELECT lo.*, lt.name AS test_name, lt.price, p.name AS patient_name, "
             "d.name AS doctor_name FROM lab_orders lo "
             "JOIN lab_tests lt ON lt.test_id = lo.test_id "
             "JOIN patients p ON p.patient_id = lo.patient_id "
             "JOIN doctors d ON d.doctor_id = lo.doctor_id")


def list_lab_orders(db, status=None, patient_id=None, doctor_id=None):
    query, params = LAB_QUERY + " WHERE 1=1", []
    if status:
        query += " AND lo.status = %s"
        params.append(status)
    if patient_id:
        query += " AND lo.patient_id = %s"
        params.append(patient_id)
    if doctor_id:
        query += " AND lo.doctor_id = %s"
        params.append(doctor_id)
    return db.fetch_all(query + " ORDER BY lo.order_id DESC", tuple(params))


def get_lab_order(db, order_id):
    row = db.fetch_one(LAB_QUERY + " WHERE lo.order_id = %s", (order_id,))
    if row is None:
        raise NotFoundError(f"Lab order #{order_id} not found.")
    return row


def upload_lab_result(db, actor, order_id, result_notes, filename=None, data=None):
    order = get_lab_order(db, order_id)
    if not (result_notes or "").strip() and not data:
        raise ValidationError("Enter the result or upload a report file.")
    path = order["result_file"]
    if data:
        path = files.save_upload("uploads/lab_results", filename, data)
    db.execute("UPDATE lab_orders SET status = 'Completed', result_notes = %s, "
               "result_file = %s, result_at = %s WHERE order_id = %s",
               ((result_notes or "").strip(), path, datetime.now(), order_id))
    audit(db, actor, "UPDATE", "lab_orders", order_id, f"result uploaded ({order['test_name']})")
    notify_patient(db, order["patient_id"], "Lab report ready",
                   f"Your {order['test_name']} report is ready. Download it from My Records.")
    doctor_user = db.fetch_value("SELECT user_id FROM doctors WHERE doctor_id = %s",
                                 (order["doctor_id"],))
    if doctor_user:
        notify_user(db, doctor_user, "Lab result uploaded",
                    f"{order['test_name']} for {order['patient_name']} ({order['patient_id']})")
