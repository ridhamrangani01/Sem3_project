"""
Database setup.

    .venv/bin/python setup_db.py                 # asks questions
    .venv/bin/python setup_db.py --reset --demo  # no questions: wipe + demo data

--reset  deletes ALL tables in the database and creates them again
--demo   fills the database with FAKE demo data (names, phones, emails are made up)
"""

import os
import random
import sys
from datetime import datetime, timedelta

import mysql.connector

from medical import files, security
from medical.db import Database
from medical.services import auth
from medical.services.core import DEFAULT_SETTINGS
from medical.utils import BASE_DIR, BLOOD_GROUPS, doses_per_day, make_slots, read_config, today

DEMO_PASSWORDS = {
    "admin": "Admin@123", "doctor": "Doctor@123", "receptionist": "Reception@123",
    "pharmacist": "Pharma@123", "patient": "Patient@123",
}


def connect_server(settings):
    return mysql.connector.connect(host=settings["host"], port=settings["port"],
                                   user=settings["user"], password=settings["password"])


def drop_all_tables(settings):
    conn = connect_server(settings)
    cur = conn.cursor()
    cur.execute(f"CREATE DATABASE IF NOT EXISTS {settings['database']}")
    cur.execute(f"USE {settings['database']}")
    cur.execute("SET FOREIGN_KEY_CHECKS = 0")
    cur.execute("SHOW TABLES")
    tables = [r[0] for r in cur.fetchall()]
    for t in tables:
        cur.execute(f"DROP TABLE IF EXISTS `{t}`")
    cur.execute("SET FOREIGN_KEY_CHECKS = 1")
    conn.commit()
    cur.close()
    conn.close()
    print(f"✔ Removed {len(tables)} old tables")


def create_tables(settings):
    conn = connect_server(settings)
    cur = conn.cursor()
    with open(os.path.join(BASE_DIR, "sql", "create_tables.sql"), encoding="utf-8") as f:
        sql = f.read()
    for statement in sql.split(";"):
        lines = [l for l in statement.splitlines() if not l.strip().startswith("--")]
        statement = "\n".join(lines).strip()
        if statement:
            cur.execute(statement)
    conn.commit()
    cur.close()
    conn.close()
    print("✔ Tables ready")


def base_data(db):
    for key, value in DEFAULT_SETTINGS.items():
        db.execute("INSERT IGNORE INTO settings (setting_key, setting_value) VALUES (%s, %s)",
                   (key, value))
    auth.seed_default_permissions(db)
    if not db.fetch_one("SELECT user_id FROM users WHERE role = 'admin'"):
        db.execute("INSERT INTO users (username, password_hash, role, full_name, email, phone) "
                   "VALUES ('admin', %s, 'admin', 'Hospital Admin', 'admin@nidaan.example', "
                   "'9800000001')", (security.hash_password(DEMO_PASSWORDS["admin"]),))
    print("✔ Settings, permissions and admin account ready")


# =====================================================================
#  DEMO DATA (all fake)
# =====================================================================
FIRST = ("Aarav", "Vivaan", "Diya", "Isha", "Kabir", "Meera", "Rohan", "Saanvi", "Arjun",
         "Ananya", "Dev", "Kavya", "Yash", "Riya", "Neel", "Priya", "Harsh", "Tanvi", "Om",
         "Nisha", "Jay", "Pooja", "Karan", "Sneha", "Manav", "Hetal", "Ravi", "Komal")
LAST = ("Shah", "Patel", "Mehta", "Desai", "Joshi", "Trivedi", "Parikh", "Rana", "Modi",
        "Bhatt", "Vyas", "Pandya")
DEPARTMENTS = (("General Medicine", "Fever, infections, diabetes, general check-ups"),
               ("Cardiology", "Heart and blood pressure"),
               ("Orthopedics", "Bones, joints and spine"),
               ("ENT", "Ear, nose and throat"),
               ("Dermatology", "Skin, hair and nails"),
               ("Pediatrics", "Children's health"),
               ("Neurology", "Brain and nerves"))
