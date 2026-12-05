"""
Patients: registration (by reception or self-registration with OTP), profile,
search.
"""

from medical import security, validators
from medical.exceptions import DuplicateError, NotFoundError, ValidationError
from medical.models import Patient
from medical.services.core import audit, notify_patient, send_email, send_sms
from medical.utils import today


def next_patient_id(db):
    """PAT-2026-0001, PAT-2026-0002 ... (numbering restarts every year)."""
    prefix = f"PAT-{today().year}-"
    last = db.fetch_value("SELECT MAX(patient_id) FROM patients WHERE patient_id LIKE %s",
                          (prefix + "%",))
    number = int(last[len(prefix):]) + 1 if last else 1
    return f"{prefix}{number:04d}"


def _clean(name, dob, gender, phone, blood_group, email, emergency_phone):
    return (validators.clean_name(name), validators.validate_dob(dob), gender,
            validators.validate_phone(phone), validators.validate_blood_group(blood_group),
            validators.validate_email(email),
            validators.validate_phone(emergency_phone, required=False))


def register_patient(db, actor, name, dob, gender, phone, blood_group, email="",
                     allergies="", emergency_name="", emergency_phone="", address="",
                     user_id=None):
    name, dob, gender, phone, blood_group, email, emergency_phone = _clean(
        name, dob, gender, phone, blood_group, email, emergency_phone)
    same = db.fetch_one("SELECT patient_id FROM patients WHERE phone = %s AND name = %s "
                        "AND dob = %s", (phone, name, dob))
    if same:
        raise DuplicateError(f"{name} is already registered as {same['patient_id']}.")
    patient_id = next_patient_id(db)
    db.execute("INSERT INTO patients (patient_id, user_id, name, dob, gender, phone, email, "
               "blood_group, allergies, emergency_name, emergency_phone, address) "
               "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
               (patient_id, user_id, name, dob, gender, phone, email, blood_group,
                allergies.strip(), emergency_name.strip(), emergency_phone, address.strip()))
    audit(db, actor, "CREATE", "patients", patient_id, name)
    return patient_id


def get_patient(db, patient_id):
    row = db.fetch_one("SELECT * FROM patients WHERE patient_id = %s",
                       ((patient_id or "").strip().upper(),))
    if row is None:
        raise NotFoundError(f"Patient '{patient_id}' not found.")
    return Patient.from_row(row)


def list_patients(db):
    return [Patient.from_row(r) for r in
            db.fetch_all("SELECT * FROM patients ORDER BY created_at DESC")]


def search_patients(db, text, limit=50):
    text = (text or "").strip()
    if not text:
        rows = db.fetch_all(f"SELECT * FROM patients ORDER BY created_at DESC LIMIT {int(limit)}")
    else:
        like = f"%{text}%"
        rows = db.fetch_all("SELECT * FROM patients WHERE patient_id LIKE %s OR name LIKE %s "
                            "OR phone LIKE %s OR email LIKE %s ORDER BY name "
                            f"LIMIT {int(limit)}", (like, like, like, like))
    return [Patient.from_row(r) for r in rows]


def update_patient(db, actor, patient_id, name, dob, gender, phone, blood_group, email,
                   allergies, emergency_name, emergency_phone, address):
    get_patient(db, patient_id)
    name, dob, gender, phone, blood_group, email, emergency_phone = _clean(
        name, dob, gender, phone, blood_group, email, emergency_phone)
    db.execute("UPDATE patients SET name=%s, dob=%s, gender=%s, phone=%s, blood_group=%s, "
               "email=%s, allergies=%s, emergency_name=%s, emergency_phone=%s, address=%s "
               "WHERE patient_id=%s",
               (name, dob, gender, phone, blood_group, email, allergies.strip(),
                emergency_name.strip(), emergency_phone, address.strip(), patient_id))
    user_id = db.fetch_value("SELECT user_id FROM patients WHERE patient_id = %s", (patient_id,))
    if user_id:
        db.execute("UPDATE users SET full_name = %s, phone = %s WHERE user_id = %s",
                   (name, phone, user_id))
    audit(db, actor, "UPDATE", "patients", patient_id, "profile")


