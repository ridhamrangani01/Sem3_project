"""Notices for staff/patients and patient feedback on doctors."""

from medical.exceptions import DuplicateError, ValidationError
from medical.services.core import audit, notify_role
from medical.utils import AUDIENCES


def create_notice(db, actor, title, message, audience, send_notification=True):
    if len((title or "").strip()) < 3 or len((message or "").strip()) < 3:
        raise ValidationError("Title and message are required.")
    if audience not in AUDIENCES:
        raise ValidationError("Invalid audience.")
    notice_id = db.execute("INSERT INTO notices (title, message, audience, created_by) "
                           "VALUES (%s,%s,%s,%s)",
                           (title.strip(), message.strip(), audience, actor.username))
    audit(db, actor, "CREATE", "notices", notice_id, f"{title} -> {audience}")
    if send_notification:
        roles = ("doctor", "receptionist", "pharmacist") if audience == "all" else (audience,)
        for role in roles:
            notify_role(db, role, f"Notice: {title.strip()}", message.strip()[:200])
    return notice_id


def set_notice_active(db, actor, notice_id, active):
    db.execute("UPDATE notices SET is_active = %s WHERE notice_id = %s",
               (1 if active else 0, notice_id))
    audit(db, actor, "UPDATE", "notices", notice_id, "shown" if active else "hidden")


def list_notices(db, audience=None, active_only=True):
    query, params = "SELECT * FROM notices WHERE 1=1", []
    if active_only:
        query += " AND is_active = 1"
    if audience:
        if audience == "patient":
            query += " AND audience = 'patient'"
        else:
            query += " AND audience IN ('all', %s)"
            params.append(audience)
    return db.fetch_all(query + " ORDER BY notice_id DESC", tuple(params))


def submit_feedback(db, actor, appt_id, rating, comment):
    a = db.fetch_one("SELECT * FROM appointments WHERE appt_id = %s", (appt_id,))
    if a is None or a["patient_id"] != getattr(actor, "patient_id", None):
        raise ValidationError("You can only rate your own appointments.")
    if a["status"] != "Completed":
        raise ValidationError("You can rate only completed visits.")
    if not 1 <= int(rating) <= 5:
        raise ValidationError("Rating must be 1 to 5 stars.")
    if db.fetch_one("SELECT feedback_id FROM feedback WHERE appt_id = %s", (appt_id,)):
        raise DuplicateError("You already rated this visit.")
    fid = db.execute("INSERT INTO feedback (patient_id, doctor_id, appt_id, rating, comment) "
                     "VALUES (%s,%s,%s,%s,%s)", (a["patient_id"], a["doctor_id"], appt_id,
                                                 int(rating), (comment or "").strip()[:500]))
    audit(db, actor, "CREATE", "feedback", fid, f"{a['doctor_id']}: {rating} stars")
    return fid


def doctor_ratings(db, doctor_id=None):
    query = ("SELECT d.doctor_id, d.name, ROUND(AVG(f.rating), 2) AS avg_rating, "
             "COUNT(f.feedback_id) AS reviews FROM doctors d LEFT JOIN feedback f "
             "ON f.doctor_id = d.doctor_id")
    if doctor_id:
        return db.fetch_one(query + " WHERE d.doctor_id = %s GROUP BY d.doctor_id",
                            (doctor_id,))
    return db.fetch_all(query + " GROUP BY d.doctor_id ORDER BY avg_rating DESC")


def recent_feedback(db, doctor_id=None, limit=20):
    query = ("SELECT f.*, p.name AS patient_name, d.name AS doctor_name FROM feedback f "
             "JOIN patients p ON p.patient_id = f.patient_id "
             "JOIN doctors d ON d.doctor_id = f.doctor_id")
    params = ()
    if doctor_id:
        query += " WHERE f.doctor_id = %s"
        params = (doctor_id,)
    return db.fetch_all(query + f" ORDER BY f.feedback_id DESC LIMIT {int(limit)}", params)
