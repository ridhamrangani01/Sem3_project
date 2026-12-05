"""
Medical Management System - Streamlit UI  (Unit 10.2)

Run:  .venv/bin/streamlit run app.py
"""

from datetime import timedelta

import matplotlib.pyplot as plt
import streamlit as st

import medical.utils as utils                     # "import ... as" style
from medical import analytics, charts, files, services
from medical.db import Database
from medical.exceptions import MedicalError
from medical.models import Doctor
from medical.utils import (BLOOD_GROUPS, GENDERS, MEDICINE_CATEGORIES,
                           SPECIALIZATIONS, WEEK_DAYS, money, today)
from medical.validators import password_strength

MAX_LOGIN_ATTEMPTS = 3
PAGES = ("Dashboard", "Patients", "Doctors", "Appointments", "Pharmacy",
         "Prescriptions", "Billing", "Reports", "Settings")
ICONS = {"Dashboard": "🏠", "Patients": "🧑", "Doctors": "👨‍⚕️",
         "Appointments": "📅", "Pharmacy": "💊", "Prescriptions": "📝",
         "Billing": "💰", "Reports": "📊", "Settings": "⚙️"}

st.set_page_config(page_title="Medical Management System", page_icon="🏥",
                   layout="wide")


# =====================================================================
#  Helpers
# =====================================================================
def get_db():
    """One database connection per browser session."""
    if "db" not in st.session_state:
        st.session_state.db = Database()
    return st.session_state.db


def username():
    return st.session_state.user.username


def patient_options(db):
    """{'P001 - Rahul Shah': 'P001', ...}  (dictionary comprehension)"""
    return {f"{p.patient_id} - {p.name}": p.patient_id
            for p in services.get_patients(db)}


def doctor_options(db):
    return {f"{d.doctor_id} - Dr. {d.name} ({d.specialization})": d.doctor_id
            for d in services.get_doctors(db)}


def show_chart(where, fig):
    """Show a Matplotlib figure, then close it to free memory."""
    where.pyplot(fig)
    plt.close(fig)


def show_table(rows, empty_text="No records found."):
    if rows:
        st.dataframe(rows, width="stretch", hide_index=True)
    else:
        st.info(empty_text)


# =====================================================================
#  Login
# =====================================================================
def login_page():
    st.title("🏥 " + utils.HOSPITAL_NAME)
    st.subheader("Medical Management System - Login")

    attempts = st.session_state.get("failed_attempts", 0)
    if attempts >= MAX_LOGIN_ATTEMPTS:
        st.error("Too many wrong attempts. Refresh the page to try again.")
        return

    with st.form("login"):
        user_name = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Login")

    if submitted:
        try:
            st.session_state.user = services.login(get_db(), user_name, password)
            st.session_state.failed_attempts = 0
            st.rerun()
        except MedicalError as e:
            st.session_state.failed_attempts = attempts + 1
            left = MAX_LOGIN_ATTEMPTS - st.session_state.failed_attempts
            st.error(f"{e.message}  ({left} attempts left)")

    st.caption("Demo logins: admin/admin123 · reception/rec123 · drmehta/doc123")


# =====================================================================
#  Dashboard
# =====================================================================
def dashboard_page(db):
    st.header("🏠 Dashboard")
    patients = services.get_patients(db)
    doctors = services.get_doctors(db)
    appts = services.get_appointments(db)
    bills = services.get_bills(db)
    medicines = services.get_medicines(db)

    todays = [a for a in appts if a["appt_date"] == today()]
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Patients", len(patients))
    c2.metric("Doctors", len(doctors))
    c3.metric("Today's appointments", len(todays))
    c4.metric("Total revenue", money(services.total_revenue(bills)))
    c5.metric("Low / expired stock",
              f"{len(services.low_stock(medicines))} / {len(services.expired(medicines))}")

    daily = analytics.daily_counts(appts, 28)
    matrix = analytics.weekly_matrix(appts, doctors)
    names = [d.name.split()[0] for d in doctors]
    show_chart(st, charts.dashboard_grid(daily, patients, analytics.ages_array(patients),
                                    names, matrix.sum(axis=1).tolist()))

    st.subheader("Today's appointments")
    show_table([{"Time": a["time_slot"], "Patient": a["patient_name"],
                 "Doctor": a["doctor_name"], "Status": a["status"]}
                for a in sorted(todays, key=lambda a: a["time_slot"])],
               "No appointments today.")


