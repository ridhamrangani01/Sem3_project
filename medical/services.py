"""
Business logic: everything the app can DO.

The Streamlit screens (app.py) only call functions from here.
Each function takes `db` (Database object) and usually `user` (who is doing it,
for the activity log).
"""

from datetime import datetime
from functools import reduce

from medical import files
from medical.exceptions import (DoctorNotAvailableError, DoctorNotFoundError,
                                DuplicatePatientError, InvalidLoginError,
                                MedicalError, MedicineExpiredError,
                                OutOfStockError, PatientNotFoundError,
                                SlotNotAvailableError)
from medical.models import (Bill, Doctor, Medicine, Patient, Prescription,
                            User)
from medical.utils import TIME_SLOTS, generate_id, today, weekday_name
from medical.validators import (clean_name, clean_search_text, validate_age,
                                validate_blood_group, validate_phone,
                                validate_username)


# =====================================================================
#  LOGIN
# =====================================================================
def login(db, username, password):
    row = db.fetch_one("SELECT * FROM users WHERE username = %s",
                       (username.strip().lower(),))
    if row is None:
        raise InvalidLoginError()
    user = User(row["username"], row["password"], row["role"], row["doctor_id"])
    if not user.check_password(password):
        raise InvalidLoginError()
    files.log_action(user.username, "Logged in")
    return user


def add_user(db, admin, username, password, role, doctor_id=None):
    username = validate_username(username)
    db.execute("INSERT INTO users (username, password, role, doctor_id) "
               "VALUES (%s, %s, %s, %s)", (username, password, role, doctor_id))
    files.log_action(admin, f"Added user {username} ({role})")


def get_users(db):
    return db.fetch_all("SELECT id, username, role, doctor_id FROM users ORDER BY id")


# =====================================================================
#  PATIENTS
# =====================================================================
def get_patients(db, limit=None):
    query = "SELECT * FROM patients ORDER BY patient_id"
    if limit:
        query += f" LIMIT {int(limit)}"
    return [Patient.from_row(r) for r in db.fetch_all(query)]


def get_patient(db, patient_id):
    row = db.fetch_one("SELECT * FROM patients WHERE patient_id = %s", (patient_id,))
    if row is None:
        raise PatientNotFoundError(patient_id)
    return Patient.from_row(row)


def add_patient(db, user, name, age, gender, phone, blood_group, address=""):
    # 1. validate (raises custom exceptions if wrong)
    name = clean_name(name)
    age = validate_age(age)
    phone = validate_phone(phone)
    blood_group = validate_blood_group(blood_group)

    # 2. make the object
    last = db.fetch_one("SELECT MAX(patient_id) AS last FROM patients")
    patient_id = generate_id("P", last["last"])
    patient = Patient(patient_id, name, age, gender, phone, blood_group,
                      address.strip(), today())

    # 3. duplicate check using overloaded ==  (same phone = same patient)
    for old in get_patients(db):
        if old == patient and old.name == patient.name:
            raise DuplicatePatientError(
                f"{name} with phone {phone} is already registered as {old.patient_id}."
            )

    # 4. save
    db.execute("INSERT INTO patients VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
               patient.to_tuple())
    files.log_action(user, f"Added patient {patient_id} ({name})")
    return patient


def update_patient(db, user, patient_id, **fields):
    """Keyword variable-length arguments: update only the given fields.
    Example: update_patient(db, "admin", "P001", phone="9999999999", age=30)"""
    get_patient(db, patient_id)                  # raises if not found

    checks = {"name": clean_name, "age": validate_age, "phone": validate_phone,
              "blood_group": validate_blood_group}
    allowed = {"name", "age", "gender", "phone", "blood_group", "address"}
    clean = {}
    for key, value in fields.items():
        if key not in allowed:
            raise MedicalError(f"Cannot update field '{key}'.")
        clean[key] = checks[key](value) if key in checks else value

    if not clean:
        return
    sets = ", ".join(f"{key} = %s" for key in clean.keys())
    db.execute(f"UPDATE patients SET {sets} WHERE patient_id = %s",
               tuple(clean.values()) + (patient_id,))
    files.log_action(user, f"Updated patient {patient_id}: {', '.join(clean.keys())}")


