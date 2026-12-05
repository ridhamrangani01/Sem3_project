"""Doctor screens."""

from datetime import timedelta

import streamlit as st

from medical import charts, files, pdfs
from medical.models import PrescriptionItem
from medical.services import appointments as appts
from medical.services import clinical, communication, hospital, patients, pharmacy, reports
from medical.utils import DOSAGES, FOLLOW_UP_DAYS, WEEK_DAYS, make_slots, today
from ui.common import (chart, data_table, db, dark, download_pdf, notices_panel, patient_card,
                       patient_picker, run, settings, user)


def _me():
    return hospital.get_doctor(db(), user().doctor_id)


# =====================================================================
#  Dashboard + queue
# =====================================================================
def dashboard():
    me = _me()
    st.header(f"👨‍⚕️ Good day, Dr. {me.name.split()[0]}")
    notices_panel("doctor")
    q = appts.queue(db(), me.doctor_id)
    waiting = [r for r in q if r["status"] == "Waiting"]
    current = next((r for r in q if r["status"] == "With Doctor"), None)
    done = [r for r in q if r["status"] == "Completed"]
    rating = communication.doctor_ratings(db(), me.doctor_id)
    c = st.columns(4)
    c[0].metric("Today's appointments", len(q))
    c[1].metric("Waiting", len(waiting))
    c[2].metric("Completed", len(done))
    c[3].metric("My rating", f"{float(rating['avg_rating']):.1f} ★" if rating and
                rating["avg_rating"] else "-", f"{rating['reviews'] if rating else 0} reviews",
                delta_color="off")

    with st.container(border=True):
        st.subheader("🎫 Patient queue")
        if current:
            st.success(f"**Now with you:** Token {current['token_no']} · "
                       f"{current['patient_name']} ({current['patient_id']})")
            if st.button("Open consultation ➡", type="primary"):
                st.session_state.consult_appt = current["appt_id"]
                st.session_state.nav_request = "consultation"
                st.rerun()
        elif waiting:
            if st.button(f"📣 Call next patient (Token {waiting[0]['token_no']})", type="primary"):
                result = run(lambda: appts.call_next(db(), user(), me.doctor_id), rerun=False)
                if result:
                    st.session_state.consult_appt = result[0]
                    st.session_state.nav_request = "consultation"
                    st.rerun()
        else:
            st.info("No patient is waiting right now.")
        data_table([{"Token": str(r["token_no"] or "-"), "Time": r["time_slot"],
                     "Patient": r["patient_name"], "ID": r["patient_id"],
                     "Reason": r["reason"] or "", "Status": r["status"]} for r in q],
                   "dq", search=False, page_size=20, empty="No appointments today.")

    daily = reports.daily_appointments(db(), 30, me.doctor_id)
    left, right = st.columns(2)
    chart(charts.bar([d.strftime("%d") for d, _ in daily], [n for _, n in daily],
                     "My appointments - last 30 days", dark=dark(), color=1), left)
    with right:
        st.subheader("Recent feedback")
        fb = communication.recent_feedback(db(), me.doctor_id, 5)
        if not fb:
            st.caption("No feedback yet.")
        for f in fb:
            st.markdown(f"{'★' * f['rating']}{'☆' * (5 - f['rating'])} · "
                        f"{f['created_at']:%d %b} — {f['comment'] or '_no comment_'}")


