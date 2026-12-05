"""Receptionist screens."""

from datetime import timedelta

import streamlit as st

from medical import pdfs
from medical.services import appointments as appts
from medical.services import billing, chatbot, clinical, hospital, ipd, patients
from medical.utils import BLOOD_GROUPS, GENDERS, PAYMENT_MODES, money, today
from ui.common import (data_table, db, download_pdf, flash, notices_panel, patient_card,
                       patient_picker, run, settings, user)


# =====================================================================
#  Dashboard
# =====================================================================
def dashboard():
    st.header("🛎️ Reception Desk")
    notices_panel("receptionist")
    todays = appts.list_appointments(db(), day=today())
    count = lambda s: sum(1 for a in todays if a["status"] == s)  # noqa: E731
    c = st.columns(5)
    c[0].metric("Booked", count("Booked"))
    c[1].metric("Waiting", count("Waiting"))
    c[2].metric("With doctor", count("With Doctor"))
    c[3].metric("Completed", count("Completed"))
    c[4].metric("Free beds", len(hospital.free_beds(db())))
    pending = clinical.list_lab_orders(db(), status="Ordered")
    if pending:
        st.warning(f"🧪 {len(pending)} lab test(s) waiting for results.")
    st.subheader("Today's doctors")
    for d in hospital.list_doctors(db(), active_only=True):
        if not d.works_on(today()):
            continue
        mine = [a for a in todays if a["doctor_id"] == d.doctor_id]
        free = len(hospital.free_slots(db(), d.doctor_id, today()))
        leave = " · 🏖️ ON LEAVE" if hospital.doctor_on_leave(db(), d.doctor_id, today()) else ""
        st.write(f"**Dr. {d.name}** ({d.department}) · {d.start_time}-{d.end_time} · "
                 f"{len(mine)} booked · {free} free slots left{leave}")


# =====================================================================
#  Register patient
# =====================================================================
def patient_form(key, p=None):
    """Returns dict of values when submitted, else None."""
    with st.form(key, clear_on_submit=p is None):
        c1, c2, c3 = st.columns(3)
        name = c1.text_input("Full name *", p.name if p else "")
        dob = c2.date_input("Date of birth *", p.dob if p else today() - timedelta(days=365 * 30),
                            min_value=today() - timedelta(days=365 * 120), max_value=today())
        gender = c3.selectbox("Gender *", GENDERS,
                              GENDERS.index(p.gender) if p and p.gender in GENDERS else 0)
        phone = c1.text_input("Mobile (10 digits) *", p.phone if p else "")
        email = c2.text_input("Email", p.email if p else "")
        blood = c3.selectbox("Blood group *", BLOOD_GROUPS,
                             BLOOD_GROUPS.index(p.blood_group) if p else 0)
        allergies = st.text_input("Allergies (comma separated)", p.allergies if p else "")
        c1, c2 = st.columns(2)
        em_name = c1.text_input("Emergency contact name", p.emergency_name if p else "")
        em_phone = c2.text_input("Emergency contact phone", p.emergency_phone if p else "")
        address = st.text_input("Address", p.address if p else "")
        if st.form_submit_button("Save patient" if p else "Register patient", type="primary"):
            return dict(name=name, dob=dob, gender=gender, phone=phone, blood_group=blood,
                        email=email, allergies=allergies, emergency_name=em_name,
                        emergency_phone=em_phone, address=address)
    return None


def register_patient():
    st.header("📝 Register New Patient")
    st.caption("A Patient ID like PAT-2026-0001 is created automatically.")
    values = patient_form("reg")
    if values:
        pid = run(lambda: patients.register_patient(db(), user(), **values), rerun=False)
        if pid:
            st.success(f"Registered! Patient ID: **{pid}**")
            st.session_state.last_registered = pid
    pid = st.session_state.get("last_registered")
    if pid:
        c1, c2 = st.columns(2)
        if c1.button(f"📅 Book appointment for {pid}"):
            st.session_state.book_for = pid
            st.session_state.nav_request = "appointments"
            st.rerun()
        if c2.button("🌐 Create online login (sends temp password)"):
            temp = run(lambda: patients.create_login_for_patient(db(), user(), pid), rerun=False)
            if temp:
                st.success(f"Online account created. Temporary password: `{temp}` "
                           f"(login with {pid}).")