def delete_patient(db, user, patient_id):
    patient = get_patient(db, patient_id)
    db.execute("DELETE FROM patients WHERE patient_id = %s", (patient_id,))
    files.log_action(user, f"Deleted patient {patient_id} ({patient.name})")


def search_patients(db, text):
    """Search in ID, name, phone and blood group."""
    text = clean_search_text(text)
    if text == "":
        return get_patients(db)
    result = []
    for p in get_patients(db):
        haystack = clean_search_text(
            f"{p.patient_id} {p.name} {p.phone} {p.blood_group}")
        if haystack.find(text) != -1:
            result.append(p)
    return result


def import_patients(db, user, file_text):
    rows, bad = files.read_import_file(file_text)
    added, errors = [], list(bad)
    for parts in rows:
        name, age, gender, phone, blood = parts[:5]
        address = parts[5] if len(parts) > 5 else ""
        try:
            added.append(add_patient(db, user, name, age, gender.capitalize(),
                                     phone, blood, address))
        except (MedicalError, ValueError) as e:
            errors.append(f"{name}: {e}")
    return added, errors


# =====================================================================
#  DOCTORS
# =====================================================================
def get_doctors(db):
    return [Doctor.from_row(r) for r in
            db.fetch_all("SELECT * FROM doctors ORDER BY doctor_id")]


def get_doctor(db, doctor_id):
    row = db.fetch_one("SELECT * FROM doctors WHERE doctor_id = %s", (doctor_id,))
    if row is None:
        raise DoctorNotFoundError(doctor_id)
    return Doctor.from_row(row)


def add_doctor(db, user, name, specialization, fee, available_days, phone=""):
    name = clean_name(name)
    if phone:
        phone = validate_phone(phone)
    if not available_days:
        raise MedicalError("Select at least one working day.")
    last = db.fetch_one("SELECT MAX(doctor_id) AS last FROM doctors")
    doctor = Doctor(generate_id("D", last["last"]), name, specialization,
                    float(fee), list(available_days), phone)
    db.execute("INSERT INTO doctors VALUES (%s, %s, %s, %s, %s, %s)",
               (doctor.doctor_id, doctor.name, doctor.specialization, doctor.fee,
                doctor.phone, doctor.days_as_text()))
    files.log_action(user, f"Added doctor {doctor.doctor_id} ({name})")
    return doctor


def delete_doctor(db, user, doctor_id):
    doctor = get_doctor(db, doctor_id)
    db.execute("DELETE FROM doctors WHERE doctor_id = %s", (doctor_id,))
    files.log_action(user, f"Deleted doctor {doctor_id} ({doctor.name})")


def doctors_by_specialization(doctors, specialization):
    """filter + lambda (Unit 5.4)"""
    return list(filter(lambda d: d.specialization == specialization, doctors))


def all_specializations(doctors):
    """set comprehension -> unique values"""
    return sorted({d.specialization for d in doctors})


# =====================================================================
#  APPOINTMENTS
# =====================================================================
APPT_QUERY = """
    SELECT a.*, p.name AS patient_name, d.name AS doctor_name, d.specialization
    FROM appointments a
    JOIN patients p ON a.patient_id = p.patient_id
    JOIN doctors  d ON a.doctor_id  = d.doctor_id
"""


def get_appointments(db, on_date=None, doctor_id=None, status=None):
    conditions, params = [], []
    if on_date:
        conditions.append("a.appt_date = %s")
        params.append(on_date)
    if doctor_id:
        conditions.append("a.doctor_id = %s")
        params.append(doctor_id)
    if status:
        conditions.append("a.status = %s")
        params.append(status)
    query = APPT_QUERY
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY a.appt_date DESC, a.time_slot"
    return db.fetch_all(query, tuple(params))


def booked_slots(db, doctor_id, appt_date):
    rows = db.fetch_all(
        "SELECT time_slot FROM appointments WHERE doctor_id = %s AND appt_date = %s "
        "AND status != 'Cancelled'", (doctor_id, appt_date))
    return {r["time_slot"] for r in rows}


