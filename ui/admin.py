"""Super Admin screens."""

from datetime import timedelta

import streamlit as st

from medical import branding, charts, exports, files, pdfs
from medical.services import (auth, backup, communication, core, hospital, pharmacy,
                              reports)
from medical.utils import AUDIENCES, STAFF_ROLES, WEEK_DAYS, make_slots, money, today
from ui.common import (chart, data_table, db, dark, flash, money_cols, run, settings,
                       user)


# =====================================================================
#  Dashboard
# =====================================================================
def dashboard():
    st.header("📊 Hospital Dashboard")
    s = reports.admin_summary(db())
    al = pharmacy.alerts(db())
    c = st.columns(4)
    c[0].metric("Total patients", s["patients"], f"+{s['new_patients_month']} this month")
    c[1].metric("Active doctors", s["doctors"])
    c[2].metric("Today's appointments", s["today_appts"])
    c[3].metric("Today's revenue", money(s["today_revenue"]))
    c = st.columns(4)
    c[0].metric("Revenue this month", money(s["month_revenue"]))
    c[1].metric("Pending payments", money(s["pending_amount"]))
    c[2].metric("Low-stock medicines", len(al["low"]))
    c[3].metric("Admitted patients", s["admitted"])

    rev = reports.daily_revenue(db(), 30)
    values = [v for _, v in rev]
    left, right = st.columns(2)
    chart(charts.line([d.strftime("%d %b") for d, _ in rev], values, "Revenue - last 30 days",
                      "Rs.", dark(), reports.moving_average(values)), left)
    appts = reports.daily_appointments(db(), 30)
    chart(charts.bar([d.strftime("%d") for d, _ in appts], [n for _, n in appts],
                     "Appointments - last 30 days", dark=dark(), color=1), right)

    f, t = today() - timedelta(days=30), today()
    left, right = st.columns(2)
    dept = reports.appointments_per_department(db(), f, t)
    chart(charts.pie([d["department"] for d in dept], [d["total"] for d in dept],
                     "Appointments by department (30 days)", dark()), left)
    low = al["low"][:10]
    chart(charts.bar([x["Medicine"] for x in low], [x["Stock"] for x in low],
                     "Low-stock medicines (units left)", dark=dark(), horizontal=True,
                     color=4), right)

    left, right = st.columns(2)
    labels, types, table = reports.monthly_revenue(db(), 12)
    chart(charts.stacked_area(labels, types, table, "Monthly revenue by type", dark()), left)
    pm = reports.patients_per_month(db(), 12)
    chart(charts.bar([m for m, _ in pm], [n for _, n in pm], "New patients per month",
                     dark=dark(), color=3), right)


# =====================================================================
#  Users
# =====================================================================
def users_page():
    st.header("👥 User Management")
    tab_list, tab_add, tab_edit = st.tabs(["All users", "Add staff user", "Edit / Block / Reset"])
    with tab_list:
        rows = auth.list_users(db())
        for r in rows:
            r["status"] = "Active" if r.pop("is_active") else "Blocked"
            r["linked"] = r.pop("doctor_id") or r.pop("patient_id") or ""
            r.pop("patient_id", None)
        data_table(rows, "users", filters=("role", "status"), export_name="Users")

    with tab_add:
        st.caption("Patients register themselves or at reception. Doctors also need a "
                   "doctor profile — create it in **Doctors & Schedules** after adding the login.")
        with st.form("add_user", clear_on_submit=True):
            c1, c2 = st.columns(2)
            full_name = c1.text_input("Full name *")
            role = c2.selectbox("Role *", [r for r in STAFF_ROLES if r != "admin"] + ["admin"])
            username = c1.text_input("Username *")
            password = c2.text_input("Temporary password *", type="password",
                                     help="At least 6 characters with letters and numbers. "
                                          "The user must change it at first login.")
            email = c1.text_input("Email")
            phone = c2.text_input("Phone (10 digits)")
            if st.form_submit_button("Create user", type="primary"):
                run(lambda: auth.create_user(db(), user(), username, password, role, full_name,
                                             email, phone),
                    lambda uid: f"User '{username}' created (ID {uid}).")

    with tab_edit:
        rows = auth.list_users(db())
        options = {f"{r['full_name']} · {r['username']} ({r['role']})"
                   f"{'' if r['is_active'] else ' · BLOCKED'}": r for r in rows}
        choice = st.selectbox("Select user", list(options.keys()))
        r = options[choice]
        with st.form("edit_user"):
            c1, c2, c3 = st.columns(3)
            full_name = c1.text_input("Full name", r["full_name"])
            email = c2.text_input("Email", r["email"] or "")
            phone = c3.text_input("Phone", r["phone"] or "")
            if st.form_submit_button("Save changes"):
                run(lambda: auth.update_user(db(), user(), r["user_id"], full_name, email, phone),
                    "User updated.")
        c1, c2 = st.columns(2)
        if r["is_active"]:
            if c1.button("🚫 Block user", key="block"):
                run(lambda: auth.set_user_active(db(), user(), r["user_id"], False),
                    f"{r['username']} is blocked and cannot log in.")
        else:
            if c1.button("✅ Unblock user", key="unblock"):
                run(lambda: auth.set_user_active(db(), user(), r["user_id"], True),
                    f"{r['username']} can log in again.")
        if c2.button("🔑 Reset password", key="reset"):
            temp = run(lambda: auth.reset_password(db(), user(), r["user_id"]), rerun=False)
            if temp:
                st.success(f"Temporary password for **{r['username']}**: `{temp}`  \n"
                           "Give it to the user. They must change it at the next login.")


