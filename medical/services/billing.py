"""
Invoices for consultations, lab tests, pharmacy and admissions.
Payment modes: Cash / UPI / Card at the counter, Online (demo gateway) by patients,
or Pending (pay later).
"""

import secrets

from medical import validators
from medical.exceptions import NotFoundError, PermissionDeniedError, ValidationError
from medical.models import Invoice
from medical.services.core import audit, get_settings, notify_patient, tax_percent
from medical.utils import today


def next_invoice_no(db):
    prefix = f"{get_settings(db).get('invoice_prefix', 'INV') or 'INV'}-{today().year}-"
    last = db.fetch_value("SELECT MAX(invoice_no) FROM invoices WHERE invoice_no LIKE %s",
                          (prefix + "%",))
    number = int(last[len(prefix):]) + 1 if last else 1
    return f"{prefix}{number:05d}"


def create_invoice(db, actor, invoice_type, items, patient_id=None, customer_name=None,
                   discount=0, payment_mode="Cash", presc_id=None, admission_id=None):
    """items: list of (description, quantity, unit_price, med_id or None)"""
    if not items:
        raise ValidationError("The bill has no items.")
    if payment_mode not in ("Cash", "UPI", "Card", "Pending"):
        raise ValidationError("Invalid payment mode.")
    discount = validators.positive_number(discount or 0, "Discount", allow_zero=True)
    invoice = Invoice(invoice_type, discount=discount, tax_percent=tax_percent(db))
    for desc, qty, price, med_id in items:
        if int(qty) < 1:
            raise ValidationError(f"Quantity for {desc} must be at least 1.")
        invoice.add_item(desc, qty, price, med_id)
    c = invoice.calculate()
    if discount > c["subtotal"]:
        raise ValidationError("Discount cannot be more than the subtotal.")
    status = "Pending" if payment_mode == "Pending" else "Paid"
    with db.transaction():
        invoice_no = next_invoice_no(db)
        invoice_id = db.execute(
            "INSERT INTO invoices (invoice_no, patient_id, customer_name, invoice_type, "
            "presc_id, admission_id, subtotal, discount, tax_percent, tax_amount, total, "
            "payment_mode, payment_status, created_by) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (invoice_no, patient_id, customer_name, invoice_type, presc_id, admission_id,
             c["subtotal"], c["discount"], c["tax_percent"], c["tax_amount"], c["total"],
             payment_mode, status, actor.username))
        for desc, qty, price, med_id in invoice.items:
            db.execute("INSERT INTO invoice_items (invoice_id, description, med_id, quantity, "
                       "unit_price, amount) VALUES (%s,%s,%s,%s,%s,%s)",
                       (invoice_id, desc[:150], med_id, qty, price, round(qty * price, 2)))
    audit(db, actor, "CREATE", "invoices", invoice_no,
          f"{invoice_type} {c['total']:.2f} ({payment_mode})")
    if patient_id:
        msg = (f"Invoice {invoice_no}: Rs. {c['total']:.2f} "
               + ("paid. Thank you!" if status == "Paid" else "is pending. You can pay online."))
        notify_patient(db, patient_id, "New bill", msg, ("In-app",))
    return invoice_id, invoice_no


def unbilled_items(db, patient_id):
    consults = db.fetch_all(
        "SELECT a.appt_id, a.appt_date, a.time_slot, d.name AS doctor_name, d.fee "
        "FROM appointments a JOIN doctors d ON d.doctor_id = a.doctor_id "
        "WHERE a.patient_id = %s AND a.invoice_id IS NULL AND a.is_follow_up = 0 "
        "AND a.status IN ('Waiting','With Doctor','Completed') ORDER BY a.appt_date",
        (patient_id,))
    labs = db.fetch_all(
        "SELECT lo.order_id, lt.name AS test_name, lt.price, lo.ordered_at "
        "FROM lab_orders lo JOIN lab_tests lt ON lt.test_id = lo.test_id "
        "WHERE lo.patient_id = %s AND lo.invoice_id IS NULL ORDER BY lo.order_id",
        (patient_id,))
    return consults, labs


