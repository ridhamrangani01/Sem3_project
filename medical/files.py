"""
File handling: folders, uploaded files, text logs (audit + outbox),
paged log reading (seek/tell) and JSON database backups.
"""

import json
import os
from datetime import date, datetime
from decimal import Decimal

from medical.exceptions import FileOperationError
from medical.utils import BASE_DIR, now_str

FOLDERS = ("uploads", "uploads/lab_results", "uploads/signatures", "uploads/branding",
           "backup", "logs")
AUDIT_LOG = os.path.join(BASE_DIR, "logs", "audit.log")
OUTBOX_LOG = os.path.join(BASE_DIR, "logs", "outbox.log")
ALLOWED_UPLOADS = (".pdf", ".png", ".jpg", ".jpeg", ".txt")


def path_of(*parts):
    return os.path.join(BASE_DIR, *parts)


def create_folders():
    for folder in FOLDERS:
        full = path_of(folder)
        if not os.path.isdir(full):
            os.makedirs(full)


# ----- uploads -----
def save_upload(folder, filename, data):
    """Save uploaded bytes. Returns the path relative to the project folder."""
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_UPLOADS:
        raise FileOperationError(f"File type {ext} not allowed. "
                                 f"Allowed: {', '.join(ALLOWED_UPLOADS)}")
    safe = "".join(c for c in os.path.splitext(filename)[0] if c.isalnum() or c in "-_")
    name = f"{datetime.now():%Y%m%d_%H%M%S}_{safe[:40] or 'file'}{ext}"
    with open(path_of(folder, name), "wb") as f:
        f.write(data)
    return os.path.join(folder, name)


def read_bytes(relative_path):
    full = path_of(relative_path)
    if not relative_path or not os.path.isfile(full):
        raise FileOperationError(f"File not found: {relative_path}")
    with open(full, "rb") as f:
        return f.read()


def exists(relative_path):
    return bool(relative_path) and os.path.isfile(path_of(relative_path))


# ----- text logs -----
def append_line(log_file, line):
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(f"{now_str()} | {line}\n")


def read_log_page(log_file, position=0, lines_per_page=25):
    """Return (lines, next_position). next_position is None at the end."""
    if position is None or not os.path.exists(log_file):
        return [], None
    lines = []
    with open(log_file, "r", encoding="utf-8") as f:
        f.seek(position)
        for _ in range(lines_per_page):
            line = f.readline()
            if line == "":
                return lines, None
            lines.append(line)
        next_position = f.tell()
        if f.readline() == "":
            next_position = None
    return lines, next_position


# ----- backups (JSON) -----
def _json_default(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return str(value)


def write_backup(tables):
    name = f"backup_{datetime.now():%Y-%m-%d_%H%M%S}.json"
    with open(path_of("backup", name), "w", encoding="utf-8") as f:
        json.dump({"created_at": now_str(), "tables": tables}, f,
                  default=_json_default, indent=1)
    return name


def backup_to_bytes(tables):
    return json.dumps({"created_at": now_str(), "tables": tables},
                      default=_json_default, indent=1).encode("utf-8")


def list_backups():
    folder = path_of("backup")
    if not os.path.isdir(folder):
        return []
    return sorted((f for f in os.listdir(folder) if f.endswith(".json")), reverse=True)


def load_backup(data):
    try:
        content = json.loads(data)
        tables = content["tables"]
        if not isinstance(tables, dict):
            raise ValueError
        return tables
    except (ValueError, KeyError, TypeError):
        raise FileOperationError("This is not a valid backup file.")


def delete_backup(name):
    full = path_of("backup", os.path.basename(name))
    if not os.path.isfile(full):
        raise FileOperationError(f"Backup not found: {name}")
    os.remove(full)
