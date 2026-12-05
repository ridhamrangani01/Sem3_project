"""
All classes of the project  (Unit 8: OOP, Unit 9: Inheritance, Polymorphism)

Class diagram
-------------
    Person (abstract)                 MedicalItem (abstract)
     ├── Patient                       └── Medicine
     └── Staff
          └── Doctor        <- multilevel inheritance

    User          <- encapsulation (private password)
    Appointment, Prescription, Bill
"""

from abc import ABC, abstractmethod
from datetime import date

from medical.utils import (LOW_STOCK_LIMIT, ROOM_CHARGE_PER_DAY, mask_phone,
                           senior_discount, weekday_name)


# =====================================================================
#  PERSON  ->  PATIENT,  PERSON -> STAFF -> DOCTOR
# =====================================================================
class Person(ABC):
    """Abstract base class. You cannot create a Person object directly."""

    count = 0  # class variable: shared by all objects

    def __init__(self, name, age=0, gender="", phone=""):
        self.name = name          # instance variables
        self.age = age
        self.gender = gender
        self.phone = phone
        Person.count += 1

    @abstractmethod
    def get_role(self):
        pass                      # child classes MUST write this method

    def display_info(self):
        return f"{self.name} ({self.get_role()})"

    def __str__(self):
        return self.display_info()


class Patient(Person):
    """Single inheritance: Person -> Patient"""

    count = 0

    def __init__(self, patient_id, name, age, gender, phone, blood_group,
                 address="", created_on=None):
        super().__init__(name, age, gender, phone)
        self.patient_id = patient_id
        self.blood_group = blood_group
        self.address = address
        self.created_on = created_on or date.today()
        Patient.count += 1

    def get_role(self):
        return "Patient"

    # Overriding: same method name as Person, different output
    def display_info(self):
        return (f"{self.patient_id} | {self.name} | {self.age} yrs | "
                f"{self.gender} | {self.blood_group} | {mask_phone(self.phone)}")

    def age_group(self):
        if self.age < 13:
            return "Child"
        elif self.age < 20:
            return "Teen"
        elif self.age < 60:
            return "Adult"
        else:
            return "Senior"

    # Operator overloading:  patient1 == patient2  -> same phone = same person
    def __eq__(self, other):
        if not isinstance(other, Patient):
            return False
        return self.phone == other.phone

    def __hash__(self):
        return hash(self.phone)

    def to_tuple(self):
        """For INSERT queries."""
        return (self.patient_id, self.name, self.age, self.gender, self.phone,
                self.blood_group, self.address, self.created_on)

    def to_dict(self):
        return {"ID": self.patient_id, "Name": self.name, "Age": self.age,
                "Gender": self.gender, "Phone": self.phone,
                "Blood Group": self.blood_group, "Address": self.address,
                "Registered": str(self.created_on)}

    @classmethod
    def from_row(cls, row):
        """Make a Patient object from a database row (dictionary)."""
        return cls(row["patient_id"], row["name"], row["age"], row["gender"],
                   row["phone"], row["blood_group"], row.get("address", ""),
                   row.get("created_on"))


class Staff(Person):
    """Middle class of the multilevel chain: Person -> Staff -> Doctor"""

    def __init__(self, staff_id, name, phone="", department="General"):
        super().__init__(name, phone=phone)
        self.staff_id = staff_id
        self.department = department

    def get_role(self):
        return "Staff"


class Doctor(Staff):
    """Multilevel inheritance: Person -> Staff -> Doctor"""

    def __init__(self, doctor_id, name, specialization, fee, available_days,
                 phone=""):
        super().__init__(doctor_id, name, phone, department=specialization)
        self.doctor_id = doctor_id
        self.specialization = specialization
        self.fee = float(fee)
        # "Mon,Tue,Wed" -> ["Mon", "Tue", "Wed"]
        if isinstance(available_days, str):
            available_days = [d.strip() for d in available_days.split(",") if d.strip()]
        self.available_days = available_days

    def get_role(self):
        return "Doctor"

    def display_info(self):                      # overriding
        return f"Dr. {self.name} - {self.specialization} (Fee: Rs. {self.fee:.0f})"

    def is_available_on(self, day):
        return weekday_name(day) in self.available_days

    def days_as_text(self):
        return ",".join(self.available_days)

    def to_dict(self):
        return {"ID": self.doctor_id, "Name": self.name,
                "Specialization": self.specialization, "Fee": self.fee,
                "Phone": self.phone, "Days": self.days_as_text()}

    @classmethod
    def from_row(cls, row):
        return cls(row["doctor_id"], row["name"], row["specialization"],
                   row["fee"], row["available_days"], row.get("phone", ""))


# =====================================================================
#  USER  (Encapsulation)
# =====================================================================
class User:
    """Password is PRIVATE (double underscore) so it cannot be read from outside."""

    def __init__(self, username, password, role, doctor_id=None):
        self.username = username
        self.__password = password        # private attribute
        self.role = role
        self.doctor_id = doctor_id

    def check_password(self, password):
        return self.__password == password

    def can_access(self, page):
        allowed = {
            "admin": {"Dashboard", "Patients", "Doctors", "Appointments",
                      "Pharmacy", "Prescriptions", "Billing", "Reports", "Settings"},
            "doctor": {"Dashboard", "Patients", "Appointments", "Prescriptions"},
            "receptionist": {"Dashboard", "Patients", "Appointments", "Pharmacy",
                             "Billing"},
        }
        return page in allowed.get(self.role, set())


# =====================================================================
#  MEDICAL ITEM -> MEDICINE
# =====================================================================
class MedicalItem(ABC):
    def __init__(self, item_id, name, price):
        self.item_id = item_id
        self.name = name
        self.price = float(price)

    @abstractmethod
    def get_price(self, quantity=1):
        pass


