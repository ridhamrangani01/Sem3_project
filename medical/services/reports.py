"""Numbers for dashboards and reports (uses NumPy for the series maths)."""

from datetime import date, timedelta

import numpy as np

from medical.utils import dates_back, today


def admin_summary(db):
    t = today()
    q = db.fetch_value
    return {
        "patients": q("SELECT COUNT(*) FROM patients", default=0),
        "new_patients_month": q("SELECT COUNT(*) FROM patients WHERE created_at >= %s",
                                (t.replace(day=1),), 0),
        "doctors": q("SELECT COUNT(*) FROM doctors WHERE is_active = 1", default=0),
        "today_appts": q("SELECT COUNT(*) FROM appointments WHERE appt_date = %s AND status "
                         "NOT IN ('Cancelled')", (t,), 0),
        "today_revenue": float(q("SELECT COALESCE(SUM(total),0) FROM invoices WHERE "
                                 "payment_status='Paid' AND DATE(created_at) = %s", (t,), 0)),
        "month_revenue": float(q("SELECT COALESCE(SUM(total),0) FROM invoices WHERE "
                                 "payment_status='Paid' AND created_at >= %s",
                                 (t.replace(day=1),), 0)),
        "pending_amount": float(q("SELECT COALESCE(SUM(total),0) FROM invoices WHERE "
                                  "payment_status='Pending'", default=0)),
        "admitted": q("SELECT COUNT(*) FROM admissions WHERE status='Admitted'", default=0),
    }


def daily_revenue(db, days=30):
    days_list = dates_back(days)
    rows = db.fetch_all("SELECT DATE(created_at) AS d, SUM(total) AS amount FROM invoices "
                        "WHERE payment_status='Paid' AND created_at >= %s GROUP BY DATE(created_at)",
                        (days_list[0],))
    lookup = {r["d"]: float(r["amount"]) for r in rows}
    return [(d, lookup.get(d, 0.0)) for d in days_list]


def monthly_revenue(db, months=12):
    t = today()
    keys = []
    y, m = t.year, t.month
    for _ in range(months):
        keys.append((y, m))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    keys.reverse()
    start = date(keys[0][0], keys[0][1], 1)
    rows = db.fetch_all("SELECT YEAR(created_at) AS y, MONTH(created_at) AS m, invoice_type, "
                        "SUM(total) AS amount FROM invoices WHERE payment_status='Paid' AND "
                        "created_at >= %s GROUP BY y, m, invoice_type", (start,))
    types = ("Consultation", "Lab", "Pharmacy", "Admission", "Other")
    table = np.zeros((len(types), len(keys)))           # 2D: type x month
    index = {k: i for i, k in enumerate(keys)}
    for r in rows:
        if (r["y"], r["m"]) in index:
            table[types.index(r["invoice_type"]), index[(r["y"], r["m"])]] += float(r["amount"])
    labels = [date(y, m, 1).strftime("%b %y") for y, m in keys]
    return labels, types, table


def yearly_revenue(db):
    return db.fetch_all("SELECT YEAR(created_at) AS year, COUNT(*) AS invoices, "
                        "SUM(total) AS revenue FROM invoices WHERE payment_status='Paid' "
                        "GROUP BY YEAR(created_at) ORDER BY year")


def revenue_by_type(db, date_from, date_to):
    return db.fetch_all("SELECT invoice_type AS type, COUNT(*) AS invoices, SUM(total) AS revenue "
                        "FROM invoices WHERE payment_status='Paid' AND DATE(created_at) "
                        "BETWEEN %s AND %s GROUP BY invoice_type", (date_from, date_to))


def appointments_per_doctor(db, date_from, date_to):
    return db.fetch_all(
        "SELECT d.name AS doctor, dp.name AS department, COUNT(a.appt_id) AS total, "
        "SUM(a.status='Completed') AS completed, SUM(a.status='Cancelled') AS cancelled, "
        "SUM(a.status='No Show') AS no_show FROM doctors d "
        "JOIN departments dp ON dp.dept_id = d.dept_id "
        "LEFT JOIN appointments a ON a.doctor_id = d.doctor_id AND a.appt_date BETWEEN %s AND %s "
        "GROUP BY d.doctor_id ORDER BY total DESC", (date_from, date_to))


def appointments_per_department(db, date_from, date_to):
    return db.fetch_all(
        "SELECT dp.name AS department, COUNT(a.appt_id) AS total FROM departments dp "
        "LEFT JOIN doctors d ON d.dept_id = dp.dept_id LEFT JOIN appointments a ON "
        "a.doctor_id = d.doctor_id AND a.appt_date BETWEEN %s AND %s AND a.status <> 'Cancelled' "
        "GROUP BY dp.dept_id HAVING total > 0 ORDER BY total DESC", (date_from, date_to))


def daily_appointments(db, days=30, doctor_id=None):
    days_list = dates_back(days)
    query = ("SELECT appt_date AS d, COUNT(*) AS n FROM appointments WHERE appt_date >= %s "
             "AND appt_date <= %s AND status <> 'Cancelled'")
    params = [days_list[0], days_list[-1]]
    if doctor_id:
        query += " AND doctor_id = %s"
        params.append(doctor_id)
    rows = db.fetch_all(query + " GROUP BY appt_date", tuple(params))
    lookup = {r["d"]: r["n"] for r in rows}
    return [(d, int(lookup.get(d, 0))) for d in days_list]


def medicine_sales(db, date_from, date_to):
    return db.fetch_all(
        "SELECT m.name AS medicine, SUM(ii.quantity) AS units, SUM(ii.amount) AS amount "
        "FROM invoice_items ii JOIN invoices i ON i.invoice_id = ii.invoice_id "
        "JOIN medicines m ON m.med_id = ii.med_id WHERE i.invoice_type = 'Pharmacy' AND "
        "DATE(i.created_at) BETWEEN %s AND %s GROUP BY m.name ORDER BY amount DESC",
        (date_from, date_to))


def patients_per_month(db, months=12):
    start = (today().replace(day=1) - timedelta(days=31 * (months - 1))).replace(day=1)
    rows = db.fetch_all("SELECT DATE_FORMAT(created_at, '%Y-%m') AS ym, COUNT(*) AS n "
                        "FROM patients WHERE created_at >= %s GROUP BY ym ORDER BY ym", (start,))
    return [(r["ym"], r["n"]) for r in rows]


def moving_average(values, window=7):
    """NumPy moving average for smoother trend lines."""
    arr = np.array(values, dtype=float)
    if len(arr) < window:
        return arr
    kernel = np.ones(window) / window
    smooth = np.convolve(arr, kernel, mode="valid")
    return np.concatenate((np.full(window - 1, np.nan), smooth))