# =====================================================================
#  Consultation
# =====================================================================
def _history_view(patient_id, key):
    hist = clinical.visit_history(db(), patient_id)
    vit = clinical.vitals_history(db(), patient_id, 10)
    t1, t2, t3 = st.tabs([f"Past visits ({len(hist)})", f"Vitals ({len(vit)})", "Lab reports"])
    with t1:
        if not hist:
            st.caption("No previous visits.")
        for v in hist[:20]:
            title = (f"{v['created_at']:%d %b %Y} · Dr. {v['doctor_name']} ({v['department']}) "
                     f"· {v['diagnosis']}")
            with st.expander(title):
                if v["notes"]:
                    st.write(f"**Notes:** {v['notes']}")
                if v["follow_up_date"]:
                    st.write(f"**Follow-up:** {v['follow_up_date']}")
                p = v["prescription"]
                if p:
                    st.write(f"**Prescription** ({p['status']})")
                    st.dataframe([{"Medicine": i["medicine_name"], "Dosage": i["dosage"],
                                   "Days": i["duration_days"], "Qty": i["quantity"]}
                                  for i in p["items"]], hide_index=True, width="stretch")
                for lab in v["labs"]:
                    st.write(f"🧪 {lab['test_name']}: {lab['status']} — "
                             f"{lab['result_notes'] or 'awaiting result'}")
    with t2:
        if vit:
            st.dataframe([{"When": v["recorded_at"].strftime("%d %b %Y %H:%M"), "BP": v["bp"],
                           "Sugar": float(v["sugar"]) if v["sugar"] else None,
                           "Weight": float(v["weight"]) if v["weight"] else None,
                           "Temp °F": float(v["temperature"]) if v["temperature"] else None,
                           "Pulse": v["pulse"]} for v in vit], hide_index=True, width="stretch")
        else:
            st.caption("No vitals recorded.")
    with t3:
        _lab_list(patient_id, key)


def _lab_list(patient_id, key, doctor_id=None):
    labs = clinical.list_lab_orders(db(), patient_id=patient_id, doctor_id=doctor_id)
    if not labs:
        st.caption("No lab tests.")
    for lab in labs:
        c1, c2 = st.columns([4, 1])
        c1.markdown(f"**{lab['test_name']}** · ordered {lab['ordered_at']:%d %b %Y} · "
                    f"{lab['status']}  \n{lab['result_notes'] or ''}")
        if lab["result_file"] and files.exists(lab["result_file"]):
            c2.download_button("File", files.read_bytes(lab["result_file"]),
                               file_name=lab["result_file"].split("/")[-1],
                               key=f"{key}_lf{lab['order_id']}")