# =====================================================================
#  Patients
# =====================================================================
def patients_page(db):
    st.header("🧑 Patients")
    tab_list, tab_add, tab_edit, tab_import = st.tabs(
        ["View / Search", "Add patient", "Update / Delete", "Import from file"])

    with tab_list:
        text = st.text_input("Search by ID, name, phone or blood group")
        found = services.search_patients(db, text)
        st.caption(f"{len(found)} patient(s)")
        all_pages = analytics.pages(found, per_page=15)
        page_no = 1
        if len(all_pages) > 1:
            page_no = st.number_input("Page", 1, len(all_pages), 1)
        show_table([p.to_dict() for p in all_pages[page_no - 1]])

    with tab_add:
        with st.form("add_patient", clear_on_submit=True):
            c1, c2 = st.columns(2)
            name = c1.text_input("Full name")
            phone = c2.text_input("Phone (10 digits)")
            age = c1.number_input("Age", 0, 120, 25)
            gender = c2.selectbox("Gender", GENDERS)
            blood = c1.selectbox("Blood group", BLOOD_GROUPS)
            address = c2.text_input("Address")
            if st.form_submit_button("Add patient"):
                try:
                    p = services.add_patient(db, username(), name, age, gender,
                                             phone, blood, address)
                    st.success(f"Patient added with ID {p.patient_id} ({p.age_group()})")
                except MedicalError as e:
                    st.error(e.message)

    with tab_edit:
        options = patient_options(db)
        if not options:
            st.info("No patients yet.")
        else:
            pid = options[st.selectbox("Select patient", list(options.keys()))]
            p = services.get_patient(db, pid)
            with st.form("edit_patient"):
                c1, c2 = st.columns(2)
                name = c1.text_input("Full name", p.name)
                phone = c2.text_input("Phone", p.phone)
                age = c1.number_input("Age", 0, 120, int(p.age))
                gender = c2.selectbox("Gender", GENDERS, GENDERS.index(p.gender)
                                      if p.gender in GENDERS else 0)
                blood = c1.selectbox("Blood group", BLOOD_GROUPS,
                                     BLOOD_GROUPS.index(p.blood_group))
                address = c2.text_input("Address", p.address or "")
                save = st.form_submit_button("Save changes")
            if save:
                try:
                    services.update_patient(db, username(), pid, name=name, age=age,
                                            gender=gender, phone=phone,
                                            blood_group=blood, address=address)
                    st.success("Patient updated.")
                except MedicalError as e:
                    st.error(e.message)

            if st.session_state.user.role == "admin":
                st.divider()
                confirm = st.checkbox(f"Yes, permanently delete {p.name} ({pid}) "
                                      "and all their appointments and bills")
                if st.button("Delete patient", type="primary", disabled=not confirm):
                    services.delete_patient(db, username(), pid)
                    st.success("Patient deleted.")
                    st.rerun()

    with tab_import:
        st.write("Upload a **.txt** file. One patient per line:")
        st.code("name,age,gender,phone,blood_group,address\n"
                "Rahul Shah,25,Male,9876543210,B+,Ahmedabad")
        uploaded = st.file_uploader("Patients file", type=["txt"])
        if uploaded and st.button("Import"):
            added, errors = services.import_patients(
                db, username(), uploaded.read().decode("utf-8"))
            st.success(f"Imported {len(added)} patient(s).")
            for err in errors:
                st.warning(err)


