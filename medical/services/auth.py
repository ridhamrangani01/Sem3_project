"""
Login, users, roles and permissions.
"""

from datetime import datetime

from medical import security, validators
from medical.exceptions import (AuthError, DuplicateError, NotFoundError,
                                ValidationError)
from medical.models import User
from medical.services.core import audit, notify_user
from medical.utils import ROLES, STAFF_ROLES

# ---------------------------------------------------------------------
#  Permission registry: key -> (menu label, roles that CAN get it, default roles)
#  Admin can switch each permission on/off per role in "Roles & Permissions".
# ---------------------------------------------------------------------
PERMISSIONS = {
    # admin
    "admin_dashboard":   ("Dashboard", {"admin"}, {"admin"}),
    "users":             ("User Management", {"admin"}, {"admin"}),
    "permissions":       ("Roles & Permissions", {"admin"}, {"admin"}),
    "departments":       ("Departments", {"admin"}, {"admin"}),
    "doctors_admin":     ("Doctors & Schedules", {"admin"}, {"admin"}),
    "lab_tests_admin":   ("Lab Tests", {"admin"}, {"admin"}),
    "wards_admin":       ("Wards & Beds", {"admin"}, {"admin"}),
    "reports":           ("Reports", {"admin", "pharmacist"}, {"admin"}),
    "audit_log":         ("Audit Log", {"admin"}, {"admin"}),
    "notices_admin":     ("Notices", {"admin"}, {"admin"}),
    "hospital_settings": ("Hospital Settings", {"admin"}, {"admin"}),
    "backup":            ("Backup & Restore", {"admin"}, {"admin"}),
    # doctor
    "doctor_dashboard":  ("My Dashboard", {"doctor"}, {"doctor"}),
    "consultation":      ("Consultation", {"doctor"}, {"doctor"}),
    "patient_history":   ("Patient History", {"doctor", "admin"}, {"doctor"}),
    "lab_results_doctor": ("Lab Results", {"doctor"}, {"doctor"}),
    "my_schedule":       ("Availability & Leave", {"doctor"}, {"doctor"}),
    # receptionist
    "reception_dashboard": ("Reception Dashboard", {"receptionist"}, {"receptionist"}),
    "register_patient":  ("Register Patient", {"receptionist", "admin"}, {"receptionist"}),
    "patients":          ("Patients", {"receptionist", "admin", "doctor"},
                          {"receptionist", "admin"}),
    "appointments":      ("Appointments", {"receptionist", "admin"}, {"receptionist"}),
    "queue":             ("Queue & Tokens", {"receptionist", "admin"}, {"receptionist"}),
    "vitals":            ("Vitals", {"receptionist", "doctor"}, {"receptionist"}),
    "billing":           ("Billing", {"receptionist", "admin"}, {"receptionist"}),
    "lab_desk":          ("Lab Orders & Results", {"receptionist"}, {"receptionist"}),
    "admissions":        ("Admissions (IPD)", {"receptionist", "admin"}, {"receptionist"}),
    "reminders":         ("Reminders", {"receptionist"}, {"receptionist"}),
    # pharmacist
    "pharmacy_dashboard": ("Pharmacy Dashboard", {"pharmacist"}, {"pharmacist"}),
    "inventory":         ("Inventory", {"pharmacist", "admin"}, {"pharmacist"}),
    "dispense":          ("Dispense Prescription", {"pharmacist"}, {"pharmacist"}),
    "pharmacy_billing":  ("Counter Sale & Returns", {"pharmacist"}, {"pharmacist"}),
    "suppliers":         ("Suppliers & Purchases", {"pharmacist", "admin"}, {"pharmacist"}),
    "stock_reports":     ("Stock Reports", {"pharmacist", "admin"}, {"pharmacist"}),
    # patient
    "patient_dashboard": ("My Dashboard", {"patient"}, {"patient"}),
    "book_appointment":  ("Book Appointment", {"patient"}, {"patient"}),
    "my_appointments":   ("My Appointments", {"patient"}, {"patient"}),
    "my_records":        ("My Records", {"patient"}, {"patient"}),
    "my_bills":          ("Bills & Payments", {"patient"}, {"patient"}),
    "my_profile":        ("My Profile", {"patient"}, {"patient"}),
    "symptom_checker":   ("Symptom Checker", {"patient", "receptionist"}, {"patient"}),
}