# =====================================================================
#  Roles & permissions
# =====================================================================
def permissions_page():
    st.header("🛡️ Roles & Permissions")
    st.caption("Choose which screens each role can open. Changes apply on the next page load.")
    role = st.radio("Role", ["admin", "doctor", "receptionist", "pharmacist", "patient"],
                    index=2, horizontal=True)
    if not role:
        return
    current = auth.role_permissions(db(), role)
    options = [(k, label) for k, (label, roles, _) in auth.PERMISSIONS.items() if role in roles]
    with st.form(f"perm_{role}"):
        chosen = []
        cols = st.columns(3)
        for i, (key, label) in enumerate(options):
            locked = role == "admin" and key in ("users", "permissions")
            if cols[i % 3].checkbox(label, key in current or locked, key=f"p_{role}_{key}",
                                    disabled=locked):
                chosen.append(key)
        if st.form_submit_button("Save permissions", type="primary"):
            run(lambda: auth.set_role_permissions(db(), user(), role, chosen),
                f"Permissions saved for {role}.")


# =====================================================================
#  Departments
# =====================================================================
def departments_page():
    st.header("🏥 Departments")
    rows = hospital.list_departments(db())
    table = [{"ID": r["dept_id"], "Department": r["name"], "Description": r["description"],
              "Doctors": r["doctors"], "Active": "Yes" if r["is_active"] else "No"} for r in rows]
    data_table(table, "depts", search=False)
    c1, c2 = st.columns(2)
    with c1.form("add_dept", clear_on_submit=True):
        st.subheader("Add department")
        name = st.text_input("Name *")
        desc = st.text_input("Description")
        if st.form_submit_button("Add", type="primary"):
            run(lambda: hospital.save_department(db(), user(), name, desc), f"{name} added.")
    if rows:
        with c2.container(border=True):
            st.subheader("Edit department")
            opts = {r["name"]: r for r in rows}
            r = opts[st.selectbox("Department", list(opts.keys()))]
            with st.form("edit_dept"):
                name = st.text_input("Name", r["name"])
                desc = st.text_input("Description", r["description"] or "")
                active = st.checkbox("Active (shown for booking)", bool(r["is_active"]))
                if st.form_submit_button("Save"):
                    run(lambda: hospital.save_department(db(), user(), name, desc, r["dept_id"],
                                                         active), "Department saved.")


# =====================================================================
#  Doctors & schedules
# =====================================================================
def _time_options():
    return make_slots("06:00", "23:30", 30)