# =====================================================================
#  Doctors
# =====================================================================
def doctors_page(db):
    st.header("👨‍⚕️ Doctors")
    doctors = services.get_doctors(db)
    tab_list, tab_add, tab_schedule = st.tabs(["Doctors", "Add doctor", "Schedule"])

    with tab_list:
        specs = ["All"] + services.all_specializations(doctors)
        choice = st.selectbox("Specialization", specs)
        shown = doctors if choice == "All" else services.doctors_by_specialization(
            doctors, choice)
        show_table([d.to_dict() for d in shown])
        stats = analytics.fee_stats(doctors)
        c1, c2, c3 = st.columns(3)
        c1.metric("Average fee", money(stats["mean"]))
        c2.metric("Lowest fee", money(stats["min"]))
        c3.metric("Highest fee", money(stats["max"]))

        if st.session_state.user.role == "admin" and doctors:
            with st.expander("Delete a doctor"):
                opts = doctor_options(db)
                did = opts[st.selectbox("Doctor", list(opts.keys()), key="del_doc")]
                if st.checkbox("Also deletes their appointments. Are you sure?"):
                    if st.button("Delete doctor", type="primary"):
                        services.delete_doctor(db, username(), did)
                        st.rerun()

    with tab_add:
        with st.form("add_doctor", clear_on_submit=True):
            c1, c2 = st.columns(2)
            name = c1.text_input("Full name (without 'Dr.')")
            spec = c2.selectbox("Specialization", SPECIALIZATIONS)
            fee = c1.number_input("Consultation fee (Rs.)", 0, 10000, 500, step=50)
            phone = c2.text_input("Phone (optional)")
            days = st.multiselect("Working days", WEEK_DAYS, list(WEEK_DAYS[:5]))
            if st.form_submit_button("Add doctor"):
                try:
                    d = services.add_doctor(db, username(), name, spec, fee, days, phone)
                    st.success(f"Added {d.display_info()} as {d.doctor_id}")
                except MedicalError as e:
                    st.error(e.message)

    with tab_schedule:
        appts = services.get_appointments(db)
        matrix = analytics.weekly_matrix(appts, doctors)
        show_chart(st, charts.weekday_heatmap(matrix, [d.name for d in doctors]))
        st.write("**Busiest doctors:**")
        for name, total in analytics.busiest_doctors(matrix, doctors):
            st.write(f"- Dr. {name}: {total} appointments")
        day = analytics.busiest_weekday(matrix)
        if day is not None:
            st.write(f"**Busiest day of the week:** {WEEK_DAYS[day]}")


# =====================================================================
#  Appointments
# =====================================================================
def appointments_page(db):
    st.header("📅 Appointments")
    tab_book, tab_list = st.tabs(["Book appointment", "View / Update"])

    with tab_book:
        p_opts, d_opts = patient_options(db), doctor_options(db)
        if not p_opts or not d_opts:
            st.info("Add patients and doctors first.")
        else:
            c1, c2 = st.columns(2)
            pid = p_opts[c1.selectbox("Patient", list(p_opts.keys()))]
            did = d_opts[c2.selectbox("Doctor", list(d_opts.keys()))]
            appt_date = c1.date_input("Date", today(), min_value=today())
            doctor = services.get_doctor(db, did)
            if not doctor.is_available_on(appt_date):
                st.warning(f"Dr. {doctor.name} works only on: {doctor.days_as_text()}")
            slots = services.free_slots(db, did, appt_date)
            if slots:
                slot = c2.selectbox("Free time slots", slots)
                if st.button("Book appointment", type="primary"):
                    try:
                        appt_id = services.book_appointment(db, username(), pid, did,
                                                            appt_date, slot)
                        st.success(f"Appointment #{appt_id} booked for {appt_date} "
                                   f"at {slot}.")
                    except MedicalError as e:
                        st.error(e.message)
            else:
                st.error("No free slots on this day.")

    with tab_list:
        c1, c2, c3 = st.columns(3)
        only_today = c1.checkbox("Only today", True)
        status = c2.selectbox("Status", ["All", "Booked", "Completed", "Cancelled"])
        doctor_id = None
        if st.session_state.user.role == "doctor":
            doctor_id = st.session_state.user.doctor_id
            c3.write(f"Showing your appointments ({doctor_id})")
        appts = services.get_appointments(
            db, on_date=today() if only_today else None, doctor_id=doctor_id,
            status=None if status == "All" else status)
        show_table([{"#": a["appt_id"], "Date": str(a["appt_date"]),
                     "Time": a["time_slot"], "Patient": a["patient_name"],
                     "Doctor": a["doctor_name"], "Status": a["status"]}
                    for a in appts[:200]])

        booked = [a for a in appts if a["status"] == "Booked"]
        if booked:
            st.subheader("Update status")
            opts = {f"#{a['appt_id']} {a['appt_date']} {a['time_slot']} - "
                    f"{a['patient_name']}": a["appt_id"] for a in booked}
            appt_id = opts[st.selectbox("Appointment", list(opts.keys()))]
            b1, b2 = st.columns(2)
            if b1.button("✔ Mark completed"):
                services.set_appointment_status(db, username(), appt_id, "Completed")
                st.rerun()
            if b2.button("✖ Cancel appointment"):
                services.set_appointment_status(db, username(), appt_id, "Cancelled")
                st.rerun()


