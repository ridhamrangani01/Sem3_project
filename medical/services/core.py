"""
Shared services: hospital settings, audit log, notifications (in-app, SMS, email).
"""

import smtplib
from email.message import EmailMessage

from medical import files
from medical.utils import read_config

DEFAULT_SETTINGS = {
    "hospital_name": "Nidaan Hospital",
    "tagline": "Care that feels like family",
    "address": "SG Highway, Ahmedabad, Gujarat",
    "phone": "079-40001234",
    "email": "care@nidaan.example",
    "tax_percent": "5",
    "invoice_prefix": "INV",
    "invoice_footer": "Get well soon - we're with you.",
    "session_timeout_min": "15",
    "logo_path": "",
}


class SystemActor:
    """Used by setup scripts and automatic actions."""
    user_id = None
    username = "system"
    role = "system"
    full_name = "System"


SYSTEM = SystemActor()


# ----- settings -----
def get_settings(db):
    values = dict(DEFAULT_SETTINGS)
    for row in db.fetch_all("SELECT setting_key, setting_value FROM settings"):
        values[row["setting_key"]] = row["setting_value"] or ""
    return values


def save_settings(db, actor, new_values):
    old = get_settings(db)
    changed = {k: v for k, v in new_values.items() if str(old.get(k, "")) != str(v)}
    for key, value in changed.items():
        db.execute("INSERT INTO settings (setting_key, setting_value) VALUES (%s, %s) "
                   "ON DUPLICATE KEY UPDATE setting_value = VALUES(setting_value)",
                   (key, str(value)))
    if changed:
        audit(db, actor, "UPDATE", "settings", "-", ", ".join(changed.keys()))
    return changed


def tax_percent(db):
    try:
        return float(get_settings(db)["tax_percent"])
    except ValueError:
        return 0.0


# ----- audit -----
def audit(db, actor, action, table, record_id, details=""):
    """Write to the audit_log table AND logs/audit.log."""
    username = getattr(actor, "username", "system")
    role = getattr(actor, "role", "system")
    db.execute("INSERT INTO audit_log (username, role, action, table_name, record_id, "
               "details) VALUES (%s, %s, %s, %s, %s, %s)",
               (username, role, action, table, str(record_id), details[:2000]))
    files.append_line(files.AUDIT_LOG,
                      f"{username:<12} | {role:<12} | {action:<8} | {table}:{record_id} | {details}")


def get_audit_log(db, username=None, table=None, action=None, limit=2000):
    query = "SELECT * FROM audit_log WHERE 1=1"
    params = []
    if username:
        query += " AND username = %s"
        params.append(username)
    if table:
        query += " AND table_name = %s"
        params.append(table)
    if action:
        query += " AND action = %s"
        params.append(action)
    query += f" ORDER BY log_id DESC LIMIT {int(limit)}"
    return db.fetch_all(query, tuple(params))


# ----- notifications -----
def _smtp_settings():
    cfg = read_config()
    if cfg.get("smtp_host") and cfg.get("smtp_user"):
        return cfg
    return None


def send_email(to_address, subject, body):
    """Send a real email when SMTP is set in config.txt, else log it (demo mode).
    Returns True if really sent."""
    if not to_address:
        return False
    cfg = _smtp_settings()
    if cfg:
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = cfg.get("smtp_from", cfg["smtp_user"])
            msg["To"] = to_address
            msg.set_content(body)
            with smtplib.SMTP(cfg["smtp_host"], int(cfg.get("smtp_port", 587)),
                              timeout=10) as server:
                server.starttls()
                server.login(cfg["smtp_user"], cfg.get("smtp_password", ""))
                server.send_message(msg)
            files.append_line(files.OUTBOX_LOG, f"EMAIL SENT   | to {to_address} | {subject}")
            return True
        except Exception as e:
            files.append_line(files.OUTBOX_LOG, f"EMAIL FAILED | to {to_address} | {e}")
            return False
    files.append_line(files.OUTBOX_LOG, f"EMAIL (demo) | to {to_address} | {subject} | {body}")
    return False


def send_sms(phone, text):
    """SMS needs a paid gateway, so it is always simulated into logs/outbox.log."""
    if phone:
        files.append_line(files.OUTBOX_LOG, f"SMS (demo)   | to {phone} | {text}")


def notify_user(db, user_id, title, message, channels=("In-app",), email=None, phone=None):
    if user_id:
        db.execute("INSERT INTO notifications (user_id, title, message, channels) "
                   "VALUES (%s, %s, %s, %s)", (user_id, title, message, ",".join(channels)))
    if "Email" in channels:
        send_email(email, title, message)
    if "SMS" in channels:
        send_sms(phone, f"{title}: {message}")


def notify_patient(db, patient_id, title, message, channels=("In-app", "SMS", "Email")):
    p = db.fetch_one("SELECT user_id, phone, email FROM patients WHERE patient_id = %s",
                     (patient_id,))
    if p:
        notify_user(db, p["user_id"], title, message, channels, p["email"], p["phone"])


def notify_role(db, role, title, message):
    for u in db.fetch_all("SELECT user_id FROM users WHERE role = %s AND is_active = 1",
                          (role,)):
        notify_user(db, u["user_id"], title, message)


def get_notifications(db, user_id, limit=50):
    return db.fetch_all("SELECT * FROM notifications WHERE user_id = %s "
                        f"ORDER BY notif_id DESC LIMIT {int(limit)}", (user_id,))


def unread_count(db, user_id):
    return int(db.fetch_value("SELECT COUNT(*) FROM notifications WHERE user_id = %s "
                              "AND is_read = 0", (user_id,), 0))


def mark_all_read(db, user_id):
    db.execute("UPDATE notifications SET is_read = 1 WHERE user_id = %s", (user_id,))
