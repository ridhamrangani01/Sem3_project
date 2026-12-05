"""
Pharmacy: inventory (batches), suppliers, purchases, alerts, dispensing
prescriptions (first-expiry-first-out), counter sales and returns.
"""

from datetime import timedelta

from medical import validators
from medical.exceptions import (DuplicateError, NotFoundError, OutOfStockError,
                                ValidationError)
from medical.models import Medicine
from medical.services import billing
from medical.services.core import audit, notify_patient
from medical.utils import EXPIRY_ALERT_DAYS, MEDICINE_CATEGORIES, today

MED_QUERY = ("SELECT m.*, s.name AS supplier FROM medicines m "
             "LEFT JOIN suppliers s ON s.supplier_id = m.supplier_id")


# =====================================================================
#  Inventory
# =====================================================================
def list_medicines(db, in_stock_only=False):
    query = MED_QUERY + (" WHERE m.quantity > 0" if in_stock_only else "")
    return [Medicine.from_row(r) for r in db.fetch_all(query + " ORDER BY m.name, m.expiry_date")]


def get_medicine(db, med_id):
    row = db.fetch_one(MED_QUERY + " WHERE m.med_id = %s", (med_id,))
    if row is None:
        raise NotFoundError(f"Medicine #{med_id} not found.")
    return Medicine.from_row(row)


def stock_by_name(db):
    """Usable (not expired) stock per medicine name -> for the doctor's list."""
    rows = db.fetch_all("SELECT name, category, SUM(quantity) AS qty, MIN(price) AS price "
                        "FROM medicines WHERE expiry_date >= CURDATE() GROUP BY name, category "
                        "ORDER BY name")
    return rows


def update_medicine(db, actor, med_id, price, reorder_level, category):
    med = get_medicine(db, med_id)
    price = validators.positive_number(price, "Price")
    if int(reorder_level) < 0:
        raise ValidationError("Reorder level cannot be negative.")
    if category not in MEDICINE_CATEGORIES:
        raise ValidationError("Invalid category.")
    db.execute("UPDATE medicines SET price=%s, reorder_level=%s, category=%s WHERE med_id=%s",
               (price, int(reorder_level), category, med_id))
    audit(db, actor, "UPDATE", "medicines", med_id, f"{med.name}: price/reorder/category")


def write_off_expired(db, actor, med_id):
    med = get_medicine(db, med_id)
    if not med.is_expired():
        raise ValidationError("Only expired batches can be written off.")
    db.execute("UPDATE medicines SET quantity = 0 WHERE med_id = %s", (med_id,))
    audit(db, actor, "UPDATE", "medicines", med_id,
          f"wrote off {med.quantity} expired units of {med.name} ({med.batch_no})")


def alerts(db):
    meds = list_medicines(db)
    totals = {}
    for m in meds:
        if not m.is_expired():
            t = totals.setdefault(m.name, {"Medicine": m.name, "Stock": 0,
                                           "Reorder level": m.reorder_level})
            t["Stock"] += m.quantity
    low = [t for t in totals.values() if t["Stock"] <= t["Reorder level"]]
    # names that have only expired batches also count as out of stock
    for m in meds:
        if m.name not in totals:
            totals[m.name] = None
            low.append({"Medicine": m.name, "Stock": 0, "Reorder level": m.reorder_level})
    expiring = [m for m in meds if m.expires_soon(EXPIRY_ALERT_DAYS) and m.quantity > 0]
    expired = [m for m in meds if m.is_expired() and m.quantity > 0]
    return {"low": sorted(low, key=lambda x: x["Stock"]), "expiring": expiring,
            "expired": expired}


# =====================================================================
#  Suppliers and purchases
# =====================================================================
def list_suppliers(db, active_only=False):
    query = "SELECT * FROM suppliers" + (" WHERE is_active = 1" if active_only else "")
    return db.fetch_all(query + " ORDER BY name")


def save_supplier(db, actor, name, phone, email, address, supplier_id=None, is_active=True):
    name = (name or "").strip()
    if len(name) < 2:
        raise ValidationError("Supplier name is required.")
    phone = validators.validate_phone(phone, required=False)
    email = validators.validate_email(email)
    if supplier_id:
        db.execute("UPDATE suppliers SET name=%s, phone=%s, email=%s, address=%s, is_active=%s "
                   "WHERE supplier_id=%s",
                   (name, phone, email, address, 1 if is_active else 0, supplier_id))
        audit(db, actor, "UPDATE", "suppliers", supplier_id, name)
        return supplier_id
    new_id = db.execute("INSERT INTO suppliers (name, phone, email, address) VALUES (%s,%s,%s,%s)",
                        (name, phone, email, address))
    audit(db, actor, "CREATE", "suppliers", new_id, name)
    return new_id