# =====================================================================
#  Pharmacy
# =====================================================================
def pharmacy_page(db):
    st.header("💊 Pharmacy")
    medicines = services.get_medicines(db)

    low, old = services.low_stock(medicines), services.expired(medicines)
    if low:
        st.warning("Low stock: " + ", ".join(f"{m.name} ({m.quantity})" for m in low))
    if old:
        st.error("Expired: " + ", ".join(m.name for m in old))

    tab_stock, tab_add, tab_restock = st.tabs(["Stock", "Add medicine", "Restock"])
    with tab_stock:
        show_table([m.to_dict() for m in medicines])

    with tab_add:
        with st.form("add_med", clear_on_submit=True):
            c1, c2 = st.columns(2)
            name = c1.text_input("Medicine name")
            category = c2.selectbox("Category", MEDICINE_CATEGORIES)
            price = c1.number_input("Price per unit (Rs.)", 0.0, 100000.0, 10.0)
            qty = c2.number_input("Quantity", 0, 100000, 50)
            expiry = c1.date_input("Expiry date", today() + timedelta(days=365))
            if st.form_submit_button("Add medicine"):
                try:
                    med_id = services.add_medicine(db, username(), name, category,
                                                   price, qty, expiry)
                    st.success(f"Added as {med_id}")
                except MedicalError as e:
                    st.error(e.message)

    with tab_restock:
        if medicines:
            opts = {f"{m.item_id} - {m.name} (now {m.quantity})": m.item_id
                    for m in medicines}
            med_id = opts[st.selectbox("Medicine", list(opts.keys()))]
            extra = st.number_input("Add quantity", 1, 100000, 50)
            if st.button("Restock"):
                services.restock_medicine(db, username(), med_id, extra)
                st.rerun()


# =====================================================================
#  Prescriptions
# =====================================================================
def prescriptions_page(db):
    st.header("📝 Prescriptions")
    tab_write, tab_view = st.tabs(["Write prescription", "Old prescriptions"])

    if "rx_items" not in st.session_state:
        st.session_state.rx_items = []            # list of (name, dosage, days)

    with tab_write:
        p_opts, d_opts = patient_options(db), doctor_options(db)
        if not p_opts or not d_opts:
            st.info("Add patients and doctors first.")
        else:
            c1, c2 = st.columns(2)
            pid = p_opts[c1.selectbox("Patient", list(p_opts.keys()), key="rx_p")]
            d_keys = list(d_opts.keys())
            my_id = st.session_state.user.doctor_id
            default = d_keys.index(next(k for k in d_keys if d_opts[k] == my_id)) \
                if my_id in d_opts.values() else 0
            did = d_opts[c2.selectbox("Doctor", d_keys, default, key="rx_d")]

            med_names = [m.name for m in services.get_medicines(db)] or ["(type below)"]
            a, b, c, d = st.columns([3, 2, 1, 1])
            med = a.selectbox("Medicine", med_names)
            dosage = b.selectbox("Dosage", ["1-0-1", "1-1-1", "1-0-0", "0-0-1",
                                            "As needed"])
            days = c.number_input("Days", 1, 90, 5)
            d.write("")
            if d.button("➕ Add"):
                st.session_state.rx_items.append((med, dosage, int(days)))

            for i, (name, dose, n) in enumerate(st.session_state.rx_items, start=1):
                st.write(f"{i}. **{name}** — {dose} for {n} days")
            if st.session_state.rx_items and st.button("Remove last"):
                st.session_state.rx_items.pop()
                st.rerun()

            notes = st.text_area("Notes / advice")
            if st.button("💾 Save prescription", type="primary"):
                try:
                    path = services.create_prescription(
                        db, username(), pid, did, st.session_state.rx_items, notes)
                    st.session_state.rx_items = []
                    st.success(f"Saved to {path}")
                    st.code(files.read_text_file(path))
                except MedicalError as e:
                    st.error(e.message)

    with tab_view:
        p_opts = patient_options(db)
        if p_opts:
            pid = p_opts[st.selectbox("Patient", list(p_opts.keys()), key="rx_view")]
            rows = services.get_prescriptions(db, pid)
            if not rows:
                st.info("No prescriptions for this patient.")
            for row in rows:
                with st.expander(f"{row['created_on']} — Dr. {row['doctor_name']}"):
                    try:
                        text = files.read_text_file(row["file_path"])
                        st.code(text)
                        st.download_button("Download", text,
                                           file_name=row["file_path"].split("/")[-1],
                                           key=f"rx{row['presc_id']}")
                    except MedicalError as e:
                        st.error(e.message)


