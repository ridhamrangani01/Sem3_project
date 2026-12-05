"""
Run once:   .venv/bin/python setup_db.py

1. Creates the database + tables from sql/create_tables.sql
2. Creates login accounts
3. (optional) Adds FAKE demo data so the charts have something to show
"""

import os
import random
from datetime import timedelta

import mysql.connector

from medical import files, services
from medical.db import Database
from medical.exceptions import MedicalError
from medical.utils import BASE_DIR, BLOOD_GROUPS, TIME_SLOTS, read_config, today

DEFAULT_USERS = (
    ("admin", "admin123", "admin", None),
    ("reception", "rec123", "receptionist", None),
    ("drmehta", "doc123", "doctor", "D001"),
)

FIRST_NAMES = ("Aarav", "Vivaan", "Diya", "Isha", "Kabir", "Meera", "Rohan",
               "Saanvi", "Arjun", "Ananya", "Dev", "Kavya", "Yash", "Riya", "Neel",
               "Priya", "Harsh", "Tanvi", "Om", "Nisha")
LAST_NAMES = ("Shah", "Patel", "Mehta", "Desai", "Joshi", "Trivedi", "Parikh",
              "Rana", "Modi", "Bhatt")


def create_tables(settings):
    """Run every statement of the .sql file (split on ';')."""
    conn = mysql.connector.connect(host=settings["host"], port=settings["port"],
                                   user=settings["user"],
                                   password=settings["password"])
    cursor = conn.cursor()
    try:
        with open(os.path.join(BASE_DIR, "sql", "create_tables.sql"), "r") as f:
            sql = f.read()
        for statement in sql.split(";"):
            # drop comment lines
            lines = [l for l in statement.splitlines() if not l.strip().startswith("--")]
            statement = "\n".join(lines).strip()
            if statement:
                cursor.execute(statement)
        conn.commit()
        print("✔ Tables created")
    finally:
        cursor.close()
        conn.close()


def create_users(db):
    for username, password, role, doctor_id in DEFAULT_USERS:
        if db.fetch_one("SELECT id FROM users WHERE username = %s", (username,)):
            continue
        db.execute("INSERT INTO users (username, password, role, doctor_id) "
                   "VALUES (%s, %s, %s, %s)", (username, password, role, doctor_id))
    print("✔ Login accounts ready")


def add_demo_data(db):
    random.seed(7)
    user = "setup"

    # Doctors
    doctors_info = (
        ("Rajesh Mehta", "General Physician", 300, ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]),
        ("Sneha Patel", "Cardiologist", 800, ["Mon", "Wed", "Fri"]),
        ("Amit Desai", "Orthopedic", 600, ["Tue", "Thu", "Sat"]),
        ("Pooja Shah", "Pediatrician", 500, ["Mon", "Tue", "Wed", "Thu", "Fri"]),
        ("Karan Joshi", "Dermatologist", 450, ["Wed", "Thu", "Fri", "Sat"]),
    )
    if not services.get_doctors(db):
        for name, spec, fee, days in doctors_info:
            services.add_doctor(db, user, name, spec, fee, days)
    doctors = services.get_doctors(db)

    # Patients
    if not services.get_patients(db):
        used_phones = set()
        for i in range(40):
            name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
            phone = "9" + "".join(str(random.randint(0, 9)) for _ in range(9))
            if phone in used_phones:
                continue
            used_phones.add(phone)
            gender = random.choice(("Male", "Female"))
            try:
                services.add_patient(db, user, name, random.randint(1, 85), gender,
                                     phone, random.choice(BLOOD_GROUPS), "Ahmedabad")
            except MedicalError:
                pass
    patients = services.get_patients(db)

    # Medicines
    meds = (("Paracetamol 500", "Tablet", 2.5), ("Amoxicillin 250", "Capsule", 8),
            ("Cough Syrup", "Syrup", 95), ("Cetirizine", "Tablet", 3),
            ("Ibuprofen 400", "Tablet", 4), ("Vitamin D3", "Capsule", 12),
            ("Insulin", "Injection", 350), ("Betadine", "Ointment", 70),
            ("Azithromycin 500", "Tablet", 22), ("ORS", "Syrup", 20))
    if not services.get_medicines(db):
        for i, (name, cat, price) in enumerate(meds):
            qty = random.choice((5, 8, 40, 80, 120, 200))
            expiry = today() + timedelta(days=random.choice((-20, 60, 200, 400)))
            services.add_medicine(db, user, name, cat, price, qty, expiry)

    # Past appointments (last 60 days) + bills -> inserted directly
    if not db.fetch_one("SELECT appt_id FROM appointments LIMIT 1"):
        for day_back in range(60, -1, -1):
            d = today() - timedelta(days=day_back)
            for doctor in doctors:
                if not doctor.is_available_on(d):
                    continue
                for slot in random.sample(TIME_SLOTS, random.randint(0, 4)):
                    p = random.choice(patients)
                    status = "Completed" if day_back > 0 else "Booked"
                    if random.random() < 0.08:
                        status = "Cancelled"
                    db.execute("INSERT INTO appointments (patient_id, doctor_id, "
                               "appt_date, time_slot, status) VALUES (%s,%s,%s,%s,%s)",
                               (p.patient_id, doctor.doctor_id, d, slot, status))
                    if status == "Completed":
                        med_cost = random.choice((0, 50, 120, 300, 650))
                        sub = doctor.fee + med_cost
                        disc = round(sub * 0.10, 2) if p.age >= 60 else 0
                        db.execute("INSERT INTO bills (patient_id, doctor_fee, "
                                   "medicine_cost, room_charges, discount, total, "
                                   "bill_date) VALUES (%s,%s,%s,0,%s,%s,%s)",
                                   (p.patient_id, doctor.fee, med_cost, disc,
                                    sub - disc, d))
    print("✔ Demo data added (all names and phone numbers are fake)")


if __name__ == "__main__":
    settings = read_config()
    print(f"Connecting to MySQL at {settings['host']}:{settings['port']} ...")
    create_tables(settings)
    files.create_folders()
    db = Database(settings)
    create_users(db)

    answer = input("Add demo data for testing? (y/n): ").strip().lower()
    if answer == "y":
        add_demo_data(db)

    print("\nDone! Start the app with:  .venv/bin/streamlit run app.py")
    print("Logins: admin/admin123, reception/rec123, drmehta/doc123")
