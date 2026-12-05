"""
Classes of the project (OOP).

    Person (abstract)               MedicalItem (abstract)
     ├── Patient                     └── Medicine (one batch)
     └── Staff
          └── Doctor        <- multilevel inheritance

    User          <- encapsulation: the password hash is private
    Invoice       <- calculates subtotal / discount / tax / total, overloads +
    PrescriptionItem
"""

from abc import ABC, abstractmethod
from datetime import date, timedelta

from medical import security
from medical.utils import (EXPIRY_ALERT_DAYS, age_from_dob, doses_per_day,
                           make_slots, mask_phone, weekday_name)


# =====================================================================
#  People
# =====================================================================
class Person(ABC):
    def __init__(self, name, phone="", email=""):
        self.name = name
        self.phone = phone or ""
        self.email = email or ""

    @abstractmethod
    def get_role(self):
        pass

    def display_info(self):
        return f"{self.name} ({self.get_role()})"

    def __str__(self):
        return self.display_info()


class Patient(Person):
    def __init__(self, patient_id, name, dob, gender, phone, blood_group, email="",
                 allergies="", emergency_name="", emergency_phone="", address="",
                 user_id=None, created_at=None):
        super().__init__(name, phone, email)
        self.patient_id = patient_id
        self.dob = dob
        self.gender = gender
        self.blood_group = blood_group
        self.allergies = allergies or ""
        self.emergency_name = emergency_name or ""
        self.emergency_phone = emergency_phone or ""
        self.address = address or ""
        self.user_id = user_id
        self.created_at = created_at

    def get_role(self):
        return "Patient"

    @property
    def age(self):
        return age_from_dob(self.dob)

    def age_group(self):
        if self.age < 13:
            return "Child"
        elif self.age < 20:
            return "Teen"
        elif self.age < 60:
            return "Adult"
        return "Senior"

    def display_info(self):
        return f"{self.patient_id} - {self.name} ({self.age} yrs, {self.gender})"

    def __eq__(self, other):
        """Same phone + same name + same DOB -> same person."""
        return (isinstance(other, Patient) and self.phone == other.phone
                and self.name.lower() == other.name.lower() and self.dob == other.dob)

    def __hash__(self):
        return hash((self.phone, self.name.lower(), self.dob))

    def to_dict(self, hide_phone=False):
        return {"Patient ID": self.patient_id, "Name": self.name, "Age": self.age,
                "Gender": self.gender, "Blood": self.blood_group,
                "Phone": mask_phone(self.phone) if hide_phone else self.phone,
                "Email": self.email, "Allergies": self.allergies or "-"}

    @classmethod
    def from_row(cls, r):
        return cls(r["patient_id"], r["name"], r["dob"], r["gender"], r["phone"],
                   r["blood_group"], r.get("email"), r.get("allergies"),
                   r.get("emergency_name"), r.get("emergency_phone"),
                   r.get("address"), r.get("user_id"), r.get("created_at"))


class Staff(Person):
    def __init__(self, staff_id, name, phone="", email="", department=""):
        super().__init__(name, phone, email)
        self.staff_id = staff_id
        self.department = department

    def get_role(self):
        return "Staff"


class Doctor(Staff):
    def __init__(self, doctor_id, name, dept_id, department, fee, working_days,
                 start_time="09:00", end_time="13:00", slot_minutes=15,
                 qualification="", phone="", email="", user_id=None,
                 signature_path=None, is_active=1):
        super().__init__(doctor_id, name, phone, email, department)
        self.doctor_id = doctor_id
        self.dept_id = dept_id
        self.fee = float(fee)
        if isinstance(working_days, str):
            working_days = [d.strip() for d in working_days.split(",") if d.strip()]
        self.working_days = list(working_days)
        self.start_time = start_time
        self.end_time = end_time
        self.slot_minutes = int(slot_minutes)
        self.qualification = qualification or ""
        self.user_id = user_id
        self.signature_path = signature_path
        self.is_active = bool(is_active)

    def get_role(self):
        return "Doctor"

    def display_info(self):
        return f"Dr. {self.name} - {self.department}"

    def works_on(self, day):
        return weekday_name(day) in self.working_days

    def all_slots(self):
        return make_slots(self.start_time, self.end_time, self.slot_minutes)

    def days_text(self):
        return ",".join(self.working_days)

    def to_dict(self):
        return {"Doctor ID": self.doctor_id, "Name": f"Dr. {self.name}",
                "Department": self.department, "Qualification": self.qualification,
                "Fee": self.fee, "Days": self.days_text(),
                "Timing": f"{self.start_time}-{self.end_time}",
                "Slot (min)": self.slot_minutes,
                "Active": "Yes" if self.is_active else "No"}

    @classmethod
    def from_row(cls, r):
        return cls(r["doctor_id"], r["name"], r["dept_id"], r.get("department", ""),
                   r["fee"], r["working_days"], r["start_time"], r["end_time"],
                   r["slot_minutes"], r.get("qualification"), r.get("phone"),
                   r.get("email"), r.get("user_id"), r.get("signature_path"),
                   r.get("is_active", 1))