# =====================================================================
#  Billing
# =====================================================================
def billing_page(db):
    st.header("💰 Billing")
    tab_new, tab_old = st.tabs(["New bill", "All bills"])
    if "bill_items" not in st.session_state:
        st.session_state.bill_items = []          # list of (med_id, name, qty)

    with tab_new:
        p_opts = patient_options(db)
        if not p_opts:
            st.info("Add patients first.")
        else:
            c1, c2 = st.columns(2)
            pid = p_opts[c1.selectbox("Patient", list(p_opts.keys()), key="bill_p")]
            d_opts = {"(no consultation)": None}
            d_opts.update(doctor_options(db))
            did = d_opts[c2.selectbox("Doctor fee", list(d_opts.keys()))]
            room_days = c1.number_input("Room days", 0, 365, 0)

            medicines = [m for m in services.get_medicines(db) if not m.is_expired()]
            if medicines:
                opts = {f"{m.name} - {money(m.price)} (stock {m.quantity})": m
                        for m in medicines}
                a, b, c = st.columns([4, 1, 1])
                med = opts[a.selectbox("Medicine", list(opts.keys()))]
                qty = b.number_input("Qty", 1, 1000, 1)
                c.write("")
                if c.button("➕ Add", key="bill_add"):
                    st.session_state.bill_items.append((med.item_id, med.name, int(qty)))
            for i, (_, name, qty) in enumerate(st.session_state.bill_items, start=1):
                st.write(f"{i}. {name} × {qty}")
            if st.session_state.bill_items and st.button("Clear medicines"):
                st.session_state.bill_items = []
                st.rerun()

            if st.button("🧾 Generate bill", type="primary"):
                try:
                    items = [(m, q) for m, _, q in st.session_state.bill_items]
                    bill_id, path, c = services.create_bill(
                        db, username(), pid, did, items, room_days, utils.HOSPITAL_NAME)
                    st.session_state.bill_items = []
                    st.success(f"Bill #{bill_id} created. Total: {money(c['total'])}")
                    text = files.read_text_file(path)
                    st.code(text)
                    st.download_button("Download bill", text,
                                       file_name=path.split("/")[-1])
                except MedicalError as e:
                    st.error(e.message)

    with tab_old:
        bills = services.get_bills(db)
        st.metric("Total revenue", money(services.total_revenue(bills)))
        show_table([{"Bill #": b["bill_id"], "Date": str(b["bill_date"]),
                     "Patient": b["patient_name"], "Doctor": float(b["doctor_fee"]),
                     "Medicines": float(b["medicine_cost"]),
                     "Room": float(b["room_charges"]),
                     "Discount": float(b["discount"]), "Total": float(b["total"])}
                    for b in bills[:300]])


# =====================================================================
#  Reports
# =====================================================================
def reports_page(db):
    st.header("📊 Reports")
    patients = services.get_patients(db)
    doctors = services.get_doctors(db)
    appts = services.get_appointments(db)
    bills = services.get_bills(db)

    c1, c2 = st.columns(2)
    show_chart(c1, charts.blood_group_pie(patients))
    show_chart(c2, charts.gender_pie(patients))

    c1, c2 = st.columns(2)
    show_chart(c1, charts.age_histogram(analytics.ages_array(patients)))
    show_chart(c2, charts.age_vs_bill_scatter(bills[:300]))

    trend = analytics.two_month_trend(appts)
    show_chart(st, charts.appointments_line(trend, "Appointments - last 56 days"))

    dates = [today() - timedelta(days=i) for i in range(29, -1, -1)]
    per_day = {d: 0.0 for d in dates}
    for b in bills:
        if b["bill_date"] in per_day:
            per_day[b["bill_date"]] += float(b["total"])
    show_chart(st, charts.revenue_area(dates, list(per_day.values())))

    matrix = analytics.weekly_matrix(appts, doctors)
    names = [d.name for d in doctors]
    show_chart(st, charts.patients_per_doctor_bar(names, matrix.sum(axis=1).tolist()))

    with st.expander("NumPy details"):
        daily = analytics.daily_counts(appts, 28)
        cube = analytics.doctor_cube(appts, doctors)
        st.write(f"1D daily array shape: `{daily.shape}` → reshaped to "
                 f"`{analytics.weeks_view(daily).shape}` (weeks × days)")
        st.write(analytics.weeks_view(daily))
        st.write(f"3D doctor cube shape: `{cube.shape}` (doctors × weeks × days)")
        st.write(f"Total appointments in 2D matrix (nditer): "
                 f"{analytics.iterate_matrix(matrix)}")

    st.subheader("Save monthly report")
    if st.button("Save report as .txt"):
        month = today().strftime("%Y_%m")
        this_month = [b for b in bills if b["bill_date"].strftime("%Y_%m") == month]
        lines = [f"{utils.HOSPITAL_NAME} - Report for {today():%B %Y}\n",
                 "=" * 45 + "\n",
                 f"Total patients      : {len(patients)}\n",
                 f"Total doctors       : {len(doctors)}\n",
                 f"Bills this month    : {len(this_month)}\n",
                 f"Revenue this month  : {money(services.total_revenue(this_month))}\n",
                 f"Generated on        : {utils.now_str()}\n"]
        path = files.save_report(month, lines)
        files.log_action(username(), f"Saved report {path}")
        st.success(f"Saved to {path}")
        st.code("".join(lines))