# =====================================================================
#  Patients (search + edit)
# =====================================================================
def patients_page():
    st.header("🧑 Patients")
    tab_list, tab_edit = st.tabs(["Search", "View / Edit"])
    with tab_list:
        rows = [p.to_dict() for p in patients.list_patients(db())]
        data_table(rows, "pat", filters=("Gender", "Blood"), export_name="Patients")
    with tab_edit:
        p = patient_picker("pedit")
        if p:
            patient_card(p)
            values = patient_form("pedit_form", p)
            if values:
                run(lambda: patients.update_patient(db(), user(), p.patient_id, **values),
                    "Patient updated.")
            if not p.user_id and st.button("🌐 Create online login for this patient"):
                temp = run(lambda: patients.create_login_for_patient(db(), user(), p.patient_id),
                           rerun=False)
                if temp:
                    st.success(f"Temporary password: `{temp}` (login with {p.patient_id}).")


# =====================================================================
#  Appointments
# =====================================================================
def book_widget(key, patient_id, actor_label="Book"):
    """Department -> doctor -> date -> free slot. Used by reception and patients."""
    depts = hospital.list_departments(db(), active_only=True)
    if not depts:
        st.warning("No departments yet.")
        return
    c1, c2 = st.columns(2)
    dept_names = [d["name"] for d in depts]
    pre = st.session_state.pop(f"{key}_dept", None)
    if pre in dept_names:
        st.session_state[f"{key}_d"] = pre
    dept = c1.selectbox("Department", dept_names, key=f"{key}_d")
    dept_id = next(d["dept_id"] for d in depts if d["name"] == dept)
    doctors = hospital.list_doctors(db(), dept_id, active_only=True)
    if not doctors:
        st.info("No doctor available in this department.")
        return
    opts = {f"Dr. {d.name} · Rs. {d.fee:.0f} · {d.days_text()} {d.start_time}-{d.end_time}": d
            for d in doctors}
    doctor = opts[c2.selectbox("Doctor", list(opts.keys()), key=f"{key}_doc")]
    c1, c2 = st.columns(2)
    day = c1.date_input("Date", today(), min_value=today(),
                        max_value=today() + timedelta(days=90), key=f"{key}_date")
    slots = hospital.free_slots(db(), doctor.doctor_id, day)
    if not slots:
        if not doctor.works_on(day):
            c2.warning(f"Dr. {doctor.name} works on {doctor.days_text()}.")
        elif hospital.doctor_on_leave(db(), doctor.doctor_id, day):
            c2.warning("Doctor is on leave that day.")
        else:
            c2.warning("No free slots left on this day.")
        return
    slot = c2.radio("Free slots", slots, horizontal=True,
                    key=f"{key}_slot_{doctor.doctor_id}_{day}")
    reason = st.text_input("Reason for visit", key=f"{key}_reason")
    if st.button(actor_label, type="primary", key=f"{key}_btn", disabled=slot is None):
        run(lambda: appts.book(db(), user(), patient_id, doctor.doctor_id, day, slot, reason),
            lambda aid: f"Appointment #{aid} booked with Dr. {doctor.name} on "
                        f"{day:%d %b %Y} at {slot}.")