# =====================================================================
#  Login user (encapsulation)
# =====================================================================
class User:
    def __init__(self, user_id, username, password_hash, role, full_name, email="",
                 phone="", is_active=1, must_change_password=0):
        self.user_id = user_id
        self.username = username
        self.__password_hash = password_hash       # private
        self.role = role
        self.full_name = full_name
        self.email = email or ""
        self.phone = phone or ""
        self.is_active = bool(is_active)
        self.must_change_password = bool(must_change_password)
        self.doctor_id = None       # filled for doctors
        self.patient_id = None      # filled for patients
        self.permissions = set()

    def check_password(self, password):
        return security.verify_password(password, self.__password_hash)

    def can(self, permission):
        return permission in self.permissions

    @classmethod
    def from_row(cls, r):
        return cls(r["user_id"], r["username"], r["password_hash"], r["role"],
                   r["full_name"], r.get("email"), r.get("phone"), r["is_active"],
                   r["must_change_password"])


# =====================================================================
#  Pharmacy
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
    """One batch of a medicine."""

    def __init__(self, med_id, name, category, batch_no, expiry_date, quantity, price,
                 reorder_level=20, supplier_id=None, supplier=""):
        super().__init__(med_id, name, price)
        self.category = category
        self.batch_no = batch_no
        self.expiry_date = expiry_date
        self.quantity = int(quantity)
        self.reorder_level = int(reorder_level)
        self.supplier_id = supplier_id
        self.supplier = supplier or ""

    def get_price(self, quantity=1):
        return round(self.price * quantity, 2)

    def is_expired(self):
        return self.expiry_date < date.today()

    def expires_soon(self, days=EXPIRY_ALERT_DAYS):
        return not self.is_expired() and self.expiry_date <= date.today() + timedelta(days=days)

    def is_low_stock(self):
        return self.quantity <= self.reorder_level

    def status(self):
        if self.is_expired():
            return "Expired"
        if self.quantity == 0:
            return "Out of stock"
        if self.expires_soon():
            return "Expiring soon"
        if self.is_low_stock():
            return "Low stock"
        return "OK"

    def __lt__(self, other):            # sort by expiry: first-expiry-first-out
        return self.expiry_date < other.expiry_date

    def to_dict(self):
        return {"ID": self.item_id, "Medicine": self.name, "Category": self.category,
                "Batch": self.batch_no, "Expiry": str(self.expiry_date),
                "Qty": self.quantity, "Price": self.price,
                "Reorder at": self.reorder_level, "Supplier": self.supplier,
                "Status": self.status()}

    @classmethod
    def from_row(cls, r):
        return cls(r["med_id"], r["name"], r["category"], r["batch_no"],
                   r["expiry_date"], r["quantity"], r["price"], r["reorder_level"],
                   r.get("supplier_id"), r.get("supplier"))


class PrescriptionItem:
    def __init__(self, medicine_name, dosage, duration_days, instructions=""):
        self.medicine_name = medicine_name
        self.dosage = dosage
        self.duration_days = int(duration_days)
        self.instructions = instructions or ""

    @property
    def quantity(self):
        return max(1, doses_per_day(self.dosage) * self.duration_days)

    def to_tuple(self):
        return (self.medicine_name, self.dosage, self.duration_days, self.quantity,
                self.instructions)


# =====================================================================
#  Billing
# =====================================================================
class Invoice:
    def __init__(self, invoice_type, items=None, discount=0, tax_percent=0):
        self.invoice_type = invoice_type
        self.items = list(items or [])   # (description, quantity, unit_price, med_id)
        self.discount = float(discount or 0)
        self.tax_percent = float(tax_percent or 0)

    def add_item(self, description, quantity, unit_price, med_id=None):
        self.items.append((description, int(quantity), float(unit_price), med_id))

    def calculate(self):
        subtotal = round(sum(q * p for _, q, p, _ in self.items), 2)
        discount = min(self.discount, subtotal)
        taxable = subtotal - discount
        tax = round(taxable * self.tax_percent / 100, 2)
        return {"subtotal": subtotal, "discount": round(discount, 2),
                "tax_percent": self.tax_percent, "tax_amount": tax,
                "total": round(taxable + tax, 2)}

    def __add__(self, other):
        return Invoice(self.invoice_type, self.items + other.items,
                       self.discount + other.discount, self.tax_percent)
