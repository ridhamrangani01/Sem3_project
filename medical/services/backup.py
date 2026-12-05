"""Database backup (JSON file) and restore."""

from medical import files
from medical.exceptions import FileOperationError
from medical.services.core import audit

# Parent tables first, so restore inserts respect foreign keys.
TABLES = ("settings", "users", "role_permissions", "departments", "doctors", "doctor_leaves",
          "patients", "appointments", "vitals", "visits", "prescriptions",
          "prescription_items", "lab_tests", "lab_orders", "suppliers", "medicines",
          "purchases", "invoices", "invoice_items", "medicine_returns", "wards", "beds",
          "admissions", "notices", "notifications", "feedback", "audit_log")


def dump(db):
    return {t: db.fetch_all(f"SELECT * FROM {t}") for t in TABLES}


def create_backup(db, actor):
    name = files.write_backup(dump(db))
    audit(db, actor, "BACKUP", "database", name)
    return name


def restore(db, actor, data):
    """Replace ALL data with the backup content."""
    tables = files.load_backup(data)
    unknown = set(tables) - set(TABLES)
    if unknown:
        raise FileOperationError(f"Backup has unknown tables: {', '.join(sorted(unknown))}")
    counts = {}
    with db.transaction():
        db.execute("SET FOREIGN_KEY_CHECKS = 0")
        try:
            for t in TABLES:
                db.execute(f"DELETE FROM {t}")
            for t in TABLES:
                rows = tables.get(t, [])
                for row in rows:
                    cols = list(row.keys())
                    db.execute(f"INSERT INTO {t} ({', '.join(cols)}) VALUES "
                               f"({', '.join(['%s'] * len(cols))})",
                               tuple(row[c] for c in cols))
                counts[t] = len(rows)
        finally:
            db.execute("SET FOREIGN_KEY_CHECKS = 1")
    audit(db, actor, "RESTORE", "database", "-",
          f"{sum(counts.values())} rows in {len(counts)} tables")
    return counts
