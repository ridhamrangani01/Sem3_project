# Nidaan — Hospital Management System

![Nidaan](assets/logo_wide.png)

**Nidaan (निदान)** · _Care that feels like family_

SEM III project for **Fundamentals of Computer Science using Python - I** (LJU).
A complete hospital system with **5 separate roles**, built with Python, Streamlit, MySQL
(XAMPP), NumPy, Matplotlib, fpdf2 (PDF) and openpyxl (Excel).

## How to run
1. Start **MySQL** in XAMPP.
2. First time only — install libraries and create the database:
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install mysql-connector-python streamlit numpy matplotlib fpdf2 openpyxl
   .venv/bin/python setup_db.py --reset --demo
   ```
3. Start the app and open http://localhost:8501
   ```bash
   .venv/bin/streamlit run app.py
   ```

### Demo logins
| Role | Login | Password |
|---|---|---|
| Super Admin | `admin` | `Admin@123` |
| Doctor | `dr.mehta` (also `dr.patel`, `dr.desai`, `dr.shah`, `dr.joshi`, `dr.trivedi`) | `Doctor@123` |
| Receptionist | `reception` | `Reception@123` |
| Pharmacist | `pharmacist` | `Pharma@123` |
| Patient | `patient` or `patient@demo.example` | `Patient@123` |

All demo names, phones and emails are fake. `setup_db.py --reset --demo` rebuilds everything.

## Features by role

### 1. Super Admin
- Dashboard with charts: patients, doctors, today's appointments, revenue, low stock, departments
- User management: add staff, edit, block/unblock, reset password (temporary password, must change at login)
- Roles & permissions: tick which screens each role can open
- Departments, doctors & schedules (working days, timing, slot length, fee), lab test catalogue, wards & beds
- Reports: daily / monthly / yearly revenue, appointments per doctor, medicine sales, doctor ratings — export to **PDF** and **Excel**
- Audit log: who changed which record and when (database table + `logs/audit.log`)
- Hospital settings: name, logo, address, tax %, invoice prefix and footer, auto-logout time
- Notices for staff / patients, database backup & restore

### 2. Doctor
- Personal dashboard with today's queue and "Call next patient"
- Consultation: patient history (visits, prescriptions, vitals, lab reports), diagnosis, notes,
  digital prescription picked from pharmacy stock (dosage 1-0-1, days, instructions),
  lab test orders, follow-up with automatic booking
- Prescription PDF with hospital letterhead and the doctor's signature
- Lab results, availability & leave (leave blocks booking slots)

### 3. Receptionist
- Register patients with auto ID `PAT-2026-0001`, search, edit, create online login
- Book / reschedule / cancel with a doctor-wise slot view
- Queue & tokens: check-in → waiting → with doctor → done (or no-show)
- Vitals (BP, sugar, weight, temperature, pulse) before consultation
- Billing: consultation + lab charges + other charges, discount, tax, Cash / UPI / Card / Pending, invoice PDF
- Lab results upload, admissions (IPD: bed allotment, discharge with automatic bill), reminders

### 4. Pharmacist
- Inventory by batch (batch no., expiry, quantity, price, reorder level)
- Dispense by Patient ID with first-expiry-first-out stock deduction; partial dispensing
- Counter sale, returns with refund, suppliers & purchase entries
- Low-stock and 30-day expiry alerts, stock reports (sales, returns, expired) — PDF / Excel

### 5. Patient
- Self-registration with **email OTP**, login with email / username / Patient ID
- Book online: department → doctor → free slot; reschedule or cancel
- Visits, prescriptions, lab reports and invoices — all downloadable as PDF
- Profile: blood group, allergies, emergency contact
- Notifications, doctor ratings, **online payment (demo gateway)**
- Symptom checker chatbot → suggests a department (and warns about emergencies)

### Common
- Password hashing (PBKDF2-SHA256 + salt), auto-logout after inactivity, login lock after 5 wrong tries
- Role-based menus, search + filters + pagination on tables, dark mode toggle, works on mobile browsers

### Brand (logo and name)
- The logo files in `assets/` are cut out of the brand board PNGs in the project folder
  (`Primary logo — Namaste Heart.png`, `Brand in use.png`) by `medical/branding.py`
  using **Pillow + NumPy** (the paper background is made transparent with array maths).
  To rebuild them, run `.venv/bin/python -m medical.branding`.
- Only Python and Streamlit are used for this (no HTML or CSS):
  - the app icon in the browser tab comes from `page_icon`
  - the logo at the top of the sidebar comes from `st.logo`
  - the full logo on the login page comes from `st.image`
  - the brand colours come from `.streamlit/config.toml` and Streamlit theme options
- Brand colours:

  | Name | Hex |
  |---|---|
  | Kumkum | `#7A1F3D` |
  | Saffron | `#E8772E` |
  | Marigold | `#F5B323` |
  | Temple Gold | `#C9A15A` |
  | Ivory | `#FBF6EE` |

  Charts use the same colours.