def free_slots(db, doctor_id, appt_date):
    """set difference: all slots - booked slots (and past times if today)"""
    free = set(TIME_SLOTS).difference(booked_slots(db, doctor_id, appt_date))
    if appt_date == today():
        now = datetime.now().strftime("%H:%M")
        free = {slot for slot in free if slot > now}     # set comprehension
    return sorted(free)


def first_free_slot(db, doctor_id, appt_date):
    """for loop with range() and else (Unit 2.2)."""
    free = free_slots(db, doctor_id, appt_date)
    for i in range(len(TIME_SLOTS)):
        if TIME_SLOTS[i] in free:
            slot = TIME_SLOTS[i]
            break
    else:
        slot = None            # runs only if the loop never hit `break`
    return slot


def book_appointment(db, user, patient_id, doctor_id, appt_date, time_slot):
    patient = get_patient(db, patient_id)
    doctor = get_doctor(db, doctor_id)

    if appt_date < today():
        raise MedicalError("Cannot book an appointment in the past.")
    if not doctor.is_available_on(appt_date):
        raise DoctorNotAvailableError(
            f"Dr. {doctor.name} does not work on {weekday_name(appt_date)}. "
            f"Working days: {doctor.days_as_text()}")
    if appt_date == today() and time_slot <= datetime.now().strftime("%H:%M"):
        raise SlotNotAvailableError(f"{time_slot} today has already passed.")
    if time_slot in booked_slots(db, doctor_id, appt_date):
        raise SlotNotAvailableError(
            f"{time_slot} on {appt_date} is already booked for Dr. {doctor.name}.")

    appt_id = db.execute(
        "INSERT INTO appointments (patient_id, doctor_id, appt_date, time_slot) "
        "VALUES (%s, %s, %s, %s)", (patient_id, doctor_id, appt_date, time_slot))
    files.log_action(user, f"Booked appointment #{appt_id}: {patient.name} with "
                           f"Dr. {doctor.name} on {appt_date} {time_slot}")
    return appt_id


def set_appointment_status(db, user, appt_id, status):
    db.execute("UPDATE appointments SET status = %s WHERE appt_id = %s",
               (status, appt_id))
    files.log_action(user, f"Appointment #{appt_id} marked {status}")


# =====================================================================
#  PHARMACY
# =====================================================================
def get_medicines(db):
    return [Medicine.from_row(r) for r in
            db.fetch_all("SELECT * FROM medicines ORDER BY name")]


def get_medicine(db, med_id):
    row = db.fetch_one("SELECT * FROM medicines WHERE med_id = %s", (med_id,))
    if row is None:
        raise MedicalError(f"Medicine {med_id} not found.")
    return Medicine.from_row(row)


def add_medicine(db, user, name, category, price, quantity, expiry_date):
    name = name.strip().title()
    if name == "":
        raise MedicalError("Medicine name is required.")
    if float(price) <= 0 or int(quantity) < 0:
        raise MedicalError("Price must be > 0 and quantity cannot be negative.")
    last = db.fetch_one("SELECT MAX(med_id) AS last FROM medicines")
    med_id = generate_id("M", last["last"])
    db.execute("INSERT INTO medicines VALUES (%s, %s, %s, %s, %s, %s)",
               (med_id, name, category, float(price), int(quantity), expiry_date))
    files.log_action(user, f"Added medicine {med_id} ({name}) x{quantity}")
    return med_id


def restock_medicine(db, user, med_id, extra_quantity):
    med = get_medicine(db, med_id)
    db.execute("UPDATE medicines SET quantity = quantity + %s WHERE med_id = %s",
               (int(extra_quantity), med_id))
    files.log_action(user, f"Restocked {med.name} +{extra_quantity}")


def check_can_sell(medicine, quantity):
    if medicine.is_expired():
        raise MedicineExpiredError(medicine.name)
    if quantity > medicine.quantity:
        raise OutOfStockError(medicine.name, medicine.quantity, quantity)


def sell_medicine(db, user, med_id, quantity):
    med = get_medicine(db, med_id)
    check_can_sell(med, quantity)
    db.execute("UPDATE medicines SET quantity = quantity - %s WHERE med_id = %s",
               (quantity, med_id))
    files.log_action(user, f"Sold {med.name} x{quantity}")
    return med.get_price(quantity)