def consultation():
    me = _me()
    st.header("🩺 Consultation")
    q = [r for r in appts.queue(db(), me.doctor_id) if r["status"] != "Completed"]
    if not q:
        st.info("No open appointments today. Patients appear here after booking / check-in.")
        return
    labels = {f"Token {r['token_no'] or '-'} · {r['time_slot']} · {r['patient_name']} "
              f"({r['status']})": r["appt_id"] for r in q}
    ids = list(labels.values())
    pre = st.session_state.get("consult_appt")
    choice = st.selectbox("Appointment", list(labels.keys()),
                          ids.index(pre) if pre in ids else 0)
    appt_id = labels[choice]
    a = appts.get_appointment(db(), appt_id)
    p = patients.get_patient(db(), a["patient_id"])
    patient_card(p)
    if a["status"] == "Waiting" and st.button("Start consultation (mark 'With Doctor')"):
        run(lambda: appts.set_status(db(), user(), appt_id, "With Doctor"))
    if a["reason"]:
        st.caption(f"Reason for visit: {a['reason']}")
    vit = clinical.vitals_history(db(), p.patient_id, 1)
    if vit and vit[0]["appt_id"] == appt_id:
        v = vit[0]
        st.info(f"**Today's vitals** — BP {v['bp'] or '-'} · Sugar {v['sugar'] or '-'} · "
                f"Weight {v['weight'] or '-'} kg · Temp {v['temperature'] or '-'} °F · "
                f"Pulse {v['pulse'] or '-'}")
    with st.expander("📂 Patient history", expanded=False):
        _history_view(p.patient_id, f"c{appt_id}")

    # prescription builder (kept in session until saved)
    rx_key = f"rx_{appt_id}"
    st.session_state.setdefault(rx_key, [])
    st.subheader("💊 Prescription")
    stock = pharmacy.stock_by_name(db())
    names = [f"{r['name']}" for r in stock]
    qty_left = {r["name"]: int(r["qty"]) for r in stock}
    with st.form(f"add_med_{appt_id}", clear_on_submit=True):
        c1, c2, c3, c4 = st.columns([3, 1.3, 1, 2])
        med = c1.selectbox("Medicine (from pharmacy stock)", names,
                           format_func=lambda n: f"{n}  · {qty_left[n]} in stock")
        dosage = c2.selectbox("Dosage", DOSAGES)
        days = c3.number_input("Days", 1, 180, 5)
        note = c4.text_input("Instructions", "After food")
        if st.form_submit_button("➕ Add medicine"):
            st.session_state[rx_key].append(PrescriptionItem(med, dosage, days, note))
    items = st.session_state[rx_key]
    if items:
        for i, it in enumerate(items):
            c1, c2 = st.columns([6, 1])
            warn = " ⚠️ low stock" if qty_left.get(it.medicine_name, 0) < it.quantity else ""
            c1.write(f"{i + 1}. **{it.medicine_name}** — {it.dosage} × {it.duration_days} days "
                     f"= {it.quantity} units · _{it.instructions}_{warn}")
            if c2.button("Remove", key=f"rm_{appt_id}_{i}"):
                items.pop(i)
                st.rerun()
    else:
        st.caption("No medicines added (that's fine if none are needed).")

    tests = hospital.list_lab_tests(db())
    with st.form(f"consult_{appt_id}"):
        diagnosis = st.text_input("Diagnosis *")
        notes = st.text_area("Clinical notes")
        advice = st.text_area("Advice / instructions for the patient")
        c1, c2 = st.columns(2)
        test_names = c1.multiselect("Order lab tests", [t["name"] for t in tests])
        follow = c2.selectbox("Follow-up", FOLLOW_UP_DAYS,
                              format_func=lambda d: "No follow-up" if d == 0 else f"After {d} days")
        auto_book = c2.checkbox("Auto-book the follow-up appointment", True)
        submitted = st.form_submit_button("✅ Complete consultation", type="primary")
    if submitted:
        ids = [t["test_id"] for t in tests if t["name"] in test_names]
        res = run(lambda: clinical.complete_consultation(db(), user(), appt_id, diagnosis, notes,
                                                         items, advice, ids, follow, auto_book),
                  rerun=False)
        if res:
            st.session_state.pop(rx_key, None)
            st.session_state.pop("consult_appt", None)
            st.session_state.last_consult = res
            msg = "Consultation saved."
            if res.get("follow_up_appt"):
                msg += f" Follow-up booked on {res['follow_up_date']:%d %b %Y}."
            st.session_state.setdefault("_flash", []).append(("success", msg))
            st.rerun()

    last = st.session_state.get("last_consult")
    if last and last.get("presc_id"):
        _prescription_download(last["presc_id"], "last")


def _prescription_download(presc_id, key):
    pr = clinical.get_prescription(db(), presc_id)
    pdf = pdfs.prescription_pdf(settings(), pr, pr["items"],
                                {"diagnosis": pr["diagnosis"],
                                 "follow_up_date": pr["follow_up_date"]},
                                patients.get_patient(db(), pr["patient_id"]),
                                hospital.get_doctor(db(), pr["doctor_id"]))
    download_pdf(f"🖨️ Prescription PDF #{presc_id}", pdf, f"prescription_{presc_id}.pdf",
                 f"rxpdf_{key}_{presc_id}")


# =====================================================================
#  Patient history (search any patient)
# =====================================================================
def patient_history():
    st.header("📂 Patient History")
    p = patient_picker("hist")
    if not p:
        return
    patient_card(p)
    _history_view(p.patient_id, "h")
    rx = clinical.list_prescriptions(db(), p.patient_id)
    if rx:
        st.subheader("Prescription PDFs")
        for r in rx[:10]:
            _prescription_download(r["presc_id"], "h")