def bill_patient(db, actor, patient_id, appt_ids, lab_order_ids, extra_items, discount,
                 payment_mode):
    """Reception billing: consultation fees + lab charges + other charges."""
    consults, labs = unbilled_items(db, patient_id)
    consults = [c for c in consults if c["appt_id"] in appt_ids]
    labs = [l for l in labs if l["order_id"] in lab_order_ids]
    items = [(f"Consultation - Dr. {c['doctor_name']} ({c['appt_date']})", 1,
              float(c["fee"]), None) for c in consults]
    items += [(f"Lab test - {l['test_name']}", 1, float(l["price"]), None) for l in labs]
    for desc, amount in extra_items:
        if desc.strip() and float(amount) > 0:
            items.append((desc.strip(), 1, float(amount), None))
    kind = "Consultation" if consults else ("Lab" if labs else "Other")
    with db.transaction():
        invoice_id, invoice_no = create_invoice(db, actor, kind, items, patient_id,
                                                discount=discount, payment_mode=payment_mode)
        for c in consults:
            db.execute("UPDATE appointments SET invoice_id = %s WHERE appt_id = %s",
                       (invoice_id, c["appt_id"]))
        for l in labs:
            db.execute("UPDATE lab_orders SET invoice_id = %s WHERE order_id = %s",
                       (invoice_id, l["order_id"]))
    return invoice_id, invoice_no


def get_invoice(db, invoice_id):
    inv = db.fetch_one("SELECT i.*, p.name AS patient_name FROM invoices i LEFT JOIN "
                       "patients p ON p.patient_id = i.patient_id WHERE i.invoice_id = %s",
                       (invoice_id,))
    if inv is None:
        raise NotFoundError(f"Invoice {invoice_id} not found.")
    inv["items"] = db.fetch_all("SELECT * FROM invoice_items WHERE invoice_id = %s "
                                "ORDER BY item_id", (invoice_id,))
    return inv


def list_invoices(db, patient_id=None, invoice_type=None, status=None, date_from=None,
                  date_to=None, limit=2000):
    query = ("SELECT i.*, p.name AS patient_name FROM invoices i LEFT JOIN patients p "
             "ON p.patient_id = i.patient_id WHERE 1=1")
    params = []
    for column, value in (("i.patient_id", patient_id), ("i.invoice_type", invoice_type),
                          ("i.payment_status", status)):
        if value:
            query += f" AND {column} = %s"
            params.append(value)
    if date_from:
        query += " AND DATE(i.created_at) >= %s"
        params.append(date_from)
    if date_to:
        query += " AND DATE(i.created_at) <= %s"
        params.append(date_to)
    query += f" ORDER BY i.invoice_id DESC LIMIT {int(limit)}"
    return db.fetch_all(query, tuple(params))


def collect_payment(db, actor, invoice_id, mode):
    inv = get_invoice(db, invoice_id)
    if inv["payment_status"] == "Paid":
        raise ValidationError("This invoice is already paid.")
    if mode not in ("Cash", "UPI", "Card"):
        raise ValidationError("Invalid payment mode.")
    db.execute("UPDATE invoices SET payment_status='Paid', payment_mode=%s WHERE invoice_id=%s",
               (mode, invoice_id))
    audit(db, actor, "UPDATE", "invoices", inv["invoice_no"], f"payment collected ({mode})")


def pay_online(db, actor, invoice_id, method):
    """DEMO payment gateway (works like Razorpay test mode, no real money)."""
    inv = get_invoice(db, invoice_id)
    if actor.role == "patient" and inv["patient_id"] != actor.patient_id:
        raise PermissionDeniedError("This bill does not belong to you.")
    if inv["payment_status"] == "Paid":
        raise ValidationError("This invoice is already paid.")
    ref = f"pay_DEMO{secrets.token_hex(6).upper()}"
    db.execute("UPDATE invoices SET payment_status='Paid', payment_mode='Online', "
               "transaction_ref=%s WHERE invoice_id=%s", (ref, invoice_id))
    audit(db, actor, "UPDATE", "invoices", inv["invoice_no"], f"paid online via {method}: {ref}")
    notify_patient(db, inv["patient_id"], "Payment successful",
                   f"Rs. {float(inv['total']):.2f} received for {inv['invoice_no']}. Ref {ref}.",
                   ("In-app", "Email"))
    return ref