def seed_default_permissions(db):
    for key, (_, _, defaults) in PERMISSIONS.items():
        for role in defaults:
            db.execute("INSERT IGNORE INTO role_permissions (role, permission) "
                       "VALUES (%s, %s)", (role, key))


def role_permissions(db, role):
    rows = db.fetch_all("SELECT permission FROM role_permissions WHERE role = %s", (role,))
    return {r["permission"] for r in rows if r["permission"] in PERMISSIONS}


def set_role_permissions(db, actor, role, permissions):
    allowed = {k for k, (_, roles, _) in PERMISSIONS.items() if role in roles}
    permissions = set(permissions) & allowed
    if role == "admin":
        permissions |= {"users", "permissions"}      # admin can never lock itself out
    with db.transaction():
        db.execute("DELETE FROM role_permissions WHERE role = %s", (role,))
        for p in sorted(permissions):
            db.execute("INSERT INTO role_permissions (role, permission) VALUES (%s, %s)",
                       (role, p))
    audit(db, actor, "UPDATE", "role_permissions", role, ", ".join(sorted(permissions)))


# ---------------------------------------------------------------------
#  Login
# ---------------------------------------------------------------------
def _load_user(db, row):
    user = User.from_row(row)
    user.permissions = role_permissions(db, user.role)
    if user.role == "doctor":
        user.doctor_id = db.fetch_value("SELECT doctor_id FROM doctors WHERE user_id = %s",
                                        (user.user_id,))
    elif user.role == "patient":
        user.patient_id = db.fetch_value("SELECT patient_id FROM patients WHERE "
                                         "user_id = %s", (user.user_id,))
    return user


def login(db, login_id, password):
    """login_id may be a username, an email or a Patient ID."""
    login_id = (login_id or "").strip()
    row = db.fetch_one("SELECT * FROM users WHERE username = %s OR (email = %s AND "
                       "email <> '')", (login_id.lower(), login_id.lower()))
    if row is None and login_id.upper().startswith("PAT-"):
        row = db.fetch_one("SELECT u.* FROM users u JOIN patients p ON p.user_id = u.user_id "
                           "WHERE p.patient_id = %s", (login_id.upper(),))
    if row is None:
        raise AuthError("Wrong username or password.")
    user = _load_user(db, row)
    if not user.check_password(password):
        audit(db, user, "LOGIN_FAIL", "users", user.user_id, "wrong password")
        raise AuthError("Wrong username or password.")
    if not user.is_active:
        raise AuthError("This account is blocked. Please contact the hospital admin.")
    if user.role == "doctor" and not user.doctor_id:
        raise AuthError("This doctor account is not linked to a doctor profile yet.")
    if user.role == "patient" and not user.patient_id:
        raise AuthError("This patient account has no patient record.")
    db.execute("UPDATE users SET last_login = %s WHERE user_id = %s",
               (datetime.now(), user.user_id))
    audit(db, user, "LOGIN", "users", user.user_id)
    return user


def reload_user(db, user_id):
    row = db.fetch_one("SELECT * FROM users WHERE user_id = %s", (user_id,))
    if row is None:
        raise AuthError("Account not found.")
    return _load_user(db, row)


def change_password(db, user, old_password, new_password):
    if not user.check_password(old_password):
        raise ValidationError("Current password is wrong.")
    validators.validate_password(new_password)
    if old_password == new_password:
        raise ValidationError("New password must be different.")
    db.execute("UPDATE users SET password_hash = %s, must_change_password = 0 "
               "WHERE user_id = %s", (security.hash_password(new_password), user.user_id))
    audit(db, user, "UPDATE", "users", user.user_id, "changed own password")