# =====================================================================
#  Lab results
# =====================================================================
def lab_results():
    st.header("🧪 Lab Results")
    status = st.radio("Show", ["Completed", "Ordered"], horizontal=True)
    rows = clinical.list_lab_orders(db(), status=status, doctor_id=user().doctor_id)
    data_table([{"Order": r["order_id"], "Ordered": r["ordered_at"], "Patient": r["patient_name"],
                 "Patient ID": r["patient_id"], "Test": r["test_name"], "Status": r["status"],
                 "Result": r["result_notes"] or "", "File": "Yes" if r["result_file"] else ""}
                for r in rows], "labs", filters=("Test",))
    files_rows = [r for r in rows if r["result_file"] and files.exists(r["result_file"])]
    if files_rows:
        opts = {f"#{r['order_id']} {r['patient_name']} - {r['test_name']}": r for r in files_rows}
        r = opts[st.selectbox("Download report file", list(opts.keys()))]
        st.download_button("⬇ Download", files.read_bytes(r["result_file"]),
                           file_name=r["result_file"].split("/")[-1])


# =====================================================================
#  Availability & leave
# =====================================================================
def schedule():
    me = _me()
    st.header("📅 Availability & Leave")
    with st.form("my_sched"):
        st.subheader("Weekly availability")
        days = st.multiselect("Working days", WEEK_DAYS, me.working_days)
        c1, c2, c3 = st.columns(3)
        times = make_slots("06:00", "23:30", 30)
        start = c1.selectbox("Start", times, times.index(me.start_time) if me.start_time in times else 6)
        end = c2.selectbox("End", times, times.index(me.end_time) if me.end_time in times else 14)
        lengths = [10, 15, 20, 30, 45, 60]
        slot = c3.selectbox("Slot (min)", lengths,
                            lengths.index(me.slot_minutes) if me.slot_minutes in lengths else 1)
        if st.form_submit_button("Save availability", type="primary"):
            run(lambda: hospital.update_doctor(db(), user(), me.doctor_id, working_days=days,
                                               start_time=start, end_time=end,
                                               slot_minutes=slot), "Availability updated.")
    st.subheader("Leave")
    with st.form("leave", clear_on_submit=True):
        c1, c2 = st.columns([1, 2])
        leave_date = c1.date_input("Date", today() + timedelta(days=1), min_value=today())
        reason = c2.text_input("Reason")
        cancel = st.checkbox("Cancel booked appointments on that day and notify the patients")
        if st.form_submit_button("Add leave"):
            run(lambda: hospital.add_leave(db(), user(), me.doctor_id, leave_date, reason, cancel),
                lambda n: f"Leave added for {leave_date}. "
                          + (f"{n} appointment(s) were on that day"
                             + (" and have been cancelled." if cancel else
                                " — please ask reception to reschedule them.") if n else ""))
    for lv in hospital.list_leaves(db(), me.doctor_id):
        c1, c2 = st.columns([4, 1])
        c1.write(f"🏖️ {lv['leave_date']:%a %d %b %Y} — {lv['reason'] or ''}")
        if c2.button("Remove", key=f"lv{lv['leave_id']}"):
            run(lambda lv=lv: hospital.remove_leave(db(), user(), lv["leave_id"]), "Leave removed.")
    st.subheader("Signature for prescriptions")
    if me.signature_path and files.exists(me.signature_path):
        st.image(files.path_of(me.signature_path), width=180)
    sig = st.file_uploader("Upload signature image (PNG/JPG)", type=["png", "jpg", "jpeg"])
    if sig and st.button("Save signature"):
        run(lambda: hospital.update_doctor(db(), user(), me.doctor_id, signature_path=files.save_upload(
            "uploads/signatures", sig.name, sig.getvalue())), "Signature saved.")