DOCTORS = (  # username, name, dept, qualification, fee, days, start, end, slot
    ("dr.mehta", "Rajesh Mehta", "General Medicine", "MBBS, MD", 400,
     "Mon,Tue,Wed,Thu,Fri,Sat", "09:00", "13:00", 15),
    ("dr.patel", "Sneha Patel", "Cardiology", "MBBS, DM Cardiology", 900,
     "Mon,Wed,Fri", "10:00", "14:00", 20),
    ("dr.desai", "Amit Desai", "Orthopedics", "MBBS, MS Ortho", 700,
     "Tue,Thu,Sat", "11:00", "15:00", 20),
    ("dr.shah", "Pooja Shah", "Pediatrics", "MBBS, DCH", 500,
     "Mon,Tue,Wed,Thu,Fri", "09:30", "12:30", 15),
    ("dr.joshi", "Karan Joshi", "Dermatology", "MBBS, MD Derm", 600,
     "Wed,Thu,Fri,Sat", "15:00", "19:00", 20),
    ("dr.trivedi", "Hetal Trivedi", "ENT", "MBBS, MS ENT", 550,
     "Mon,Tue,Thu,Fri", "16:00", "19:00", 15),
)
DIAGNOSES = {
    "General Medicine": ("Viral fever", "Type 2 diabetes - review", "Acute gastritis",
                         "Upper respiratory infection", "Vitamin D deficiency"),
    "Cardiology": ("Hypertension", "Stable angina - review", "Palpitations, ECG normal"),
    "Orthopedics": ("Lower back pain", "Knee osteoarthritis", "Ankle sprain"),
    "Pediatrics": ("Common cold", "Mild dehydration", "Routine growth check"),
    "Dermatology": ("Acne vulgaris", "Fungal skin infection", "Allergic dermatitis"),
    "ENT": ("Tonsillitis", "Allergic rhinitis", "Ear wax impaction"),
}
MEDICINES = (  # name, category, price, reorder
    ("Paracetamol 500mg", "Tablet", 2.0, 100), ("Amoxicillin 500mg", "Capsule", 9.0, 60),
    ("Cetirizine 10mg", "Tablet", 3.0, 60), ("Pantoprazole 40mg", "Tablet", 6.5, 60),
    ("Metformin 500mg", "Tablet", 3.5, 80), ("Amlodipine 5mg", "Tablet", 4.0, 60),
    ("Ibuprofen 400mg", "Tablet", 3.0, 60), ("Azithromycin 500mg", "Tablet", 24.0, 40),
    ("Cough Syrup 100ml", "Syrup", 95.0, 20), ("ORS Sachet", "Other", 20.0, 40),
    ("Vitamin D3 60K", "Capsule", 35.0, 30), ("Clotrimazole Cream", "Ointment", 85.0, 15),
    ("Diclofenac Gel", "Ointment", 110.0, 15), ("Saline Nasal Drops", "Drops", 60.0, 15),
    ("Salbutamol Inhaler", "Inhaler", 180.0, 10),
)
LAB_TESTS = (("Complete Blood Count (CBC)", 350), ("Blood Sugar (Fasting)", 150),
             ("HbA1c", 500), ("Lipid Profile", 650), ("Thyroid Profile (T3 T4 TSH)", 550),
             ("ECG", 400), ("Chest X-Ray", 600), ("Urine Routine", 200),
             ("Vitamin D", 1200))