def low_stock(medicines):
    """list comprehension"""
    return [m for m in medicines if m.is_low_stock() and not m.is_expired()]


def expired(medicines):
    """filter + lambda"""
    return list(filter(lambda m: m.is_expired(), medicines))


# =====================================================================
#  PRESCRIPTIONS
# =====================================================================
def create_prescription(db, user, patient_id, doctor_id, medicines, notes=""):
    """medicines: list of (name, dosage, days)"""
    if not medicines:
        raise MedicalError("Add at least one medicine.")
    prescription = Prescription(get_patient(db, patient_id),
                                get_doctor(db, doctor_id), notes)
    prescription.add_medicines(*medicines)          # unpack list into *args
    file_path = files.save_prescription(prescription)
    db.execute("INSERT INTO prescriptions (patient_id, doctor_id, file_path, "
               "created_on) VALUES (%s, %s, %s, %s)",
               (patient_id, doctor_id, file_path, today()))
    files.log_action(user, f"Prescription for {patient_id} saved to {file_path}")
    return file_path


def get_prescriptions(db, patient_id=None):
    query = """SELECT pr.*, p.name AS patient_name, d.name AS doctor_name
               FROM prescriptions pr
               JOIN patients p ON pr.patient_id = p.patient_id
               JOIN doctors d ON pr.doctor_id = d.doctor_id"""
    params = ()
    if patient_id:
        query += " WHERE pr.patient_id = %s"
        params = (patient_id,)
    return db.fetch_all(query + " ORDER BY pr.presc_id DESC", params)


# =====================================================================
#  BILLING
# =====================================================================
def create_bill(db, user, patient_id, doctor_id=None, medicine_items=(),
                room_days=0, hospital_name="Hospital"):
    """medicine_items: list of (med_id, quantity)"""
    patient = get_patient(db, patient_id)
    doctor_fee = get_doctor(db, doctor_id).fee if doctor_id else 0

    # check ALL medicines first, so nothing is sold if one fails
    chosen = [(get_medicine(db, med_id), qty) for med_id, qty in medicine_items]
    for med, qty in chosen:
        check_can_sell(med, qty)

    items, medicine_cost = [], 0
    for med, qty in chosen:
        medicine_cost += sell_medicine(db, user, med.item_id, qty)
        items.append((f"{med.name} x{qty}", med.get_price(qty)))

    bill = Bill(patient, doctor_fee, medicine_cost, room_days, items)
    c = bill.calculate()
    bill_id = db.execute(
        "INSERT INTO bills (patient_id, doctor_fee, medicine_cost, room_charges, "
        "discount, total, bill_date) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (patient_id, c["doctor_fee"], c["medicine_cost"], c["room_charges"],
         c["discount"], c["total"], today()))
    file_path = files.save_bill(bill, bill_id, hospital_name)
    db.execute("UPDATE bills SET file_path = %s WHERE bill_id = %s",
               (file_path, bill_id))
    files.log_action(user, f"Bill #{bill_id} for {patient_id}: Rs. {c['total']}")
    return bill_id, file_path, c


def get_bills(db, patient_id=None):
    query = ("SELECT b.*, p.name AS patient_name, p.age FROM bills b "
             "JOIN patients p ON b.patient_id = p.patient_id")
    params = ()
    if patient_id:
        query += " WHERE b.patient_id = %s"
        params = (patient_id,)
    return db.fetch_all(query + " ORDER BY b.bill_id DESC", params)


def total_revenue(bills):
    """reduce + lambda (Unit 5.4)"""
    return reduce(lambda total, b: total + float(b["total"]), bills, 0.0)


# =====================================================================
#  BACKUP
# =====================================================================
def backup_all(db, user):
    tables = {}
    for table in ("patients", "doctors", "appointments", "medicines",
                  "prescriptions", "bills"):
        tables[table] = db.fetch_all(f"SELECT * FROM {table}")
    stamp = files.export_backup(tables)
    files.log_action(user, f"Backup created: {stamp}")
    return stamp