- PDFs (prescription, invoice, reports) carry the Nidaan mark, name and tagline.
- Admin → Hospital Settings can change the name and tagline, or upload a different logo.

### Demo-mode features
These need paid accounts, so they run in demo mode:
- **SMS** is written to `logs/outbox.log`.
- **Email** is written there too, unless SMTP is set in `config.txt`; then it is really sent.
- **Online payment** uses a demo gateway (like Razorpay test mode). It creates a transaction reference and marks the bill paid.

## Project structure
```
app.py                    Login, registration, menus, session timeout, dark mode
assets/                   Logo files made by medical/branding.py
.streamlit/config.toml    Brand colours (light theme)
setup_db.py               Creates tables, admin, permissions, demo data
config.txt                Database (and optional email) settings
sql/create_tables.sql     25 tables
medical/                  Core package
├── models.py             Classes: Person → Patient, Person → Staff → Doctor, User,
│                         MedicalItem → Medicine, PrescriptionItem, Invoice
├── db.py                 MySQL connection + transactions
├── security.py           Password hashing, OTP, session timeout
├── validators.py         Input checks
├── exceptions.py         Custom exceptions
├── files.py              Uploads, logs, backups (file handling + os module)
├── pdfs.py, exports.py   PDF and Excel output
├── charts.py             Matplotlib charts (light/dark)
├── branding.py           Name, tagline, colours; cuts logo files out of the brand PNGs
├── utils.py              Constants and helpers
└── services/             Business logic: auth, core (settings, audit, notifications),
                          hospital, patients, appointments, clinical, billing,
                          pharmacy, ipd, communication, reports, backup, chatbot
ui/                       Screens: common, admin, doctor, reception, pharmacy, patient
notebooks/analysis.ipynb  Jupyter notebook with NumPy analysis
```

## Syllabus coverage
| Unit | Where it is used |
|---|---|
| 1 Data types, operators, input/output, `math` | `utils.py` (`stay_days` uses `math.ceil`), validators, forms |
| 2 if / elif / loops / break / continue | slot generation, allocation loops, validators |
| 3 Functions, default / keyword / `*args` / `**kwargs`, nested functions | `services/*`, `hospital.update_doctor(**fields)` |
| 4 Strings, tuples, `translate`, `sorted` / `min` / `max` | `validators.py`, `chatbot.py`, constants in `utils.py` |
| 5 Lists, dicts, sets, comprehensions, lambda | everywhere; `chatbot.py` uses sets; filters use lambda |
| 6 Files: `w` / `r` / `a`, `seek` / `tell` | `files.py` (audit log viewer, outbox, uploads, backups) |
| 7 Modules / packages, `os`, `datetime`, Git | `medical/` package, `files.py`, dates everywhere |
| 8 Classes, constructors, destructor, encapsulation, exceptions | `models.py`, `db.py` (`__del__`), `exceptions.py` |
| 9 Inheritance, MRO, abstract classes, overloading, NumPy | `models.py`, `services/reports.py` (2D arrays, `convolve`) |
| 10 Matplotlib + Streamlit | `charts.py`, `ui/*`, `app.py` |