def demo_data(db):
    rnd = random.Random(2026)
    now = datetime.now()
    pw = {r: security.hash_password(p) for r, p in DEMO_PASSWORDS.items()}

    # settings + staff
    db.execute("UPDATE settings SET setting_value = '5' WHERE setting_key = 'tax_percent'")
    for username, name, role, email, phone in (
            ("reception", "Komal Vyas", "receptionist", "reception@nidaan.example", "9800000002"),
            ("reception2", "Ravi Pandya", "receptionist", "reception2@nidaan.example", "9800000003"),
            ("pharmacist", "Manav Rana", "pharmacist", "pharmacy@nidaan.example", "9800000004")):
        db.execute("INSERT INTO users (username, password_hash, role, full_name, email, phone) "
                   "VALUES (%s,%s,%s,%s,%s,%s)", (username, pw[role], role, name, email, phone))

    dept_ids = {}
    for name, desc in DEPARTMENTS:
        dept_ids[name] = db.execute("INSERT INTO departments (name, description) VALUES (%s,%s)",
                                    (name, desc))

    doctors = []
    for i, (username, name, dept, qual, fee, days, start, end, slot) in enumerate(DOCTORS, 1):
        uid = db.execute("INSERT INTO users (username, password_hash, role, full_name, email, "
                         "phone) VALUES (%s,%s,'doctor',%s,%s,%s)",
                         (username, pw["doctor"], f"Dr. {name}", f"{username}@nidaan.example",
                          f"98100000{i:02d}"))
        did = f"DOC-{i:03d}"
        db.execute("INSERT INTO doctors (doctor_id, user_id, name, dept_id, qualification, fee, "
                   "phone, email, working_days, start_time, end_time, slot_minutes) VALUES "
                   "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                   (did, uid, name, dept_ids[dept], qual, fee, f"98100000{i:02d}",
                    f"{username}@nidaan.example", days, start, end, slot))
        doctors.append({"id": did, "user_id": uid, "name": name, "dept": dept, "fee": fee,
                        "days": days.split(","), "slots": make_slots(start, end, slot)})
    db.execute("INSERT INTO doctor_leaves (doctor_id, leave_date, reason) VALUES (%s,%s,%s)",
               ("DOC-003", today() + timedelta(days=9), "Conference"))

    test_ids = [db.execute("INSERT INTO lab_tests (name, price) VALUES (%s,%s)", t)
                for t in LAB_TESTS]

    for name, wtype, charge, beds in (("General Ward", "General", 1200, 10),
                                      ("Semi Private", "Semi-Private", 2800, 6),
                                      ("ICU", "ICU", 7500, 4)):
        wid = db.execute("INSERT INTO wards (name, ward_type, charge_per_day) VALUES (%s,%s,%s)",
                         (name, wtype, charge))
        for b in range(1, beds + 1):
            db.execute("INSERT INTO beds (ward_id, bed_no) VALUES (%s,%s)",
                       (wid, f"{name[0]}-{b:02d}"))

    # suppliers + medicines (some low, some expiring, one expired)
    sup_ids = [db.execute("INSERT INTO suppliers (name, phone, email, address) VALUES "
                          "(%s,%s,%s,%s)", s) for s in (
        ("Gujarat Pharma Distributors", "9825000001", "orders@gujpharma.example", "Ahmedabad"),
        ("MediSupply Co.", "9825000002", "sales@medisupply.example", "Vadodara"),
        ("HealthLine Traders", "9825000003", "", "Surat"))]
    med_batches = {}
    for i, (name, cat, price, reorder) in enumerate(MEDICINES):
        batches = [(f"B{24 + i:02d}A", today() + timedelta(days=rnd.choice((120, 240, 400))),
                    rnd.randint(150, 500))]
        if i % 4 == 0:
            batches.append((f"B{24 + i:02d}B", today() + timedelta(days=rnd.choice((12, 25))),
                            rnd.randint(20, 60)))
        if i in (5, 11):
            batches = [(f"B{24 + i:02d}C", today() + timedelta(days=200), rnd.randint(4, 9))]
        if i == 13:
            batches.append(("B37X", today() - timedelta(days=15), 12))
        med_batches[name] = []
        for batch, exp, qty in batches:
            sup = rnd.choice(sup_ids)
            mid = db.execute("INSERT INTO medicines (name, category, batch_no, expiry_date, "
                             "quantity, price, reorder_level, supplier_id) VALUES "
                             "(%s,%s,%s,%s,%s,%s,%s,%s)",
                             (name, cat, batch, exp, qty, price, reorder, sup))
            db.execute("INSERT INTO purchases (supplier_id, med_id, quantity, cost_price, "
                       "invoice_no, purchase_date, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                       (sup, mid, qty, round(price * 0.7, 2), f"SUP-{rnd.randint(1000, 9999)}",
                        today() - timedelta(days=rnd.randint(5, 60)), "pharmacist"))
            med_batches[name].append((mid, price))

    # patients (first one has an online account = demo patient)
    patients = []
    year_count = {}
    for i in range(70):
        created = now - timedelta(days=rnd.randint(0, 360), hours=rnd.randint(0, 8))
        if i == 0:
            created = now - timedelta(days=200)
        year_count[created.year] = year_count.get(created.year, 0) + 1
        pid_temp = (created, i)
        patients.append(pid_temp)
    patients.sort()
    rows, counters = [], {}
    for created, i in patients:
        counters[created.year] = counters.get(created.year, 0) + 1
        pid = f"PAT-{created.year}-{counters[created.year]:04d}"
        name = f"{rnd.choice(FIRST)} {rnd.choice(LAST)}"
        dob = today() - timedelta(days=rnd.randint(2, 82) * 365 + rnd.randint(0, 364))
        rows.append({"id": pid, "name": name, "created": created, "dob": dob,
                     "phone": f"9{rnd.randint(100000000, 999999999)}"})
    demo = rows[len(rows) // 3]
    demo["name"] = "Rahul Sharma"
    for r in rows:
        uid = None
        email = f"{r['name'].split()[0].lower()}.{r['id'][-4:]}@mail.example"
        if r is demo:
            email = "patient@demo.example"
            uid = db.execute("INSERT INTO users (username, password_hash, role, full_name, email, "
                             "phone) VALUES ('patient', %s, 'patient', %s, %s, %s)",
                             (pw["patient"], r["name"], email, r["phone"]))
        db.execute("INSERT INTO patients (patient_id, user_id, name, dob, gender, phone, email, "
                   "blood_group, allergies, emergency_name, emergency_phone, address, created_at) "
                   "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                   (r["id"], uid, r["name"], r["dob"], rnd.choice(("Male", "Female")),
                    r["phone"], email, rnd.choice(BLOOD_GROUPS),
                    rnd.choice(("", "", "", "Penicillin", "Sulfa drugs", "Dust")),
                    f"{rnd.choice(FIRST)} {r['name'].split()[1]}",
                    f"9{rnd.randint(100000000, 999999999)}", "Ahmedabad, Gujarat", r["created"]))

    # past appointments with visits, prescriptions, labs, invoices
    inv_no = {}

    def invoice(patient_id, kind, items, when, mode="Cash", presc_id=None):
        y = when.year
        inv_no[y] = inv_no.get(y, 0) + 1
        sub = round(sum(q * p for _, q, p, _ in items), 2)
        tax = round(sub * 0.05, 2)
        status = "Pending" if mode == "Pending" else "Paid"
        iid = db.execute("INSERT INTO invoices (invoice_no, patient_id, invoice_type, presc_id, "
                         "subtotal, discount, tax_percent, tax_amount, total, payment_mode, "
                         "payment_status, created_by, created_at) VALUES "
                         "(%s,%s,%s,%s,%s,0,5,%s,%s,%s,%s,%s,%s)",
                         (f"INV-{y}-{inv_no[y]:05d}", patient_id, kind, presc_id, sub, tax,
                          round(sub + tax, 2), mode, status, "reception", when))
        for desc, q, p, mid in items:
            db.execute("INSERT INTO invoice_items (invoice_id, description, med_id, quantity, "
                       "unit_price, amount) VALUES (%s,%s,%s,%s,%s,%s)",
                       (iid, desc, mid, q, p, round(q * p, 2)))
        return iid

    med_names = list(med_batches.keys())
    appt_count = 0
    for back in range(120, 0, -1):
        day = today() - timedelta(days=back)
        for doc in doctors:
            if day.strftime("%a") not in doc["days"]:
                continue
            for slot in rnd.sample(doc["slots"], min(len(doc["slots"]), rnd.randint(1, 4))):
                pat = demo if (doc["id"] == "DOC-001" and back in (95, 40, 12)) else rnd.choice(rows)
                if pat["created"].date() > day:
                    continue
                status = rnd.choices(("Completed", "Cancelled", "No Show"), (88, 8, 4))[0]
                when = datetime.combine(day, datetime.min.time()) + timedelta(
                    hours=int(slot[:2]), minutes=int(slot[3:]))
                aid = db.execute("INSERT INTO appointments (patient_id, doctor_id, appt_date, "
                                 "time_slot, status, booked_by, created_at) VALUES "
                                 "(%s,%s,%s,%s,%s,'reception',%s)",
                                 (pat["id"], doc["id"], day, slot, status,
                                  when - timedelta(days=2)))
                appt_count += 1
                if status != "Completed":
                    continue
                iid = invoice(pat["id"], "Consultation",
                              [(f"Consultation - Dr. {doc['name']}", 1, doc["fee"], None)], when,
                              rnd.choice(("Cash", "UPI", "Card", "UPI")))
                db.execute("UPDATE appointments SET invoice_id=%s, token_no=%s WHERE appt_id=%s",
                           (iid, rnd.randint(1, 8), aid))
                db.execute("INSERT INTO vitals (patient_id, appt_id, bp, sugar, weight, "
                           "temperature, pulse, recorded_by, recorded_at) VALUES "
                           "(%s,%s,%s,%s,%s,%s,%s,'reception',%s)",
                           (pat["id"], aid, f"{rnd.randint(108, 150)}/{rnd.randint(70, 95)}",
                            rnd.randint(85, 190), rnd.randint(12, 95), round(rnd.uniform(97.5, 101.5), 1),
                            rnd.randint(64, 105), when))
                diag = rnd.choice(DIAGNOSES.get(doc["dept"], ("General check-up",)))
                vid = db.execute("INSERT INTO visits (appt_id, patient_id, doctor_id, diagnosis, "
                                 "notes, created_at) VALUES (%s,%s,%s,%s,%s,%s)",
                                 (aid, pat["id"], doc["id"], diag,
                                  "Advised rest and plenty of fluids.", when))
                if rnd.random() < 0.8:
                    chosen = rnd.sample(med_names, rnd.randint(1, 3))
                    pres = db.execute("INSERT INTO prescriptions (visit_id, patient_id, doctor_id, "
                                      "instructions, status, created_at) VALUES "
                                      "(%s,%s,%s,%s,'Dispensed',%s)",
                                      (vid, pat["id"], doc["id"], "Take medicines after food.", when))
                    items = []
                    for m in chosen:
                        dosage = rnd.choice(("1-0-1", "1-1-1", "0-0-1", "1-0-0"))
                        days = rnd.choice((3, 5, 7))
                        qty = doses_per_day(dosage) * days
                        db.execute("INSERT INTO prescription_items (presc_id, medicine_name, dosage, "
                                   "duration_days, quantity, instructions, dispensed_qty) VALUES "
                                   "(%s,%s,%s,%s,%s,%s,%s)",
                                   (pres, m, dosage, days, qty, "After food", qty))
                        mid, price = med_batches[m][0]
                        items.append((f"{m}", qty, price, mid))
                    invoice(pat["id"], "Pharmacy", items, when + timedelta(minutes=30),
                            rnd.choice(("Cash", "UPI")), pres)
                if rnd.random() < 0.25:
                    tid = rnd.choice(test_ids)
                    price = db.fetch_value("SELECT price FROM lab_tests WHERE test_id=%s", (tid,))
                    lab_inv = invoice(pat["id"], "Lab", [("Lab test", 1, float(price), None)],
                                      when + timedelta(minutes=20))
                    db.execute("INSERT INTO lab_orders (visit_id, patient_id, doctor_id, test_id, "
                               "status, result_notes, invoice_id, ordered_at, result_at) VALUES "
                               "(%s,%s,%s,%s,'Completed',%s,%s,%s,%s)",
                               (vid, pat["id"], doc["id"], tid, "All values within normal range.",
                                lab_inv, when, when + timedelta(hours=6)))
                if rnd.random() < 0.35:
                    db.execute("INSERT INTO feedback (patient_id, doctor_id, appt_id, rating, "
                               "comment, created_at) VALUES (%s,%s,%s,%s,%s,%s)",
                               (pat["id"], doc["id"], aid, rnd.choices((5, 4, 3, 2), (50, 32, 12, 6))[0],
                                rnd.choice(("Very helpful", "Explained clearly", "Good doctor",
                                            "Long waiting time", "")), when + timedelta(days=1)))

    # today + upcoming
    for doc in doctors:
        for offset in range(0, 8):
            day = today() + timedelta(days=offset)
            if day.strftime("%a") not in doc["days"]:
                continue
            free = [s for s in doc["slots"] if offset > 0 or s > now.strftime("%H:%M")]
            if offset == 0:
                free = doc["slots"]          # today: show a full morning queue
            for n, slot in enumerate(rnd.sample(free, min(len(free), rnd.randint(2, 5)))):
                pat = rnd.choice(rows)
                status, token = "Booked", None
                if offset == 0 and n < 2:
                    status, token = "Waiting", n + 1
                db.execute("INSERT INTO appointments (patient_id, doctor_id, appt_date, time_slot, "
                           "status, token_no, checked_in_at, booked_by, reason) VALUES "
                           "(%s,%s,%s,%s,%s,%s,%s,'reception',%s)",
                           (pat["id"], doc["id"], day, slot, status, token,
                            now if token else None, rnd.choice(("Fever", "Follow-up", "Pain",
                                                               "Check-up", ""))))
    # demo patient: upcoming appointment, pending bill and ordered lab
    db.execute("INSERT INTO appointments (patient_id, doctor_id, appt_date, time_slot, status, "
               "booked_by, reason) VALUES (%s,'DOC-001',%s,'10:00','Booked','patient','Follow-up')",
               (demo["id"], next(today() + timedelta(days=d) for d in range(1, 8)
                                 if (today() + timedelta(days=d)).strftime("%a") != "Sun")))
    invoice(demo["id"], "Other", [("Health check-up package", 1, 1500.0, None)],
            now - timedelta(days=2), "Pending")

    # one admitted patient
    bed = db.fetch_value("SELECT bed_id FROM beds ORDER BY bed_id LIMIT 1")
    db.execute("INSERT INTO admissions (patient_id, doctor_id, bed_id, reason, admitted_at) "
               "VALUES (%s,'DOC-001',%s,'Dengue fever - observation',%s)",
               (rows[5]["id"], bed, now - timedelta(days=2, hours=3)))
    db.execute("UPDATE beds SET is_occupied = 1 WHERE bed_id = %s", (bed,))

    db.execute("INSERT INTO notices (title, message, audience, created_by) VALUES "
               "('Staff meeting', 'Monthly staff meeting on Saturday at 5 PM in the conference hall.',"
               " 'all', 'admin'), ('Flu vaccination camp', 'Free flu vaccination for all patients "
               "next week, 10 AM - 1 PM.', 'patient', 'admin')")
    print(f"✔ Demo data: {len(rows)} patients, {len(doctors)} doctors, {appt_count}+ appointments")


