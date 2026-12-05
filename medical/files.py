"""
File handling  (Unit 6)  +  os module  (Unit 7)

open() modes used:  "w" (write), "r" (read), "a" (append)
Methods used:       write(), writelines(), read(), readline(), readlines(),
                    seek(), tell(), close()
os functions used:  getcwd(), chdir(), mkdir(), listdir(), remove(), rmdir()
"""

import os
from datetime import datetime

from medical.exceptions import FileOperationError
from medical.utils import BASE_DIR, now_str, today_str

FOLDERS = ("prescriptions", "bills", "backup", "reports", "logs", "data/import")
LOG_FILE = os.path.join(BASE_DIR, "logs", "activity.log")
LINES_PER_PAGE = 25


def path_of(*parts):
    return os.path.join(BASE_DIR, *parts)


# ---------------------------------------------------------------------
#  Folders  (os.mkdir, os.getcwd, os.listdir, os.rmdir)
# ---------------------------------------------------------------------
def create_folders():
    """Create all needed folders when the app starts."""
    for folder in FOLDERS:
        full = path_of(folder)
        if not os.path.exists(full):
            parent = os.path.dirname(full)
            if not os.path.exists(parent):
                os.mkdir(parent)
            os.mkdir(full)


def app_folder():
    return os.getcwd()


def list_files(folder, starts_with=""):
    """All files in a folder (newest name last)."""
    full = path_of(folder)
    if not os.path.exists(full):
        return []
    names = [f for f in os.listdir(full) if f.startswith(starts_with)]
    return sorted(names)


def delete_file(folder, filename):
    full = path_of(folder, filename)
    if not os.path.exists(full):
        raise FileOperationError(f"File not found: {filename}")
    os.remove(full)


def remove_empty_folder(folder):
    full = path_of(folder)
    if os.listdir(full):
        raise FileOperationError(f"'{folder}' is not empty.")
    os.rmdir(full)


# ---------------------------------------------------------------------
#  Activity log  ("a" append mode, readlines, seek/tell)
# ---------------------------------------------------------------------
def log_action(user, action):
    with open(LOG_FILE, "a") as f:
        f.write(f"{now_str()} | {user:<12} | {action}\n")


def last_log_lines(n=20):
    if not os.path.exists(LOG_FILE):
        return []
    with open(LOG_FILE, "r") as f:
        lines = f.readlines()
    return list(reversed(lines[-n:]))          # newest first


def read_log_page(position=0, lines_per_page=LINES_PER_PAGE):
    """
    Read 25 lines starting at byte `position`.
    Returns (lines, next_position).  next_position is None at end of file.
    Like a 'pager' (practical 30).
    """
    if not os.path.exists(LOG_FILE) or position is None:
        return [], None
    lines = []
    with open(LOG_FILE, "r") as f:
        f.seek(position)                       # jump to saved position
        for _ in range(lines_per_page):
            line = f.readline()
            if line == "":                      # end of file
                return lines, None
            lines.append(line)
        next_position = f.tell()               # remember where we stopped
        if f.readline() == "":
            next_position = None
    return lines, next_position


# ---------------------------------------------------------------------
#  Prescriptions and bills  ("w" mode, writelines, read)
# ---------------------------------------------------------------------
def save_prescription(prescription):
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    filename = f"{prescription.patient.patient_id}_{stamp}.txt"
    full = path_of("prescriptions", filename)
    with open(full, "w") as f:
        f.writelines(prescription.to_lines())
    return os.path.join("prescriptions", filename)


def save_bill(bill, bill_id, hospital_name):
    filename = f"BILL{bill_id}_{bill.patient.patient_id}_{today_str()}.txt"
    full = path_of("bills", filename)
    with open(full, "w") as f:
        f.writelines(bill.to_lines(hospital_name))
    return os.path.join("bills", filename)


def read_text_file(relative_path):
    full = path_of(relative_path)
    try:
        f = open(full, "r")
        content = f.read()
    except FileNotFoundError:
        raise FileOperationError(f"File not found: {relative_path}")
    else:
        f.close()                              # closing a file explicitly (6.3)
    return content


# ---------------------------------------------------------------------
#  Backup and import  (os.chdir, readline)
# ---------------------------------------------------------------------
def export_backup(tables):
    """
    tables = {"patients": [row_dict, ...], "doctors": [...]}
    Writes one .txt file per table into backup/<date-time>/.
    """
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    old_folder = os.getcwd()
    backup_folder = path_of("backup", stamp)
    os.mkdir(backup_folder)
    try:
        os.chdir(backup_folder)                # go into the backup folder
        for table, rows in tables.items():
            with open(f"{table}.txt", "w") as f:
                if rows:
                    columns = list(rows[0].keys())
                    f.write(",".join(columns) + "\n")
                    f.writelines(
                        ",".join(str(row[c]) for c in columns) + "\n" for row in rows
                    )
    finally:
        os.chdir(old_folder)                   # always come back
    return stamp


def list_backups():
    return list(reversed(list_files("backup")))


def delete_backup(stamp):
    folder = path_of("backup", stamp)
    for name in os.listdir(folder):
        os.remove(os.path.join(folder, name))
    os.rmdir(folder)


def read_import_file(file_text):
    """
    Read patients from text. Each line: name,age,gender,phone,blood_group,address
    Returns (good_rows, bad_lines).
    """
    temp = path_of("data", "import", "last_import.txt")
    with open(temp, "w") as f:
        f.write(file_text)

    good, bad = [], []
    with open(temp, "r") as f:
        line_no = 0
        line = f.readline()
        while line != "":                       # read one line at a time
            line_no += 1
            line = line.strip()
            if line and not line.startswith("#"):
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 5:
                    good.append(parts)
                else:
                    bad.append(f"Line {line_no}: {line}")
            line = f.readline()
    return good, bad


def save_report(month_name, lines):
    filename = f"report_{month_name}.txt"
    with open(path_of("reports", filename), "w") as f:
        f.writelines(lines)
    return os.path.join("reports", filename)