# =====================================================================
#  Settings
# =====================================================================
def settings_page(db):
    st.header("⚙️ Settings")
    tab_backup, tab_log, tab_users, tab_about = st.tabs(
        ["Backup", "Activity log", "Users", "About"])

    with tab_backup:
        st.write(f"App folder (`os.getcwd()`): `{files.app_folder()}`")
        if st.button("📦 Create backup now"):
            stamp = services.backup_all(db, username())
            st.success(f"Backup saved in backup/{stamp}/")
        backups = files.list_backups()
        if backups:
            choice = st.selectbox("Backups", backups)
            st.write("Files:", ", ".join(files.list_files(f"backup/{choice}")))
            if st.button("Delete this backup"):
                files.delete_backup(choice)
                files.log_action(username(), f"Deleted backup {choice}")
                st.rerun()

    with tab_log:
        st.write("Log viewer: 25 lines per page (uses `seek()` and `tell()`).")
        if "log_positions" not in st.session_state:
            st.session_state.log_positions = [0]
        position = st.session_state.log_positions[-1]
        lines, next_pos = files.read_log_page(position)
        st.code("".join(lines) or "Log is empty.")
        b1, b2 = st.columns(2)
        if b1.button("⬅ Previous", disabled=len(st.session_state.log_positions) == 1):
            st.session_state.log_positions.pop()
            st.rerun()
        if b2.button("Next ➡", disabled=next_pos is None) and next_pos is not None:
            st.session_state.log_positions.append(next_pos)
            st.rerun()

    with tab_users:
        show_table(services.get_users(db))
        with st.form("add_user", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            new_user = c1.text_input("Username")
            new_pass = c2.text_input("Password", type="password")
            role = c3.selectbox("Role", ["receptionist", "doctor", "admin"])
            d_opts = {"(none)": None}
            d_opts.update(doctor_options(db))
            linked = d_opts[st.selectbox("Linked doctor (for doctor role)",
                                         list(d_opts.keys()))]
            if st.form_submit_button("Add user"):
                try:
                    services.add_user(db, username(), new_user, new_pass, role, linked)
                    st.success(f"User added. Password strength: "
                               f"{password_strength(new_pass)}")
                except MedicalError as e:
                    st.error(e.message)

    with tab_about:
        st.write("**Class hierarchy (Method Resolution Order):**")
        st.code(" -> ".join(c.__name__ for c in Doctor.mro()))
        st.write("Folders created with `os.mkdir()`:", ", ".join(files.FOLDERS))


# =====================================================================
#  Main
# =====================================================================
def main():
    try:
        utils.read_config()
        files.create_folders()
        db = get_db()
    except MedicalError as e:
        st.error(e.message)
        st.info("Start MySQL in XAMPP, then run `python setup_db.py` once.")
        return

    if "user" not in st.session_state:
        login_page()
        return

    user = st.session_state.user
    st.sidebar.title("🏥 " + utils.HOSPITAL_NAME)
    st.sidebar.write(f"Logged in as **{user.username}** ({user.role})")
    allowed = [p for p in PAGES if user.can_access(p)]
    page = st.sidebar.radio("Menu", allowed, format_func=lambda p: f"{ICONS[p]} {p}")
    if st.sidebar.button("Logout"):
        files.log_action(user.username, "Logged out")
        for key in ("user", "rx_items", "bill_items", "log_positions"):
            st.session_state.pop(key, None)
        st.rerun()

    page_functions = {
        "Dashboard": dashboard_page, "Patients": patients_page,
        "Doctors": doctors_page, "Appointments": appointments_page,
        "Pharmacy": pharmacy_page, "Prescriptions": prescriptions_page,
        "Billing": billing_page, "Reports": reports_page,
        "Settings": settings_page,
    }
    try:
        page_functions[page](db)
    except MedicalError as e:
        st.error(e.message)


main()
