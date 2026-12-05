"""In-patient department: admit to a bed, discharge with a bill."""

from datetime import datetime

from medical.exceptions import NotFoundError, ValidationError
from medical.services import billing
from medical.services.core import audit, notify_patient
from medical.utils import stay_days

ADM_QUERY = ("SELECT a.*, p.name AS patient_name, d.name AS doctor_name, b.bed_no, "
             "w.name AS ward, w.charge_per_day FROM admissions a "
             "JOIN patients p ON p.patient_id = a.patient_id "
             "JOIN doctors d ON d.doctor_id = a.doctor_id "
             "JOIN beds b ON b.bed_id = a.bed_id JOIN wards w ON w.ward_id = b.ward_id")


def list_admissions(db, status=None, patient_id=None):
    query, params = ADM_QUERY + " WHERE 1=1", []
    if status:
        query += " AND a.status = %s"
        params.append(status)
    if patient_id:
        query += " AND a.patient_id = %s"
        params.append(patient_id)
    return db.fetch_all(query + " ORDER BY a.admission_id DESC", tuple(params))


def admit(db, actor, patient_id, doctor_id, bed_id, reason):
    if db.fetch_one("SELECT admission_id FROM admissions WHERE patient_id = %s AND "
                    "status = 'Admitted'", (patient_id,)):
        raise ValidationError("This patient is already admitted.")
    with db.transaction():
        bed = db.fetch_one("SELECT * FROM beds WHERE bed_id = %s FOR UPDATE", (bed_id,))
        if bed is None or bed["is_occupied"]:
            raise ValidationError("This bed is not free.")
        adm_id = db.execute("INSERT INTO admissions (patient_id, doctor_id, bed_id, reason, "
                            "admitted_at) VALUES (%s,%s,%s,%s,%s)",
                            (patient_id, doctor_id, bed_id, reason, datetime.now()))
        db.execute("UPDATE beds SET is_occupied = 1 WHERE bed_id = %s", (bed_id,))
    audit(db, actor, "CREATE", "admissions", adm_id, f"{patient_id} bed {bed['bed_no']}")
    return adm_id


def discharge(db, actor, admission_id, notes, payment_mode="Pending", discharge_time=None):
    rows = db.fetch_all(ADM_QUERY + " WHERE a.admission_id = %s", (admission_id,))
    if not rows:
        raise NotFoundError("Admission not found.")
    adm = rows[0]
    if adm["status"] != "Admitted":
        raise ValidationError("Patient is already discharged.")
    out = discharge_time or datetime.now()
    days = stay_days(adm["admitted_at"], out)
    items = [(f"{adm['ward']} bed {adm['bed_no']} - {days} day(s)", days,
              float(adm["charge_per_day"]), None)]
    with db.transaction():
        db.execute("UPDATE admissions SET status = 'Discharged', discharged_at = %s, "
                   "discharge_notes = %s WHERE admission_id = %s", (out, notes, admission_id))
        db.execute("UPDATE beds SET is_occupied = 0 WHERE bed_id = %s", (adm["bed_id"],))
        invoice_id, invoice_no = billing.create_invoice(
            db, actor, "Admission", items, adm["patient_id"], payment_mode=payment_mode,
            admission_id=admission_id)
    audit(db, actor, "UPDATE", "admissions", admission_id, f"discharged after {days} days")
    notify_patient(db, adm["patient_id"], "Discharged",
                   f"You were discharged. Bill {invoice_no} is available in My Records.")
    return invoice_id, invoice_no, days