def record_purchase(db, actor, supplier_id, name, category, batch_no, expiry_date, quantity,
                    cost_price, selling_price, invoice_no="", purchase_date=None,
                    reorder_level=20):
    """Add stock. If the same medicine + batch exists, its quantity increases."""
    name = (name or "").strip()
    batch_no = (batch_no or "").strip().upper()
    if len(name) < 2 or not batch_no:
        raise ValidationError("Medicine name and batch number are required.")
    if category not in MEDICINE_CATEGORIES:
        raise ValidationError("Invalid category.")
    if int(quantity) < 1:
        raise ValidationError("Quantity must be at least 1.")
    cost_price = validators.positive_number(cost_price, "Cost price")
    selling_price = validators.positive_number(selling_price, "Selling price")
    if expiry_date <= today():
        raise ValidationError("Cannot purchase stock that is already expired.")
    if selling_price < cost_price:
        raise ValidationError("Selling price is lower than cost price.")
    with db.transaction():
        existing = db.fetch_one("SELECT * FROM medicines WHERE name = %s AND batch_no = %s",
                                (name, batch_no))
        if existing:
            if existing["expiry_date"] != expiry_date:
                raise DuplicateError(f"Batch {batch_no} of {name} already exists with expiry "
                                     f"{existing['expiry_date']}.")
            med_id = existing["med_id"]
            db.execute("UPDATE medicines SET quantity = quantity + %s, price = %s, "
                       "supplier_id = %s WHERE med_id = %s",
                       (int(quantity), selling_price, supplier_id, med_id))
        else:
            med_id = db.execute(
                "INSERT INTO medicines (name, category, batch_no, expiry_date, quantity, price, "
                "reorder_level, supplier_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (name, category, batch_no, expiry_date, int(quantity), selling_price,
                 int(reorder_level), supplier_id))
        db.execute("INSERT INTO purchases (supplier_id, med_id, quantity, cost_price, "
                   "invoice_no, purchase_date, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                   (supplier_id, med_id, int(quantity), cost_price, invoice_no,
                    purchase_date or today(), actor.username))
    audit(db, actor, "CREATE", "purchases", med_id, f"{name} {batch_no} x{quantity}")
    return med_id


def list_purchases(db, limit=500):
    return db.fetch_all(
        "SELECT pu.purchase_id, pu.purchase_date, s.name AS supplier, m.name AS medicine, "
        "m.batch_no, pu.quantity, pu.cost_price, pu.quantity * pu.cost_price AS total, "
        "pu.invoice_no, pu.created_by FROM purchases pu "
        "JOIN suppliers s ON s.supplier_id = pu.supplier_id "
        "JOIN medicines m ON m.med_id = pu.med_id "
        f"ORDER BY pu.purchase_id DESC LIMIT {int(limit)}")


# =====================================================================
#  Selling: first-expiry-first-out
# =====================================================================
def allocate(db, name, quantity):
    """Pick batches with the earliest expiry first. Returns [(Medicine, qty), ...]."""
    batches = sorted(m for m in list_medicines(db, in_stock_only=True)
                     if m.name == name and not m.is_expired())
    available = sum(m.quantity for m in batches)
    if quantity > available:
        raise OutOfStockError(name, available, quantity)
    picked, need = [], quantity
    for m in batches:
        if need == 0:
            break
        take = min(need, m.quantity)
        picked.append((m, take))
        need -= take
    return picked


def _deduct(db, med_id, qty):
    db.execute("UPDATE medicines SET quantity = quantity - %s WHERE med_id = %s AND "
                "quantity >= %s", (qty, med_id, qty))
    left = db.fetch_value("SELECT quantity FROM medicines WHERE med_id = %s", (med_id,))
    if left is None or left < 0:
        raise OutOfStockError(f"medicine #{med_id}", 0, qty)


def dispense(db, actor, presc_id, quantities, payment_mode="Cash", discount=0):
    """quantities: {prescription item_id: qty to give now}."""
    from medical.services import clinical
    presc = clinical.get_prescription(db, presc_id)
    if presc["status"] == "Dispensed":
        raise ValidationError("This prescription is already fully dispensed.")
    needed, updates = {}, []
    for item in presc["items"]:
        qty = int(quantities.get(item["item_id"], 0))
        remaining = item["quantity"] - item["dispensed_qty"]
        if qty < 0 or qty > remaining:
            raise ValidationError(f"{item['medicine_name']}: you can give 0 to {remaining}.")
        if qty == 0:
            continue
        needed[item["medicine_name"]] = needed.get(item["medicine_name"], 0) + qty
        updates.append((item["item_id"], qty))
    lines = []
    for name, qty in needed.items():
        lines += allocate(db, name, qty)
    if not lines:
        raise ValidationError("Enter a quantity for at least one medicine.")
    with db.transaction():
        for med, take in lines:
            _deduct(db, med.item_id, take)
        for item_id, qty in updates:
            db.execute("UPDATE prescription_items SET dispensed_qty = dispensed_qty + %s "
                       "WHERE item_id = %s", (qty, item_id))
        left = db.fetch_value("SELECT COALESCE(SUM(quantity - dispensed_qty), 0) FROM "
                              "prescription_items WHERE presc_id = %s", (presc_id,), 0)
        status = "Dispensed" if left == 0 else "Partially Dispensed"
        db.execute("UPDATE prescriptions SET status = %s WHERE presc_id = %s", (status, presc_id))
        items = [(f"{m.name} (Batch {m.batch_no})", take, m.price, m.item_id)
                 for m, take in lines]
        invoice_id, invoice_no = billing.create_invoice(
            db, actor, "Pharmacy", items, presc["patient_id"], discount=discount,
            payment_mode=payment_mode, presc_id=presc_id)
    audit(db, actor, "UPDATE", "prescriptions", presc_id, f"{status} -> {invoice_no}")
    if status == "Partially Dispensed":
        notify_patient(db, presc["patient_id"], "Medicines partly given",
                       "Some medicines are pending. Please collect them later.", ("In-app",))
    return invoice_id, invoice_no, status