def doctors_page():
    st.header("🩺 Doctors & Schedules")
    depts = hospital.list_departments(db(), active_only=True)
    dept_opts = {d["name"]: d["dept_id"] for d in depts}
    tab_list, tab_add, tab_edit = st.tabs(["Doctors", "Add doctor profile", "Edit / schedule"])
    with tab_list:
        rows = [d.to_dict() for d in hospital.list_doctors(db())]
        ratings = {r["doctor_id"]: r for r in communication.doctor_ratings(db())}
        for r in rows:
            rt = ratings.get(r["Doctor ID"])
            r["Rating"] = f"{float(rt['avg_rating']):.1f} ★ ({rt['reviews']})" if rt and rt["avg_rating"] else "-"
        data_table(rows, "doctors", filters=("Department", "Active"), export_name="Doctors")

    with tab_add:
        linked = {r["doctor_id"] for r in auth.list_users(db(), "doctor") if r["doctor_id"]}
        free_logins = {f"{r['full_name']} ({r['username']})": r["user_id"]
                       for r in auth.list_users(db(), "doctor") if r["doctor_id"] not in linked
                       and not r["doctor_id"]}
        if not depts:
            st.warning("Add a department first.")
            return
        st.caption("Create the doctor's login in **User Management** (role: doctor) first, "
                   "then link it here.")
        with st.form("add_doctor", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            login = c1.selectbox("Login account", ["(no login yet)"] + list(free_logins.keys()))
            name = c2.text_input("Doctor name (without 'Dr.') *")
            dept = c3.selectbox("Department *", list(dept_opts.keys()))
            qual = c1.text_input("Qualification", "MBBS")
            fee = c2.number_input("Consultation fee (Rs.) *", 0, 20000, 500, step=50)
            phone = c3.text_input("Phone")
            email = c1.text_input("Email")
            days = st.multiselect("Working days *", WEEK_DAYS, list(WEEK_DAYS[:6]))
            c1, c2, c3 = st.columns(3)
            times = _time_options()
            start = c1.selectbox("Start time", times, times.index("09:00"))
            end = c2.selectbox("End time", times, times.index("13:00"))
            slot = c3.selectbox("Slot length (min)", [10, 15, 20, 30, 45, 60], 1)
            if st.form_submit_button("Create doctor profile", type="primary"):
                run(lambda: hospital.create_doctor(
                    db(), user(), free_logins.get(login), name, dept_opts[dept], qual, fee,
                    phone, email, days, start, end, slot),
                    lambda did: f"Doctor profile {did} created.")

    with tab_edit:
        doctors = hospital.list_doctors(db())
        if not doctors:
            st.info("No doctors yet.")
            return
        opts = {f"{d.doctor_id} · Dr. {d.name} ({d.department})": d for d in doctors}
        d = opts[st.selectbox("Doctor", list(opts.keys()))]
        with st.form("edit_doctor"):
            c1, c2, c3 = st.columns(3)
            name = c1.text_input("Name", d.name)
            names = list(dept_opts.keys())
            dept = c2.selectbox("Department", names,
                                names.index(d.department) if d.department in names else 0)
            qual = c3.text_input("Qualification", d.qualification)
            fee = c1.number_input("Fee (Rs.)", 0, 20000, int(d.fee), step=50)
            phone = c2.text_input("Phone", d.phone)
            email = c3.text_input("Email", d.email)
            days = st.multiselect("Working days", WEEK_DAYS, d.working_days)
            c1, c2, c3, c4 = st.columns(4)
            times = _time_options()
            start = c1.selectbox("Start", times, times.index(d.start_time) if d.start_time in times else 6)
            end = c2.selectbox("End", times, times.index(d.end_time) if d.end_time in times else 14)
            lengths = [10, 15, 20, 30, 45, 60]
            slot = c3.selectbox("Slot (min)", lengths,
                                lengths.index(d.slot_minutes) if d.slot_minutes in lengths else 1)
            active = c4.checkbox("Active", d.is_active)
            if st.form_submit_button("Save doctor", type="primary"):
                run(lambda: hospital.update_doctor(
                    db(), user(), d.doctor_id, name=name, dept_id=dept_opts[dept],
                    qualification=qual, fee=fee, phone=phone, email=email, working_days=days,
                    start_time=start, end_time=end, slot_minutes=slot, is_active=active),
                    "Doctor updated.")
        st.caption(f"Slots per day: {len(d.all_slots())} · {', '.join(d.all_slots()[:12])}"
                   + (" ..." if len(d.all_slots()) > 12 else ""))


# =====================================================================
#  Lab tests and wards
# =====================================================================
def lab_tests_page():
    st.header("🧪 Lab Test Catalogue")
    rows = hospital.list_lab_tests(db(), active_only=False)
    data_table([{"ID": r["test_id"], "Test": r["name"], "Price": float(r["price"]),
                 "Active": "Yes" if r["is_active"] else "No"} for r in rows], "labtests")
    c1, c2 = st.columns(2)
    with c1.form("add_test", clear_on_submit=True):
        st.subheader("Add test")
        name = st.text_input("Test name")
        price = st.number_input("Price (Rs.)", 0, 100000, 300, step=50)
        if st.form_submit_button("Add", type="primary"):
            run(lambda: hospital.save_lab_test(db(), user(), name, price), f"{name} added.")
    if rows:
        with c2.form("edit_test"):
            st.subheader("Edit test")
            opts = {r["name"]: r for r in rows}
            r = opts[st.selectbox("Test", list(opts.keys()))]
            price = st.number_input("New price", 0, 100000, int(r["price"]), step=50)
            active = st.checkbox("Active", bool(r["is_active"]))
            if st.form_submit_button("Save"):
                run(lambda: hospital.save_lab_test(db(), user(), r["name"], price, r["test_id"],
                                                   active), "Saved.")


def wards_page():
    st.header("🛏️ Wards & Beds")
    rows = hospital.list_wards(db())
    data_table([{"Ward": r["name"], "Type": r["ward_type"],
                 "Charge/day": float(r["charge_per_day"]), "Beds": r["beds"],
                 "Occupied": int(r["occupied"]), "Free": r["beds"] - int(r["occupied"])}
                for r in rows], "wards", search=False)
    with st.form("add_ward", clear_on_submit=True):
        st.subheader("Add ward")
        c1, c2, c3, c4 = st.columns(4)
        name = c1.text_input("Ward name")
        wtype = c2.selectbox("Type", ["General", "Semi-Private", "Private", "ICU"])
        charge = c3.number_input("Charge per day", 0, 100000, 1500, step=100)
        beds = c4.number_input("Number of beds", 1, 100, 5)
        if st.form_submit_button("Add ward", type="primary"):
            run(lambda: hospital.save_ward(db(), user(), name, wtype, charge, beds),
                f"{name} added with {beds} beds.")


# =====================================================================
#  Reports
# =====================================================================
def reports_page():
    st.header("📈 Reports")
    c1, c2, c3 = st.columns([2, 2, 3])
    period = c3.radio("Quick period", ["Today", "7 days", "30 days", "This month",
                                       "This year"], index=2, horizontal=True)
    presets = {"Today": today(), "7 days": today() - timedelta(days=6),
               "30 days": today() - timedelta(days=29), "This month": today().replace(day=1),
               "This year": today().replace(month=1, day=1)}
    date_from = c1.date_input("From", presets.get(period, today() - timedelta(days=29)),
                              key=f"rep_from_{period}")
    date_to = c2.date_input("To", today(), key=f"rep_to_{period}")
    if date_from > date_to:
        st.error("'From' date must be before 'To' date.")
        return

    by_type = money_cols(reports.revenue_by_type(db(), date_from, date_to), "revenue")
    per_doc = reports.appointments_per_doctor(db(), date_from, date_to)
    for r in per_doc:
        for k in ("completed", "cancelled", "no_show"):
            r[k] = int(r[k] or 0)
    sales = money_cols(reports.medicine_sales(db(), date_from, date_to), "amount")
    for r in sales:
        r["units"] = int(r["units"])
    yearly = money_cols(reports.yearly_revenue(db()), "revenue")
    ratings = [{"Doctor": f"Dr. {r['name']}", "Avg rating": float(r["avg_rating"] or 0),
                "Reviews": r["reviews"]} for r in communication.doctor_ratings(db())]

    total = sum(r["revenue"] for r in by_type)
    c = st.columns(4)
    c[0].metric("Revenue", money(total))
    c[1].metric("Invoices", sum(r["invoices"] for r in by_type))
    c[2].metric("Appointments", sum(r["total"] for r in per_doc))
    c[3].metric("Medicine sales", money(sum(r["amount"] for r in sales)))

    tabs = st.tabs(["Revenue", "Appointments per doctor", "Medicine sales", "Doctor ratings"])
    with tabs[0]:
        days = (date_to - date_from).days + 1
        daily = reports.daily_revenue(db(), days) if date_to == today() and days <= 120 else []
        left, right = st.columns(2)
        if daily:
            vals = [v for _, v in daily]
            chart(charts.line([d.strftime("%d %b") for d, _ in daily], vals, "Daily revenue",
                              "Rs.", dark(), reports.moving_average(vals)), left)
        chart(charts.pie([r["type"] for r in by_type], [r["revenue"] for r in by_type],
                         "Revenue by type", dark()), right)
        labels, types, table = reports.monthly_revenue(db(), 12)
        chart(charts.stacked_area(labels, types, table, "Monthly revenue (12 months)", dark()))
        st.subheader("Yearly revenue")
        data_table(yearly, "yearly", search=False)
        data_table(by_type, "bytype", search=False)
    with tabs[1]:
        chart(charts.bar([f"Dr. {r['doctor'].split()[0]}" for r in per_doc],
                         [r["total"] for r in per_doc], "Appointments per doctor",
                         dark=dark(), color=1))
        data_table(per_doc, "perdoc", search=False)
    with tabs[2]:
        top = sales[:12]
        chart(charts.bar([r["medicine"] for r in top], [r["amount"] for r in top],
                         "Top medicines by sales (Rs.)", dark=dark(), horizontal=True, color=2))
        data_table(sales, "sales")
    with tabs[3]:
        data_table(ratings, "ratings", search=False)

    st.subheader("Export")
    hosp = settings()
    title = f"Hospital Report {date_from} to {date_to}"
    c1, c2 = st.columns(2)
    c1.download_button("⬇ Download Excel", exports.to_excel({
        "Revenue by type": by_type, "Per doctor": per_doc, "Medicine sales": sales,
        "Yearly": yearly, "Ratings": ratings}), file_name=f"report_{date_from}_{date_to}.xlsx")
    c2.download_button("⬇ Download PDF", pdfs.table_report_pdf(hosp, title, [
        ("Revenue by type", ["Type", "Invoices", "Revenue"],
         [(r["type"], r["invoices"], money(r["revenue"])) for r in by_type]),
        ("Appointments per doctor", ["Doctor", "Department", "Total", "Done", "Cancelled", "No show"],
         [(r["doctor"], r["department"], r["total"], r["completed"], r["cancelled"], r["no_show"])
          for r in per_doc]),
        ("Medicine sales", ["Medicine", "Units", "Amount"],
         [(r["medicine"], r["units"], money(r["amount"])) for r in sales[:40]]),
        ("Yearly revenue", ["Year", "Invoices", "Revenue"],
         [(r["year"], r["invoices"], money(r["revenue"])) for r in yearly]),
    ]), file_name=f"report_{date_from}_{date_to}.pdf", mime="application/pdf")


# =====================================================================
#  Audit log
# =====================================================================
def audit_page():
    st.header("🕵️ Audit Log")
    st.caption("Every create / update / delete / login is recorded with who did it and when.")
    rows = core.get_audit_log(db(), limit=3000)
    data_table([{"When": r["created_at"], "User": r["username"], "Role": r["role"],
                 "Action": r["action"], "Table": r["table_name"], "Record": r["record_id"],
                 "Details": r["details"]} for r in rows],
               "audit", filters=("User", "Action", "Table"), page_size=25,
               export_name="Audit log")
    with st.expander("Raw log file (logs/audit.log) — read with seek()/tell()"):
        pos_key = "audit_positions"
        st.session_state.setdefault(pos_key, [0])
        lines, nxt = files.read_log_page(files.AUDIT_LOG, st.session_state[pos_key][-1])
        st.code("".join(lines) or "Empty.")
        b1, b2 = st.columns(2)
        if b1.button("⬅ Previous", disabled=len(st.session_state[pos_key]) == 1):
            st.session_state[pos_key].pop()
            st.rerun()
        if b2.button("Next ➡", disabled=nxt is None) and nxt is not None:
            st.session_state[pos_key].append(nxt)
            st.rerun()


# =====================================================================
#  Notices
# =====================================================================
def notices_page():
    st.header("📢 Notices & Announcements")
    with st.form("notice", clear_on_submit=True):
        c1, c2 = st.columns([3, 1])
        title = c1.text_input("Title")
        audience = c2.selectbox("Show to", AUDIENCES,
                                format_func=lambda a: "All staff" if a == "all" else a.title())
        message = st.text_area("Message")
        notify = st.checkbox("Also send as a notification", True)
        if st.form_submit_button("Publish", type="primary"):
            run(lambda: communication.create_notice(db(), user(), title, message, audience,
                                                    notify), "Notice published.")
    rows = communication.list_notices(db(), active_only=False)
    for n in rows:
        with st.container(border=True):
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"**{n['title']}** · _{n['audience']}_ · {n['created_at']:%d %b %Y}"
                        f"{'' if n['is_active'] else ' · **hidden**'}  \n{n['message']}")
            if c2.button("Hide" if n["is_active"] else "Show", key=f"n{n['notice_id']}"):
                run(lambda n=n: communication.set_notice_active(db(), user(), n["notice_id"],
                                                                not n["is_active"]), "Updated.")