def appointments_page():
    st.header("📅 Appointments")
    tab_book, tab_board, tab_manage = st.tabs(["Book", "Doctor-wise slot view",
                                               "Reschedule / Cancel"])
    with tab_book:
        p = patient_picker("book", default_id=st.session_state.pop("book_for", None))
        if p:
            patient_card(p, show_contact=False)
            book_widget("rb", p.patient_id)
    with tab_board:
        doctors = hospital.list_doctors(db(), active_only=True)
        c1, c2 = st.columns(2)
        opts = {f"Dr. {d.name} ({d.department})": d for d in doctors}
        d = opts[c1.selectbox("Doctor", list(opts.keys()), key="board_doc")]
        day = c2.date_input("Date", today(), key="board_day")
        board, msg = hospital.doctor_slot_board(db(), d.doctor_id, day)
        if msg:
            st.warning(msg)
        else:
            free = sum(1 for b in board if b["Status"] == "Free")
            st.caption(f"{free} free of {len(board)} slots")
            st.dataframe(board, hide_index=True, width="stretch")
    with tab_manage:
        c1, c2 = st.columns(2)
        f = c1.date_input("From", today(), key="m_from")
        t = c2.date_input("To", today() + timedelta(days=30), key="m_to")
        rows = appts.list_appointments(db(), date_from=f, date_to=t)
        data_table([{"#": a["appt_id"], "Date": a["appt_date"], "Time": a["time_slot"],
                     "Patient": a["patient_name"], "Patient ID": a["patient_id"],
                     "Doctor": f"Dr. {a['doctor_name']}", "Status": a["status"]} for a in rows],
                   "mng", filters=("Doctor", "Status"))
        open_rows = [a for a in rows if a["status"] in ("Booked", "Waiting")]
        if open_rows:
            opts = {f"#{a['appt_id']} · {a['appt_date']} {a['time_slot']} · {a['patient_name']} "
                    f"· Dr. {a['doctor_name']} ({a['status']})": a for a in open_rows}
            a = opts[st.selectbox("Choose appointment", list(opts.keys()))]
            c1, c2 = st.columns(2)
            with c1.container(border=True):
                st.write("**Reschedule**")
                new_day = st.date_input("New date", max(a["appt_date"], today()),
                                        min_value=today(), key=f"rs_d{a['appt_id']}")
                slots = hospital.free_slots(db(), a["doctor_id"], new_day, a["appt_id"])
                new_slot = st.selectbox("New slot", slots, key=f"rs_s{a['appt_id']}") if slots else None
                if not slots:
                    st.caption("No free slots that day.")
                if st.button("Reschedule", disabled=not new_slot or a["status"] != "Booked"):
                    run(lambda: appts.reschedule(db(), user(), a["appt_id"], new_day, new_slot),
                        "Rescheduled and patient notified.")
            with c2.container(border=True):
                st.write("**Cancel**")
                why = st.text_input("Reason", key=f"cx{a['appt_id']}")
                if st.button("Cancel appointment"):
                    run(lambda: appts.cancel(db(), user(), a["appt_id"], why),
                        "Cancelled and patient notified.")


# =====================================================================
#  Queue & tokens
# =====================================================================
def queue_page():
    st.header("🎫 Queue & Tokens")
    doctors = [d for d in hospital.list_doctors(db(), active_only=True) if d.works_on(today())]
    if not doctors:
        st.info("No doctor works today.")
        return
    opts = {f"Dr. {d.name} ({d.department})": d for d in doctors}
    d = opts[st.selectbox("Doctor", list(opts.keys()))]
    q = appts.queue(db(), d.doctor_id)
    cols = st.columns(4)
    for col, status in zip(cols, ("Booked", "Waiting", "With Doctor", "Completed")):
        group = [r for r in q if r["status"] == status]
        with col.container(border=True):
            st.markdown(f"**{status}** ({len(group)})")
            for r in group:
                token = f"🎫 {r['token_no']} · " if r["token_no"] else ""
                st.markdown(f"{token}{r['time_slot']} · {r['patient_name']}")
                if status == "Booked":
                    b1, b2 = st.columns(2)
                    if b1.button("Check in", key=f"ci{r['appt_id']}"):
                        run(lambda r=r: appts.check_in(db(), user(), r["appt_id"]),
                            lambda tok, r=r: f"{r['patient_name']} checked in. Token {tok}.")
                    if b2.button("No show", key=f"ns{r['appt_id']}"):
                        run(lambda r=r: appts.set_status(db(), user(), r["appt_id"], "No Show"))
                elif status == "Waiting":
                    if st.button("Send to doctor", key=f"sd{r['appt_id']}"):
                        run(lambda r=r: appts.set_status(db(), user(), r["appt_id"], "With Doctor"))