def counter_sale(db, actor, lines, customer_name="", patient_id=None, payment_mode="Cash",
                 discount=0):
    """lines: [(medicine name, qty)] - sale without prescription."""
    if not lines:
        raise ValidationError("Add at least one medicine.")
    if not patient_id and len((customer_name or "").strip()) < 2:
        raise ValidationError("Enter the customer name or a Patient ID.")
    if patient_id and not db.fetch_one("SELECT patient_id FROM patients WHERE patient_id = %s",
                                       (patient_id,)):
        raise NotFoundError(f"Patient '{patient_id}' not found.")
    needed = {}
    for name, qty in lines:
        if int(qty) < 1:
            raise ValidationError("Quantity must be at least 1.")
        needed[name] = needed.get(name, 0) + int(qty)
    picked = []
    for name, qty in needed.items():
        picked += allocate(db, name, qty)
    with db.transaction():
        for med, take in picked:
            _deduct(db, med.item_id, take)
        items = [(f"{m.name} (Batch {m.batch_no})", take, m.price, m.item_id)
                 for m, take in picked]
        invoice_id, invoice_no = billing.create_invoice(
            db, actor, "Pharmacy", items, patient_id or None,
            customer_name=(customer_name or "").strip() or None, discount=discount,
            payment_mode=payment_mode)
    return invoice_id, invoice_no


def returnable_items(db, invoice_id):
    return db.fetch_all(
        "SELECT ii.item_id, ii.med_id, ii.description, ii.quantity, ii.unit_price, "
        "ii.quantity - COALESCE((SELECT SUM(r.quantity) FROM medicine_returns r WHERE "
        "r.invoice_id = ii.invoice_id AND r.med_id = ii.med_id), 0) AS returnable "
        "FROM invoice_items ii WHERE ii.invoice_id = %s AND ii.med_id IS NOT NULL",
        (invoice_id,))


def return_medicine(db, actor, invoice_id, med_id, quantity, reason):
    inv = billing.get_invoice(db, invoice_id)
    if inv["invoice_type"] != "Pharmacy":
        raise ValidationError("Only pharmacy bills can have returns.")
    if inv["created_at"].date() < today() - timedelta(days=30):
        raise ValidationError("Returns are accepted only within 30 days.")
    item = next((i for i in returnable_items(db, invoice_id) if i["med_id"] == med_id), None)
    if item is None:
        raise NotFoundError("This medicine is not on that bill.")
    if not 1 <= int(quantity) <= item["returnable"]:
        raise ValidationError(f"You can return 1 to {item['returnable']} units.")
    med = get_medicine(db, med_id)
    ratio = float(inv["total"]) / float(inv["subtotal"]) if float(inv["subtotal"]) else 1
    refund = round(float(item["unit_price"]) * int(quantity) * ratio, 2)
    with db.transaction():
        db.execute("INSERT INTO medicine_returns (invoice_id, med_id, quantity, refund_amount, "
                   "reason, created_by) VALUES (%s,%s,%s,%s,%s,%s)",
                   (invoice_id, med_id, int(quantity), refund, reason, actor.username))
        if not med.is_expired():
            db.execute("UPDATE medicines SET quantity = quantity + %s WHERE med_id = %s",
                       (int(quantity), med_id))
    audit(db, actor, "CREATE", "medicine_returns", inv["invoice_no"],
          f"{med.name} x{quantity}, refund {refund}")
    return refund


def list_returns(db, limit=500):
    return db.fetch_all(
        "SELECT r.return_id, r.returned_at, i.invoice_no, m.name AS medicine, r.quantity, "
        "r.refund_amount, r.reason, r.created_by FROM medicine_returns r "
        "JOIN invoices i ON i.invoice_id = r.invoice_id "
        "LEFT JOIN medicines m ON m.med_id = r.med_id "
        f"ORDER BY r.return_id DESC LIMIT {int(limit)}")
