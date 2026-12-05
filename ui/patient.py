"""Patient portal screens."""

import streamlit as st

from medical import files, pdfs
from medical.services import appointments as appts
from medical.services import billing, clinical, communication, hospital, patients
from medical.utils import BLOOD_GROUPS, money, today
from ui.common import (data_table, db, download_pdf, notices_panel, run, settings, user)
from ui.reception import book_widget


def _me():
    return patients.get_patient(db(), user().patient_id)


def dashboard():
    p = _me()
    st.header(f"👋 Hello, {p.name.split()[0]}")
    st.caption(f"Patient ID: **{p.patient_id}** · show this at the hospital")
    notices_panel("patient")
    upcoming = [a for a in appts.list_appointments(db(), patient_id=p.patient_id,
                                                   statuses=("Booked", "Waiting", "With Doctor"))
                if a["appt_date"] >= today()]
    pending = billing.list_invoices(db(), patient_id=p.patient_id, status="Pending")
    reports_ready = [l for l in clinical.list_lab_orders(db(), patient_id=p.patient_id)
                     if l["status"] == "Completed"]
    c = st.columns(3)
    c[0].metric("Upcoming appointments", len(upcoming))
    c[1].metric("Bills to pay", money(sum(float(i["total"]) for i in pending)))
    c[2].metric("Lab reports", len(reports_ready))
    if not p.emergency_phone or not p.allergies:
        st.info("Please complete your **allergies** and **emergency contact** in My Profile.")
    st.subheader("Upcoming")
    if not upcoming:
        st.caption("No upcoming appointments.")
    for a in sorted(upcoming, key=lambda a: (a["appt_date"], a["time_slot"])):
        token = f" · 🎫 Token {a['token_no']}" if a["token_no"] else ""
        st.markdown(f"📅 **{a['appt_date']:%a %d %b %Y} at {a['time_slot']}** · "
                    f"Dr. {a['doctor_name']} ({a['department']}) · {a['status']}{token}")
    if pending:
        st.warning(f"You have {len(pending)} unpaid bill(s). Pay online in **Bills & Payments**.")


def book():
    st.header("📅 Book an Appointment")
    st.caption("Choose a department, then a doctor, then a free time slot. "
               "Not sure which department? Try the **Symptom Checker**.")
    book_widget("pb", user().patient_id, "Confirm booking")


def my_appointments():
    st.header("🗓️ My Appointments")
    rows = appts.list_appointments(db(), patient_id=user().patient_id)
    upcoming = [a for a in rows if a["status"] == "Booked" and a["appt_date"] >= today()]
    st.subheader("Upcoming")
    if not upcoming:
        st.caption("No upcoming appointments.")
    for a in sorted(upcoming, key=lambda a: (a["appt_date"], a["time_slot"])):
        with st.container(border=True):
            st.markdown(f"**#{a['appt_id']} · {a['appt_date']:%a %d %b %Y} at {a['time_slot']}** · "
                        f"Dr. {a['doctor_name']} ({a['department']})")
            c1, c2 = st.columns(2)
            with c1.expander("Reschedule"):
                day = st.date_input("New date", max(a["appt_date"], today()), min_value=today(),
                                    key=f"rd{a['appt_id']}")
                slots = hospital.free_slots(db(), a["doctor_id"], day, a["appt_id"])
                if slots:
                    slot = st.selectbox("New time", slots, key=f"rt{a['appt_id']}")
                    if st.button("Confirm new time", key=f"rb{a['appt_id']}"):
                        run(lambda a=a: appts.reschedule(db(), user(), a["appt_id"], day, slot),
                            "Appointment rescheduled.")
                else:
                    st.caption("No free slots that day.")
            with c2.expander("Cancel"):
                if st.button("Yes, cancel this appointment", key=f"cb{a['appt_id']}"):
                    run(lambda a=a: appts.cancel(db(), user(), a["appt_id"], "Cancelled by patient"),
                        "Appointment cancelled.")
    st.subheader("Rate your recent visits")
    rated = {f["appt_id"] for f in communication.recent_feedback(db(), limit=10000)
             if f["patient_id"] == user().patient_id}
    to_rate = [a for a in rows if a["status"] == "Completed" and a["appt_id"] not in rated][:3]
    if not to_rate:
        st.caption("Nothing to rate.")
    for a in to_rate:
        with st.form(f"fb{a['appt_id']}"):
            st.write(f"Dr. {a['doctor_name']} · {a['appt_date']:%d %b %Y}")
            stars = st.radio("Rating", [5, 4, 3, 2, 1], horizontal=True,
                             format_func=lambda n: "★" * n + "☆" * (5 - n),
                             key=f"st{a['appt_id']}")
            comment = st.text_input("Comment (optional)", key=f"cm{a['appt_id']}")
            if st.form_submit_button("Submit rating"):
                run(lambda a=a, stars=stars, comment=comment: communication.submit_feedback(
                    db(), user(), a["appt_id"], stars, comment), "Thank you for your feedback!")
    st.subheader("All appointments")
    data_table([{"#": a["appt_id"], "Date": a["appt_date"], "Time": a["time_slot"],
                 "Doctor": f"Dr. {a['doctor_name']}", "Department": a["department"],
                 "Status": a["status"]} for a in rows], "mya", filters=("Status",))


