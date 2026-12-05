# 🏥 Medical Management System

SEM III project for **Fundamentals of Computer Science using Python - I** (LJU).
A hospital app built with **Python, Streamlit, NumPy, Matplotlib and MySQL (XAMPP)**.

## Features
| Screen | What it does |
|---|---|
| 🔐 Login | Admin / doctor / receptionist roles, 3 attempts limit |
| 🏠 Dashboard | Totals + 4 charts + today's appointments |
| 🧑 Patients | Add, search, update, delete, import from `.txt` |
| 👨‍⚕️ Doctors | Add, filter by specialization, weekly schedule heatmap |
| 📅 Appointments | Book free slots, mark completed / cancelled |
| 💊 Pharmacy | Stock, low-stock and expiry alerts, restock |
| 📝 Prescriptions | Write and save as `.txt`, view and download old ones |
| 💰 Billing | Doctor fee + medicines + room, senior discount, `.txt` bill |
| 📊 Reports | Pie, histogram, scatter, line, area, bar charts, monthly report file |
| ⚙️ Settings | Backup to files, activity log viewer, users, MRO |

## How to run
1. Start **MySQL** in XAMPP.
2. Install libraries (first time only):
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install mysql-connector-python streamlit numpy matplotlib
   ```
3. Create tables, logins and demo data (first time only):
   ```bash
   .venv/bin/python setup_db.py
   ```
4. Start the app:
   ```bash
   .venv/bin/streamlit run app.py
   ```
5. Log in: `admin / admin123`, `reception / rec123`, `drmehta / doc123`

Database settings are in `config.txt`. All demo data is fake.

## Project structure
```
app.py                  Streamlit UI (all screens)
setup_db.py             Creates tables, users, demo data
config.txt              Database settings
medical/                Python package
├── models.py           Classes: Person, Patient, Staff, Doctor, User,
│                       MedicalItem, Medicine, Appointment, Prescription, Bill
├── services.py         All actions (add patient, book, bill ...)
├── db.py               MySQL connection class
├── files.py            File handling + os module
├── analytics.py        NumPy
├── charts.py           Matplotlib
├── validators.py       String checks
├── exceptions.py       Custom exceptions
└── utils.py            Constants, helpers, datetime
sql/create_tables.sql   Database tables
notebooks/analysis.ipynb Jupyter notebook
data/sample_patients.txt Example import file
```

## Syllabus coverage
| Unit | Where |
|---|---|
| 1 Basics, operators, `ord/chr`, `math` | `utils.py` |
| 2 if / loops / break / continue / pass | `utils.py`, `services.py` (`first_free_slot` for-else), `validators.py` |
| 3 Functions, args, `*args`, `**kwargs`, global, nested | `services.py` (`update_patient`), `models.py` (`Bill.calculate`) |
| 4 Strings, tuples, `translate`, `sorted/min/max` | `validators.py`, `utils.py`, `models.py` |
| 5 Lists, dicts, sets, comprehensions, lambda/map/filter/reduce | `services.py`, `app.py` |
| 6 Files: `w/r/a`, `read/readline/readlines`, `seek/tell`, `writelines` | `files.py` |
| 7 Git, package, `import` vs `from`, `os`, `datetime` | `medical/`, `files.py` |
| 8 Classes, constructor, destructor, encapsulation, exceptions | `models.py`, `db.py`, `exceptions.py` |
| 9 Inheritance, MRO, abstract class, overloading, NumPy | `models.py`, `analytics.py` |
| 10 Matplotlib + Streamlit | `charts.py`, `app.py` |