# =====================================================================
#  Vitals
# =====================================================================
def vitals_page():
    st.header("❤️ Record Vitals")
    todays = [a for a in appts.list_appointments(db(), day=today(),
                                                 statuses=("Booked", "Waiting", "With Doctor"))]
    opts = {f"{a['time_slot']} · {a['patient_name']} ({a['patient_id']}) · Dr. {a['doctor_name']}"
            f" · {a['status']}": a for a in todays}
    if not opts:
        st.info("No open appointments today.")
        return
    a = opts[st.selectbox("Today's appointment", list(opts.keys()))]
    with st.form("vitals", clear_on_submit=True):
        c = st.columns(5)
        bp = c[0].text_input("BP (e.g. 120/80)")
        sugar = c[1].number_input("Sugar (mg/dL)", 0.0, 600.0, 0.0, 1.0)
        weight = c[2].number_input("Weight (kg)", 0.0, 300.0, 0.0, 0.5)
        temp = c[3].number_input("Temp (°F)", 0.0, 110.0, 0.0, 0.1)
        pulse = c[4].number_input("Pulse (bpm)", 0, 220, 0)
        if st.form_submit_button("Save vitals", type="primary"):
            run(lambda: clinical.record_vitals(db(), user(), a["patient_id"], a["appt_id"], bp,
                                               sugar, weight, temp, pulse), "Vitals saved.")
    hist = clinical.vitals_history(db(), a["patient_id"], 5)
    if hist:
        st.caption("Recent vitals")
        st.dataframe([{"When": v["recorded_at"].strftime("%d %b %H:%M"), "BP": v["bp"],
                       "Sugar": v["sugar"], "Weight": v["weight"], "Temp": v["temperature"],
                       "Pulse": v["pulse"]} for v in hist], hide_index=True, width="stretch")


# =====================================================================
#  Billing
# =====================================================================
def invoice_pdf(invoice_id):
    inv = billing.get_invoice(db(), invoice_id)
    return pdfs.invoice_pdf(settings(), inv, inv["items"]), inv


def billing_page():
    st.header("💰 Billing")
    tab_new, tab_list = st.tabs(["New bill", "Invoices & payments"])
    with tab_new:
        p = patient_picker("bill")
        if p:
            consults, labs = billing.unbilled_items(db(), p.patient_id)
            st.write("**Unbilled items**")
            if not consults and not labs:
                st.caption("No unbilled consultations or lab tests.")
            chosen_a = [c["appt_id"] for c in consults if st.checkbox(
                f"Consultation · Dr. {c['doctor_name']} · {c['appt_date']} · {money(c['fee'])}",
                True, key=f"ba{c['appt_id']}")]
            chosen_l = [l["order_id"] for l in labs if st.checkbox(
                f"Lab · {l['test_name']} · {money(l['price'])}", True, key=f"bl{l['order_id']}")]
            c1, c2 = st.columns([3, 1])
            other_desc = c1.text_input("Other charge (optional)", placeholder="e.g. Dressing")
            other_amt = c2.number_input("Amount", 0.0, 100000.0, 0.0, 50.0)
            c1, c2 = st.columns(2)
            discount = c1.number_input("Discount (Rs.)", 0.0, 100000.0, 0.0, 10.0)
            mode = c2.selectbox("Payment mode", list(PAYMENT_MODES) + ["Pending"])
            subtotal = (sum(float(c["fee"]) for c in consults if c["appt_id"] in chosen_a)
                        + sum(float(l["price"]) for l in labs if l["order_id"] in chosen_l)
                        + other_amt)
            tax = float(settings()["tax_percent"] or 0)
            st.info(f"Subtotal {money(subtotal)} − discount {money(discount)} + tax {tax:g}% "
                    f"= **{money(max(0, subtotal - discount) * (1 + tax / 100))}**")
            if st.button("🧾 Generate invoice", type="primary"):
                res = run(lambda: billing.bill_patient(db(), user(), p.patient_id, chosen_a,
                                                       chosen_l, [(other_desc, other_amt)],
                                                       discount, mode), rerun=False)
                if res:
                    st.session_state.last_invoice = res[0]
                    flash(f"Invoice {res[1]} created.")
                    st.rerun()
        last = st.session_state.get("last_invoice")
        if last:
            pdf, inv = invoice_pdf(last)
            download_pdf(f"🖨️ Download {inv['invoice_no']} (PDF)", pdf, f"{inv['invoice_no']}.pdf",
                         "lastinv")
    with tab_list:
        rows = billing.list_invoices(db(), limit=3000)
        data_table([{"Invoice": r["invoice_no"], "Date": r["created_at"],
                     "Patient": r["patient_name"] or r["customer_name"], "ID": r["patient_id"],
                     "Type": r["invoice_type"], "Total": float(r["total"]),
                     "Mode": r["payment_mode"], "Status": r["payment_status"]} for r in rows],
                   "invs", filters=("Type", "Status", "Mode"), export_name="Invoices")
        opts = {f"{r['invoice_no']} · {r['patient_name'] or r['customer_name']} · "
                f"{money(r['total'])} · {r['payment_status']}": r for r in rows[:500]}
        if opts:
            r = opts[st.selectbox("Open invoice", list(opts.keys()))]
            pdf, inv = invoice_pdf(r["invoice_id"])
            c1, c2, c3 = st.columns([2, 2, 2])
            with c1:
                download_pdf("🖨️ Invoice PDF", pdf, f"{inv['invoice_no']}.pdf", "selinv")
            if inv["payment_status"] == "Pending":
                mode = c2.selectbox("Collect via", PAYMENT_MODES, key="collect_mode")
                if c3.button("Mark as paid"):
                    run(lambda: billing.collect_payment(db(), user(), inv["invoice_id"], mode),
                        "Payment recorded.")