if __name__ == "__main__":
    args = set(sys.argv[1:])
    settings = read_config()
    print(f"MySQL at {settings['host']}:{settings['port']}, database '{settings['database']}'")
    reset = "--reset" in args
    demo = "--demo" in args
    if not args:
        reset = input("Delete ALL existing tables and start fresh? (y/n): ").strip().lower() == "y"
        demo = input("Add FAKE demo data for testing? (y/n): ").strip().lower() == "y"
    if reset:
        drop_all_tables(settings)
    create_tables(settings)
    files.create_folders()
    db = Database(settings)
    base_data(db)
    if demo:
        if db.fetch_value("SELECT COUNT(*) FROM patients", default=0):
            print("Demo data skipped: the database already has patients (use --reset).")
        else:
            demo_data(db)
    print("\nDone. Start the app:  .venv/bin/streamlit run app.py\nDemo logins:")
    print("  admin / Admin@123          (Super Admin)")
    if demo:
        print("  dr.mehta / Doctor@123      (Doctor - also dr.patel, dr.desai, dr.shah, "
              "dr.joshi, dr.trivedi)")
        print("  reception / Reception@123  (Receptionist)")
        print("  pharmacist / Pharma@123    (Pharmacist)")
        print("  patient / Patient@123      (Patient - or email patient@demo.example)")