def records():
    st.header("📁 My Medical Records")
    p = _me()
    hosp = settings()
    tab_v, tab_rx, tab_lab = st.tabs(["Visits", "Prescriptions", "Lab reports"])
    with tab_v:
        hist = clinical.visit_history(db(), p.patient_id)
        if not hist:
            st.caption("No visits yet.")
        for v in hist:
            with st.expander(f"{v['created_at']:%d %b %Y} · Dr. {v['doctor_name']} "
                             f"({v['department']}) · {v['diagnosis']}"):
                if v["follow_up_date"]:
                    st.write(f"Follow-up on {v['follow_up_date']:%d %b %Y}")
                if v["prescription"]:
                    for i in v["prescription"]["items"]:
                        st.write(f"💊 {i['medicine_name']} — {i['dosage']} for "
                                 f"{i['duration_days']} days · {i['instructions'] or ''}")
    with tab_rx:
        rx = clinical.list_prescriptions(db(), p.patient_id)
        if not rx:
            st.caption("No prescriptions yet.")
        for r in rx:
            pr = clinical.get_prescription(db(), r["presc_id"])
            doctor = hospital.get_doctor(db(), pr["doctor_id"])
            c1, c2 = st.columns([4, 1])
            c1.write(f"#{r['presc_id']} · {r['created_at']:%d %b %Y} · Dr. {r['doctor_name']} · "
                     f"{r['diagnosis']}")
            with c2:
                download_pdf("PDF", pdfs.prescription_pdf(
                    hosp, pr, pr["items"], {"diagnosis": pr["diagnosis"],
                                            "follow_up_date": pr["follow_up_date"]}, p, doctor),
                    f"prescription_{r['presc_id']}.pdf", f"prx{r['presc_id']}")
    with tab_lab:
        labs = clinical.list_lab_orders(db(), patient_id=p.patient_id)
        if not labs:
            st.caption("No lab tests yet.")
        for lab in labs:
            c1, c2, c3 = st.columns([4, 1, 1])
            c1.write(f"🧪 {lab['test_name']} · {lab['ordered_at']:%d %b %Y} · {lab['status']}")
            if lab["status"] == "Completed":
                with c2:
                    download_pdf("PDF", pdfs.lab_report_pdf(hosp, lab, p),
                                 f"lab_{lab['order_id']}.pdf", f"lab{lab['order_id']}")
                if lab["result_file"] and files.exists(lab["result_file"]):
                    c3.download_button("File", files.read_bytes(lab["result_file"]),
                                       file_name=lab["result_file"].split("/")[-1],
                                       key=f"labf{lab['order_id']}")


def bills():
    st.header("💳 Bills & Payments")
    p = _me()
    rows = billing.list_invoices(db(), patient_id=p.patient_id)
    pending = [r for r in rows if r["payment_status"] == "Pending"]
    if pending:
        st.subheader("To pay")
        for inv in pending:
            with st.container(border=True):
                st.markdown(f"**{inv['invoice_no']}** · {inv['invoice_type']} · "
                            f"{inv['created_at']:%d %b %Y} · **{money(inv['total'])}**")
                with st.expander("💳 Pay online"):
                    st.caption("DEMO payment gateway (like Razorpay test mode) — no real money.")
                    method = st.radio("Method", ["UPI", "Card", "Net banking"], horizontal=True,
                                      key=f"pm{inv['invoice_id']}")
                    if method == "UPI":
                        st.text_input("UPI ID", "demo@upi", key=f"upi{inv['invoice_id']}")
                    elif method == "Card":
                        c1, c2, c3 = st.columns([3, 1, 1])
                        c1.text_input("Card number", "4111 1111 1111 1111", key=f"cn{inv['invoice_id']}")
                        c2.text_input("Expiry", "12/30", key=f"ce{inv['invoice_id']}")
                        c3.text_input("CVV", "123", type="password", key=f"cv{inv['invoice_id']}")
                    if st.button(f"Pay {money(inv['total'])}", type="primary",
                                 key=f"pay{inv['invoice_id']}"):
                        run(lambda inv=inv, method=method: billing.pay_online(
                            db(), user(), inv["invoice_id"], method),
                            lambda ref: f"Payment successful! Reference {ref}")
    else:
        st.success("No pending bills. 🎉")
    st.subheader("All invoices")
    data_table([{"Invoice": r["invoice_no"], "Date": r["created_at"], "Type": r["invoice_type"],
                 "Total": float(r["total"]), "Status": r["payment_status"],
                 "Mode": r["payment_mode"]} for r in rows], "myinv", filters=("Type", "Status"))
    if rows:
        opts = {f"{r['invoice_no']} · {money(r['total'])}": r["invoice_id"] for r in rows}
        inv = billing.get_invoice(db(), opts[st.selectbox("Download invoice", list(opts.keys()))])
        download_pdf("⬇ Invoice PDF", pdfs.invoice_pdf(settings(), inv, inv["items"]),
                     f"{inv['invoice_no']}.pdf", "myinvpdf")


def profile():
    st.header("🙍 My Profile")
    p = _me()
    st.write(f"**{p.name}** · {p.patient_id} · {p.age} yrs · {p.gender} · 📞 {p.phone} · "
             f"✉️ {p.email or '-'}")
    st.caption("To change your name, date of birth or phone, please contact the reception.")
    with st.form("myprofile"):
        c1, c2 = st.columns(2)
        blood = c1.selectbox("Blood group", BLOOD_GROUPS, BLOOD_GROUPS.index(p.blood_group))
        allergies = c2.text_input("Allergies", p.allergies, placeholder="e.g. Penicillin, peanuts")
        em_name = c1.text_input("Emergency contact name", p.emergency_name)
        em_phone = c2.text_input("Emergency contact phone", p.emergency_phone)
        address = st.text_input("Address", p.address)
        if st.form_submit_button("Save profile", type="primary"):
            run(lambda: patients.update_medical_profile(db(), user(), p.patient_id, blood,
                                                        allergies, em_name, em_phone, address),
                "Profile saved.")