# =====================================================================
#  Lab desk
# =====================================================================
def lab_desk():
    st.header("🧪 Lab Orders & Results")
    pending = clinical.list_lab_orders(db(), status="Ordered")
    st.subheader(f"Waiting for results ({len(pending)})")
    if pending:
        opts = {f"#{o['order_id']} · {o['test_name']} · {o['patient_name']} ({o['patient_id']}) · "
                f"Dr. {o['doctor_name']}": o for o in pending}
        o = opts[st.selectbox("Order", list(opts.keys()))]
        with st.form("labres", clear_on_submit=True):
            notes = st.text_area("Result / findings", placeholder="e.g. Hb 13.2 g/dL (normal)")
            up = st.file_uploader("Report file (PDF / image / txt)",
                                  type=["pdf", "png", "jpg", "jpeg", "txt"])
            if st.form_submit_button("Upload result", type="primary"):
                run(lambda: clinical.upload_lab_result(
                    db(), user(), o["order_id"], notes, up.name if up else None,
                    up.getvalue() if up else None),
                    "Result saved. Patient and doctor notified.")
    st.subheader("All lab orders")
    rows = clinical.list_lab_orders(db())
    data_table([{"Order": r["order_id"], "Ordered": r["ordered_at"], "Patient": r["patient_name"],
                 "Test": r["test_name"], "Doctor": f"Dr. {r['doctor_name']}",
                 "Status": r["status"], "Billed": "Yes" if r["invoice_id"] else "No"}
                for r in rows], "labs_all", filters=("Status", "Billed"))