class Medicine(MedicalItem):
    def __init__(self, med_id, name, category, price, quantity, expiry_date):
        super().__init__(med_id, name, price)
        self.category = category
        self.quantity = int(quantity)
        self.expiry_date = expiry_date

    def get_price(self, quantity=1):              # implements abstract method
        return round(self.price * quantity, 2)

    def is_expired(self):
        return self.expiry_date < date.today()

    def is_low_stock(self):
        return self.quantity < LOW_STOCK_LIMIT

    def __lt__(self, other):                      # overloading <  (sort by price)
        return self.price < other.price

    def __str__(self):
        return f"{self.name} ({self.category}) - Rs. {self.price:.2f}"

    def to_dict(self):
        status = "Expired" if self.is_expired() else ("Low" if self.is_low_stock() else "OK")
        return {"ID": self.item_id, "Name": self.name, "Category": self.category,
                "Price": self.price, "Qty": self.quantity,
                "Expiry": str(self.expiry_date), "Status": status}

    @classmethod
    def from_row(cls, row):
        return cls(row["med_id"], row["name"], row["category"], row["price"],
                   row["quantity"], row["expiry_date"])


# =====================================================================
#  APPOINTMENT
# =====================================================================
class Appointment:
    def __init__(self, appt_id, patient_id, doctor_id, appt_date, time_slot,
                 status="Booked"):
        self.appt_id = appt_id
        self.patient_id = patient_id
        self.doctor_id = doctor_id
        self.appt_date = appt_date
        self.time_slot = time_slot
        self.status = status

    def sort_key(self):
        """Tuples are compared item by item: first date, then time (Unit 4.2)."""
        return (self.appt_date, self.time_slot)

    def __lt__(self, other):
        return self.sort_key() < other.sort_key()

    def __str__(self):
        return f"#{self.appt_id} {self.appt_date} {self.time_slot} [{self.status}]"


# =====================================================================
#  PRESCRIPTION
# =====================================================================
class Prescription:
    def __init__(self, patient, doctor, notes=""):
        self.patient = patient
        self.doctor = doctor
        self.notes = notes
        self.medicines = []          # list of (name, dosage, days)
        self.created_on = date.today()

    def add_medicines(self, *medicines):
        """Variable-length arguments (*args). Each item: (name, dosage, days)."""
        for med in medicines:
            self.medicines.append(med)

    def remove_medicine(self, name):
        for med in self.medicines:
            if med[0] == name:
                self.medicines.remove(med)
                break

    def to_lines(self):
        """Lines of text to write into the .txt file (used with writelines)."""
        lines = [
            "=" * 50 + "\n",
            "PRESCRIPTION".center(50) + "\n",
            "=" * 50 + "\n",
            f"Date    : {self.created_on}\n",
            f"Patient : {self.patient.name} ({self.patient.patient_id}), "
            f"{self.patient.age} yrs, {self.patient.gender}\n",
            f"Doctor  : {self.doctor.display_info()}\n",
            "-" * 50 + "\n",
            "Medicines:\n",
        ]
        for i, (name, dosage, days) in enumerate(self.medicines, start=1):
            lines.append(f"  {i}. {name:<20} {dosage:<12} {days} days\n")
        lines.append("-" * 50 + "\n")
        lines.append(f"Notes: {self.notes}\n")
        return lines


# =====================================================================
#  BILL
# =====================================================================
class Bill:
    def __init__(self, patient, doctor_fee=0, medicine_cost=0, room_days=0,
                 items=None):
        self.patient = patient
        self.doctor_fee = float(doctor_fee)
        self.medicine_cost = float(medicine_cost)
        self.room_days = room_days
        self.items = items or []     # list of (description, amount)
        self.bill_date = date.today()

    def calculate(self):
        """Nested function example (Unit 3.3)."""

        def room_charges():
            return self.room_days * ROOM_CHARGE_PER_DAY

        subtotal = self.doctor_fee + self.medicine_cost + room_charges()
        discount = senior_discount(subtotal, self.patient.age)
        total = subtotal - discount
        return {"doctor_fee": self.doctor_fee, "medicine_cost": self.medicine_cost,
                "room_charges": room_charges(), "subtotal": subtotal,
                "discount": discount, "total": round(total, 2)}

    # Overloading +  : bill1 + bill2 -> one combined bill for the same patient
    def __add__(self, other):
        return Bill(self.patient,
                    self.doctor_fee + other.doctor_fee,
                    self.medicine_cost + other.medicine_cost,
                    self.room_days + other.room_days,
                    self.items + other.items)

    def to_lines(self, hospital_name):
        c = self.calculate()
        lines = [
            "=" * 50 + "\n",
            hospital_name.upper().center(50) + "\n",
            "BILL / INVOICE".center(50) + "\n",
            "=" * 50 + "\n",
            f"Date    : {self.bill_date}\n",
            f"Patient : {self.patient.name} ({self.patient.patient_id})\n",
            "-" * 50 + "\n",
        ]
        for desc, amount in self.items:
            lines.append(f"  {desc:<35} {amount:>10.2f}\n")
        lines += [
            "-" * 50 + "\n",
            f"  {'Doctor fee':<35} {c['doctor_fee']:>10.2f}\n",
            f"  {'Medicines':<35} {c['medicine_cost']:>10.2f}\n",
            f"  {'Room charges':<35} {c['room_charges']:>10.2f}\n",
            f"  {'Senior discount':<35} {-c['discount']:>10.2f}\n",
            "=" * 50 + "\n",
            f"  {'TOTAL':<35} {c['total']:>10.2f}\n",
            "=" * 50 + "\n",
        ]
        return lines