# ---------------------------------------------------------------------
#  User management (admin)
# ---------------------------------------------------------------------
def list_users(db, role=None):
    query = ("SELECT u.user_id, u.username, u.full_name, u.role, u.email, u.phone, "
             "u.is_active, u.last_login, u.created_at, d.doctor_id, p.patient_id "
             "FROM users u LEFT JOIN doctors d ON d.user_id = u.user_id "
             "LEFT JOIN patients p ON p.user_id = u.user_id")
    if role:
        return db.fetch_all(query + " WHERE u.role = %s ORDER BY u.user_id", (role,))
    return db.fetch_all(query + " ORDER BY u.user_id")


def get_user_row(db, user_id):
    row = db.fetch_one("SELECT * FROM users WHERE user_id = %s", (user_id,))
    if row is None:
        raise NotFoundError(f"User {user_id} not found.")
    return row


def create_user(db, actor, username, password, role, full_name, email="", phone="",
                must_change=True):
    if role not in ROLES:
        raise ValidationError("Invalid role.")
    username = validators.validate_username(username)
    validators.validate_password(password)
    full_name = validators.clean_name(full_name, "Full name")
    email = validators.validate_email(email)
    phone = validators.validate_phone(phone, required=False)
    if db.fetch_one("SELECT user_id FROM users WHERE username = %s", (username,)):
        raise DuplicateError(f"Username '{username}' is already taken.")
    if email and db.fetch_one("SELECT user_id FROM users WHERE email = %s", (email,)):
        raise DuplicateError(f"Email '{email}' is already used by another account.")
    user_id = db.execute(
        "INSERT INTO users (username, password_hash, role, full_name, email, phone, "
        "must_change_password) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (username, security.hash_password(password), role, full_name, email, phone,
         1 if must_change else 0))
    audit(db, actor, "CREATE", "users", user_id, f"{username} ({role})")
    return user_id


def update_user(db, actor, user_id, full_name, email, phone):
    row = get_user_row(db, user_id)
    full_name = validators.clean_name(full_name, "Full name")
    email = validators.validate_email(email)
    phone = validators.validate_phone(phone, required=False)
    if email and db.fetch_one("SELECT user_id FROM users WHERE email = %s AND user_id <> %s",
                              (email, user_id)):
        raise DuplicateError(f"Email '{email}' is already used by another account.")
    db.execute("UPDATE users SET full_name = %s, email = %s, phone = %s WHERE user_id = %s",
               (full_name, email, phone, user_id))
    audit(db, actor, "UPDATE", "users", user_id, f"{row['username']}: profile")


def set_user_active(db, actor, user_id, active):
    row = get_user_row(db, user_id)
    if getattr(actor, "user_id", None) == user_id and not active:
        raise ValidationError("You cannot block your own account.")
    if row["role"] == "admin" and not active:
        admins = db.fetch_value("SELECT COUNT(*) FROM users WHERE role='admin' AND "
                                "is_active=1", default=0)
        if admins <= 1:
            raise ValidationError("At least one active admin is required.")
    db.execute("UPDATE users SET is_active = %s WHERE user_id = %s", (1 if active else 0, user_id))
    audit(db, actor, "UPDATE", "users", user_id,
          f"{row['username']} {'unblocked' if active else 'blocked'}")


def reset_password(db, actor, user_id):
    """Create a temporary password; the user must change it at next login."""
    row = get_user_row(db, user_id)
    temp = security.generate_temp_password()
    db.execute("UPDATE users SET password_hash = %s, must_change_password = 1 "
               "WHERE user_id = %s", (security.hash_password(temp), user_id))
    audit(db, actor, "UPDATE", "users", user_id, f"{row['username']}: password reset")
    notify_user(db, user_id, "Password reset",
                "Your password was reset by the admin. Please set a new one after login.",
                ("In-app", "Email"), row["email"])
    return temp


def staff_roles():
    return STAFF_ROLES