# =====================================================================
#  Hospital settings
# =====================================================================
def settings_page():
    st.header("⚙️ Hospital Settings")
    s = settings()
    with st.form("settings"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Hospital name", s["hospital_name"])
        phone = c2.text_input("Phone", s["phone"])
        address = c1.text_input("Address", s["address"])
        email = c2.text_input("Email", s["email"])
        tax = c1.number_input("Tax % on bills", 0.0, 28.0, float(s["tax_percent"] or 0), 0.5)
        prefix = c2.text_input("Invoice number prefix", s["invoice_prefix"], max_chars=6)
        tagline = c1.text_input("Tagline (shown under the name and on PDFs)", s.get("tagline", ""))
        footer = c2.text_input("Invoice footer text", s["invoice_footer"])
        timeout = st.number_input("Auto logout after (minutes of no activity)", 5, 240,
                                  int(s["session_timeout_min"] or 15))
        if st.form_submit_button("Save settings", type="primary"):
            clean_prefix = "".join(ch for ch in prefix.upper() if ch.isalnum()) or "INV"
            run(lambda: core.save_settings(db(), user(), {
                "hospital_name": name.strip() or "Hospital", "phone": phone, "address": address,
                "email": email, "tax_percent": tax, "invoice_prefix": clean_prefix,
                "invoice_footer": footer, "tagline": tagline.strip(),
                "session_timeout_min": timeout}),
                "Settings saved.")
    st.subheader("Logo")
    if s.get("logo_path") and files.exists(s["logo_path"]):
        st.image(files.path_of(s["logo_path"]), width=120)
        if st.button("Use the Nidaan logo again"):
            run(lambda: core.save_settings(db(), user(), {"logo_path": ""}), "Nidaan logo restored.")
    else:
        st.image(branding.asset(branding.WIDE["light"]) or branding.MARK, width=220)
        st.caption("The Nidaan logo is in use. Upload a different one only if you want to replace it.")
    logo = st.file_uploader("Upload logo (PNG/JPG)", type=["png", "jpg", "jpeg"])
    if logo and st.button("Save logo"):
        run(lambda: core.save_settings(db(), user(), {
            "logo_path": files.save_upload("uploads/branding", logo.name, logo.getvalue())}),
            "Logo saved. It appears on PDFs and in the sidebar.")
    st.subheader("Email / SMS")
    st.info("Emails are sent for real only if SMTP settings are added to **config.txt** "
            "(smtp_host, smtp_port, smtp_user, smtp_password, smtp_from). Otherwise every email "
            "and SMS is written to **logs/outbox.log** (demo mode).")


# =====================================================================
#  Backup & restore
# =====================================================================
def backup_page():
    st.header("💾 Backup & Restore")
    if st.button("Create backup now", type="primary"):
        run(lambda: backup.create_backup(db(), user()), lambda n: f"Backup saved: backup/{n}")
    names = files.list_backups()
    if names:
        st.subheader("Saved backups")
        for name in names[:15]:
            c1, c2, c3 = st.columns([4, 1, 1])
            c1.write(f"📦 {name}")
            c2.download_button("Download", files.read_bytes(f"backup/{name}"), file_name=name,
                               key=f"dl_{name}")
            if c3.button("Delete", key=f"del_{name}"):
                run(lambda name=name: files.delete_backup(name), "Backup deleted.")
    st.subheader("Restore")
    st.warning("Restoring REPLACES all current data with the backup. Make a fresh backup first.")
    source = st.radio("Restore from", ["Saved backup", "Upload file"], horizontal=True)
    data = None
    if source == "Saved backup" and names:
        pick = st.selectbox("Backup", names)
        data = files.read_bytes(f"backup/{pick}")
    elif source == "Upload file":
        up = st.file_uploader("Backup file (.json)", type=["json"])
        data = up.getvalue() if up else None
    confirm = st.checkbox("I understand that all current data will be replaced.")
    if st.button("Restore now", disabled=not (data and confirm)):
        counts = run(lambda: backup.restore(db(), user(), data), rerun=False)
        if counts:
            flash(f"Restored {sum(counts.values())} rows. Please log in again.")
            st.session_state.pop("user", None)
            st.rerun()