# =====================================================================
#  Admissions
# =====================================================================
def admissions_page():
    st.header("🛏️ Admissions (IPD)")
    tab_now, tab_admit, tab_hist = st.tabs(["Admitted now", "Admit patient", "History"])
    with tab_now:
        rows = ipd.list_admissions(db(), "Admitted")
        if not rows:
            st.info("No patients admitted.")
        for a in rows:
            with st.container(border=True):
                days = (today() - a["admitted_at"].date()).days + 1
                st.markdown(f"**{a['patient_name']}** ({a['patient_id']}) · {a['ward']} bed "
                            f"{a['bed_no']} · Dr. {a['doctor_name']} · since "
                            f"{a['admitted_at']:%d %b %H:%M} (~{days} day(s)) · {a['reason']}")
                with st.expander("Discharge"):
                    notes = st.text_area("Discharge notes", key=f"dn{a['admission_id']}")
                    mode = st.selectbox("Payment", ["Pending"] + list(PAYMENT_MODES),
                                        key=f"dm{a['admission_id']}")
                    if st.button("Discharge & bill", key=f"db{a['admission_id']}", type="primary"):
                        run(lambda a=a, notes=notes, mode=mode: ipd.discharge(
                            db(), user(), a["admission_id"], notes, mode),
                            lambda r: f"Discharged after {r[2]} day(s). Bill {r[1]} created.")
    with tab_admit:
        beds = hospital.free_beds(db())
        if not beds:
            st.warning("No free beds.")
        else:
            p = patient_picker("adm")
            if p:
                doctors = {f"Dr. {d.name} ({d.department})": d.doctor_id
                           for d in hospital.list_doctors(db(), active_only=True)}
                bed_opts = {f"{b['ward']} · {b['bed_no']} · {money(b['charge_per_day'])}/day":
                            b["bed_id"] for b in beds}
                with st.form("admit"):
                    doc = st.selectbox("Doctor in charge", list(doctors.keys()))
                    bed = st.selectbox("Bed", list(bed_opts.keys()))
                    reason = st.text_input("Reason")
                    if st.form_submit_button("Admit", type="primary"):
                        run(lambda: ipd.admit(db(), user(), p.patient_id, doctors[doc],
                                              bed_opts[bed], reason), f"{p.name} admitted.")
    with tab_hist:
        rows = ipd.list_admissions(db())
        data_table([{"#": r["admission_id"], "Patient": r["patient_name"], "Ward": r["ward"],
                     "Bed": r["bed_no"], "Admitted": r["admitted_at"],
                     "Discharged": r["discharged_at"] or "", "Status": r["status"]}
                    for r in rows], "admh", filters=("Status", "Ward"))


# =====================================================================
#  Reminders
# =====================================================================
def reminders_page():
    st.header("🔔 Appointment Reminders")
    day = st.date_input("Send reminders for appointments on", today() + timedelta(days=1),
                        min_value=today())
    rows = appts.list_appointments(db(), day=day, statuses=("Booked",))
    st.write(f"{len(rows)} booked appointment(s) on {day:%d %b %Y}.")
    st.dataframe([{"Time": a["time_slot"], "Patient": a["patient_name"],
                   "Phone": a["patient_phone"], "Doctor": f"Dr. {a['doctor_name']}"}
                  for a in rows], hide_index=True, width="stretch")
    if st.button("📨 Send SMS + email reminders", type="primary", disabled=not rows):
        run(lambda: appts.send_reminders(db(), user(), day),
            lambda n: f"{n} reminder(s) sent (in-app + SMS/email — see logs/outbox.log in demo mode).")


# =====================================================================
#  Symptom checker (shared with patients)
# =====================================================================
def symptom_checker():
    st.header("🤖 Symptom → Department Helper")
    st.caption("Describe the symptoms in simple words. This is a guide, not a diagnosis.")
    depts = [d["name"] for d in hospital.list_departments(db(), active_only=True)]
    history = st.session_state.setdefault("chat", [])
    for role, text in history:
        with st.chat_message(role):
            st.markdown(text)
    prompt = st.chat_input("e.g. fever and cough for 3 days")
    if prompt:
        reply, dept, emergency = chatbot.suggest(prompt, depts)
        history += [("user", prompt), ("assistant", reply)]
        st.session_state.chat_suggestion = dept if dept in depts else None
        st.rerun()
    dept = st.session_state.get("chat_suggestion")
    if dept and user().role == "patient":
        if st.button(f"Book with {dept} ➡", type="primary"):
            st.session_state["pb_dept"] = dept
            st.session_state.nav_request = "book_appointment"
            st.rerun()
    if history and st.button("Clear chat"):
        st.session_state.chat = []
        st.session_state.pop("chat_suggestion", None)
        st.rerun()