def update_medical_profile(db, actor, patient_id, blood_group, allergies, emergency_name,
                           emergency_phone, address):
    """What a patient can edit about themselves."""
    blood_group = validators.validate_blood_group(blood_group)
    emergency_phone = validators.validate_phone(emergency_phone, required=False)
    db.execute("UPDATE patients SET blood_group=%s, allergies=%s, emergency_name=%s, "
               "emergency_phone=%s, address=%s WHERE patient_id=%s",
               (blood_group, allergies.strip(), emergency_name.strip(), emergency_phone,
                address.strip(), patient_id))
    audit(db, actor, "UPDATE", "patients", patient_id, "medical profile (self)")


# ---------------------------------------------------------------------
#  Self registration with email OTP
# ---------------------------------------------------------------------
def start_self_registration(db, email, phone):
    """Check email/phone and send an OTP. Returns (otp, expires_at, really_emailed)."""
    email = validators.validate_email(email, required=True)
    phone = validators.validate_phone(phone)
    if db.fetch_one("SELECT user_id FROM users WHERE email = %s", (email,)):
        raise DuplicateError("An account with this email already exists. Please log in.")
    otp = security.generate_otp()
    sent = send_email(email, "Your registration OTP",
                      f"Your OTP is {otp}. It is valid for {security.OTP_VALID_MINUTES} minutes.")
    send_sms(phone, f"Your hospital registration OTP is {otp}")
    return otp, security.otp_expiry(), sent


def complete_self_registration(db, actor, password, name, dob, gender, phone, blood_group,
                               email, allergies="", emergency_name="", emergency_phone="",
                               address=""):
    from medical.services import auth
    validators.validate_password(password)
    email = validators.validate_email(email, required=True)
    if db.fetch_one("SELECT user_id FROM users WHERE email = %s", (email,)):
        raise DuplicateError("An account with this email already exists.")
    existing = db.fetch_one("SELECT patient_id, user_id FROM patients WHERE phone = %s AND "
                            "name = %s AND dob = %s",
                            (validators.validate_phone(phone), validators.clean_name(name), dob))
    if existing and existing["user_id"]:
        raise DuplicateError("You already have an online account. Please log in.")
    with db.transaction():
        username = email.split("@")[0].replace("-", "_")[:30]
        base, n = username, 1
        while db.fetch_one("SELECT user_id FROM users WHERE username = %s", (username,)):
            n += 1
            username = f"{base}{n}"
        if len(username) < 3:
            username = (username + "user")[:10]
        user_id = auth.create_user(db, actor, username, password, "patient", name, email,
                                   phone, must_change=False)
        if existing:      # already registered at reception -> link the account
            patient_id = existing["patient_id"]
            db.execute("UPDATE patients SET user_id = %s, email = %s WHERE patient_id = %s",
                       (user_id, email, patient_id))
        else:
            patient_id = register_patient(db, actor, name, dob, gender, phone, blood_group,
                                          email, allergies, emergency_name, emergency_phone,
                                          address, user_id)
    notify_patient(db, patient_id, "Welcome!",
                   f"Your Patient ID is {patient_id}. You can log in with your email.",
                   ("In-app", "Email"))
    return patient_id, username


def create_login_for_patient(db, actor, patient_id):
    """Reception can create an online login for an existing patient."""
    from medical.services import auth
    p = get_patient(db, patient_id)
    if p.user_id:
        raise DuplicateError("This patient already has an online account.")
    if not p.email:
        raise ValidationError("Add the patient's email first.")
    temp = security.generate_temp_password()
    user_id = auth.create_user(db, actor, p.patient_id.lower().replace("-", "_"), temp,
                               "patient", p.name, p.email, p.phone, must_change=True)
    db.execute("UPDATE patients SET user_id = %s WHERE patient_id = %s", (user_id, patient_id))
    notify_patient(db, patient_id, "Online account created",
                   f"Log in with your Patient ID {patient_id} and temporary password {temp}.",
                   ("In-app", "Email", "SMS"))
    return temp
