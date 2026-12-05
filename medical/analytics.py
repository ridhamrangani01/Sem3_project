"""
NumPy analysis  (Unit 9.3 - 9.5)

1D array : doctor fees, patient ages, medicine quantities
2D array : doctors x 7 week-days   (appointments count)
3D array : doctors x 4 weeks x 7 days (last 28 days)
Functions: indexing, slicing, shape, reshape, iteration (nditer),
           concatenate, array_split, where, sort, random
"""

from datetime import timedelta

import numpy as np

from medical.utils import LOW_STOCK_LIMIT, today


def fee_stats(doctors):
    """1D array of fees -> mean / min / max."""
    fees = np.array([d.fee for d in doctors], dtype=float)
    if fees.size == 0:
        return {"mean": 0, "min": 0, "max": 0}
    return {"mean": round(float(fees.mean()), 2),
            "min": float(fees.min()), "max": float(fees.max())}


def ages_array(patients):
    return np.array([p.age for p in patients], dtype=int)


def weekly_matrix(appointments, doctors):
    """
    2D array, shape = (number of doctors, 7)
    matrix[i, j] = appointments of doctor i on week-day j (Mon=0 ... Sun=6)
    """
    index = {d.doctor_id: i for i, d in enumerate(doctors)}   # dict comprehension
    matrix = np.zeros((len(doctors), 7), dtype=int)
    for a in appointments:
        if a["status"] == "Cancelled" or a["doctor_id"] not in index:
            continue
        matrix[index[a["doctor_id"]], a["appt_date"].weekday()] += 1
    return matrix


def daily_counts(appointments, days=28, end=None):
    """1D array: appointments per day for the last `days` days (oldest first)."""
    end = end or today()
    start = end - timedelta(days=days - 1)
    counts = np.zeros(days, dtype=int)
    for a in appointments:
        d = a["appt_date"]
        if start <= d <= end and a["status"] != "Cancelled":
            counts[(d - start).days] += 1
    return counts


def weeks_view(daily):
    """28 values -> reshape to 4 weeks x 7 days."""
    return daily.reshape(4, 7)


def doctor_cube(appointments, doctors):
    """
    3D array, shape = (doctors, 4 weeks, 7 days) for the last 28 days.
    cube[i] is the 4x7 calendar of doctor i.
    """
    cube = np.zeros((len(doctors), 4, 7), dtype=int)
    for i, doctor in enumerate(doctors):
        mine = [a for a in appointments if a["doctor_id"] == doctor.doctor_id]
        cube[i] = weeks_view(daily_counts(mine, 28))
    return cube


def busiest_doctors(matrix, doctors, top=5):
    """Sort doctors by total appointments (np.sort / argsort)."""
    totals = matrix.sum(axis=1)                 # row totals
    order = np.argsort(totals)[::-1]            # slicing [::-1] = descending
    return [(doctors[i].name, int(totals[i])) for i in order[:top]]


def busiest_weekday(matrix):
    if matrix.size == 0:
        return None
    column_totals = matrix.sum(axis=0)          # column totals
    return int(np.argmax(column_totals))


def low_stock_positions(medicines):
    """np.where -> positions of medicines with quantity < LOW_STOCK_LIMIT."""
    qty = np.array([m.quantity for m in medicines], dtype=int)
    return np.where(qty < LOW_STOCK_LIMIT)[0]


def sorted_prices(medicines):
    return np.sort(np.array([m.price for m in medicines], dtype=float))


def pages(items, per_page=10):
    """Split a list into pages with np.array_split."""
    if len(items) == 0:
        return [[]]
    n_pages = (len(items) + per_page - 1) // per_page
    return [list(chunk) for chunk in np.array_split(np.array(items, dtype=object), n_pages)]


def two_month_trend(appointments):
    """Join last month and this month into one array with np.concatenate."""
    this_month = daily_counts(appointments, 28)
    last_month = daily_counts(appointments, 28, end=today() - timedelta(days=28))
    return np.concatenate((last_month, this_month))


def iterate_matrix(matrix):
    """Show iteration over every cell with np.nditer -> total."""
    total = 0
    for value in np.nditer(matrix):
        total += int(value)
    return total


def demo_numbers(size=10, low=1, high=50, seed=None):
    """Random numbers for testing (np.random)."""
    rng = np.random.default_rng(seed)
    return rng.integers(low, high, size=size)
