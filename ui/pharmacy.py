"""Pharmacist screens."""

from datetime import timedelta

import streamlit as st

from medical import charts, exports, pdfs
from medical.services import billing, clinical, patients, pharmacy, reports
from medical.utils import MEDICINE_CATEGORIES, PAYMENT_MODES, money, today
from ui.common import (chart, data_table, db, dark, download_pdf, flash, money_cols,
                       notices_panel, patient_card, run, settings, user)


def _invoice_download(invoice_id, key):
    inv = billing.get_invoice(db(), invoice_id)
    download_pdf(f"🖨️ Bill {inv['invoice_no']} (PDF)", pdfs.invoice_pdf(settings(), inv, inv["items"]),
                 f"{inv['invoice_no']}.pdf", key)


# =====================================================================
#  Dashboard
# =====================================================================
def dashboard():
    st.header("💊 Pharmacy Dashboard")
    notices_panel("pharmacist")
    al = pharmacy.alerts(db())
    pending = clinical.list_prescriptions(db(), statuses=("Pending", "Partially Dispensed"))
    sales_today = reports.medicine_sales(db(), today(), today())
    c = st.columns(4)
    c[0].metric("Prescriptions to dispense", len(pending))
    c[1].metric("Low / out of stock", len(al["low"]))
    c[2].metric("Expiring in 30 days", len(al["expiring"]))
    c[3].metric("Sales today", money(sum(float(s["amount"]) for s in sales_today)))
    left, right = st.columns(2)
    with left:
        st.subheader("⚠️ Low stock")
        st.dataframe(al["low"], hide_index=True, width="stretch") if al["low"] else st.success("All good.")
        st.subheader("⏳ Expiring within 30 days")
        if al["expiring"]:
            st.dataframe([{"Medicine": m.name, "Batch": m.batch_no, "Expiry": str(m.expiry_date),
                           "Qty": m.quantity} for m in al["expiring"]], hide_index=True,
                         width="stretch")
        else:
            st.success("Nothing expiring soon.")
        if al["expired"]:
            st.warning(f"{len(al['expired'])} expired batch(es) still in stock — write them off "
                     "in Inventory.")
    with right:
        f = today() - timedelta(days=29)
        sales = reports.medicine_sales(db(), f, today())[:10]
        chart(charts.bar([s["medicine"] for s in sales], [float(s["amount"]) for s in sales],
                         "Top medicines - 30 days (Rs.)", dark=dark(), horizontal=True, color=2))
        st.subheader("Waiting prescriptions")
        for p in pending[:8]:
            st.write(f"#{p['presc_id']} · {p['patient_name']} ({p['patient_id']}) · "
                     f"Dr. {p['doctor_name']} · {p['status']}")


# =====================================================================
#  Inventory
# =====================================================================
def inventory():
    st.header("📦 Medicine Inventory")
    meds = pharmacy.list_medicines(db())
    data_table([m.to_dict() for m in meds], "inv", filters=("Category", "Status"),
               page_size=20, export_name="Inventory")
    if not meds:
        return
    c1, c2 = st.columns(2)
    with c1.container(border=True):
        st.subheader("Edit batch")
        opts = {f"{m.name} · {m.batch_no} · exp {m.expiry_date} · qty {m.quantity}": m for m in meds}
        m = opts[st.selectbox("Batch", list(opts.keys()), key="edit_batch")]
        with st.form("edit_med"):
            price = st.number_input("Selling price / unit", 0.01, 100000.0, float(m.price), 0.5)
            reorder = st.number_input("Reorder level (total units)", 0, 100000, m.reorder_level)
            cat = st.selectbox("Category", MEDICINE_CATEGORIES,
                               MEDICINE_CATEGORIES.index(m.category)
                               if m.category in MEDICINE_CATEGORIES else 0)
            if st.form_submit_button("Save"):
                run(lambda: pharmacy.update_medicine(db(), user(), m.item_id, price, reorder, cat),
                    "Medicine updated.")
    with c2.container(border=True):
        st.subheader("Write off expired")
        expired = [x for x in meds if x.is_expired() and x.quantity > 0]
        if not expired:
            st.caption("No expired stock.")
        for x in expired:
            if st.button(f"Write off {x.name} · {x.batch_no} ({x.quantity} units)",
                         key=f"wo{x.item_id}"):
                run(lambda x=x: pharmacy.write_off_expired(db(), user(), x.item_id),
                    f"{x.name} batch {x.batch_no} written off.")
    st.caption("To add new stock use **Suppliers & Purchases → Purchase entry**.")


# =====================================================================
#  Dispense
# =====================================================================
def dispense():
    st.header("💉 Dispense Prescription")
    pid = st.text_input("Patient ID (or scan / type)", placeholder="PAT-2026-0001").strip().upper()
    pending = clinical.list_prescriptions(db(), statuses=("Pending", "Partially Dispensed"))
    if pid:
        pending = [p for p in pending if p["patient_id"] == pid]
        try:
            patient_card(patients.get_patient(db(), pid))
        except Exception:
            st.warning("Patient not found.")
            return
    if not pending:
        st.info("No prescriptions waiting" + (" for this patient." if pid else "."))
        last = st.session_state.get("last_pharm_inv")
        if last:
            _invoice_download(last, "lastdisp")
        return
    opts = {f"#{p['presc_id']} · {p['created_at']:%d %b %H:%M} · {p['patient_name']} · "
            f"Dr. {p['doctor_name']} · {p['status']}": p["presc_id"] for p in pending}
    presc_id = opts[st.selectbox("Prescription", list(opts.keys()))]
    pr = clinical.get_prescription(db(), presc_id)
    st.caption(f"Diagnosis: {pr['diagnosis']} · Advice: {pr['instructions'] or '-'}")
    stock = {r["name"]: int(r["qty"]) for r in pharmacy.stock_by_name(db())}
    prices = {r["name"]: float(r["price"]) for r in pharmacy.stock_by_name(db())}
    with st.form(f"disp{presc_id}"):
        quantities, est = {}, 0.0
        for it in pr["items"]:
            remaining = it["quantity"] - it["dispensed_qty"]
            have = stock.get(it["medicine_name"], 0)
            c1, c2 = st.columns([4, 1])
            c1.markdown(f"**{it['medicine_name']}** · {it['dosage']} × {it['duration_days']} days · "
                        f"prescribed {it['quantity']}, given {it['dispensed_qty']} · "
                        f"stock **{have}**" + (" ⚠️" if have < remaining else ""))
            quantities[it["item_id"]] = c2.number_input(
                "Give now", 0, max(0, remaining), min(remaining, have),
                key=f"q{it['item_id']}", disabled=remaining == 0, label_visibility="collapsed")
            est += quantities[it["item_id"]] * prices.get(it["medicine_name"], 0)
        c1, c2 = st.columns(2)
        discount = c1.number_input("Discount (Rs.)", 0.0, 100000.0, 0.0, 5.0)
        mode = c2.selectbox("Payment mode", list(PAYMENT_MODES) + ["Pending"])
        st.caption(f"Approx. amount before tax: {money(est)}")
        if st.form_submit_button("Dispense & bill", type="primary"):
            res = run(lambda: pharmacy.dispense(db(), user(), presc_id, quantities, mode, discount),
                      rerun=False)
            if res:
                st.session_state.last_pharm_inv = res[0]
                flash(f"{res[2]} · bill {res[1]} created. Stock updated.")
                st.rerun()
    last = st.session_state.get("last_pharm_inv")
    if last:
        _invoice_download(last, "lastdisp2")


# =====================================================================
#  Counter sale + returns
# =====================================================================
def counter():
    st.header("🧾 Counter Sale & Returns")
    tab_sale, tab_return = st.tabs(["Counter sale (no prescription)", "Returns"])
    with tab_sale:
        stock = [r for r in pharmacy.stock_by_name(db()) if int(r["qty"]) > 0]
        cart = st.session_state.setdefault("cart", [])
        with st.form("cart_add", clear_on_submit=True):
            c1, c2 = st.columns([4, 1])
            names = {f"{r['name']} · {money(r['price'])} · {int(r['qty'])} in stock": r["name"]
                     for r in stock}
            pick = c1.selectbox("Medicine", list(names.keys()))
            qty = c2.number_input("Qty", 1, 10000, 1)
            if st.form_submit_button("➕ Add to bill"):
                cart.append((names[pick], int(qty)))
        for i, (name, qty) in enumerate(cart):
            c1, c2 = st.columns([5, 1])
            c1.write(f"{i + 1}. {name} × {qty}")
            if c2.button("Remove", key=f"cr{i}"):
                cart.pop(i)
                st.rerun()
        c1, c2, c3, c4 = st.columns(4)
        customer = c1.text_input("Customer name")
        pid = c2.text_input("or Patient ID").strip().upper()
        discount = c3.number_input("Discount", 0.0, 100000.0, 0.0, 5.0)
        mode = c4.selectbox("Payment", PAYMENT_MODES)
        if st.button("Create bill", type="primary", disabled=not cart):
            res = run(lambda: pharmacy.counter_sale(db(), user(), cart, customer, pid or None, mode,
                                                    discount), rerun=False)
            if res:
                st.session_state.cart = []
                st.session_state.last_counter = res[0]
                flash(f"Bill {res[1]} created.")
                st.rerun()
        if st.session_state.get("last_counter"):
            _invoice_download(st.session_state.last_counter, "lastcounter")
    with tab_return:
        bills = billing.list_invoices(db(), invoice_type="Pharmacy",
                                      date_from=today() - timedelta(days=30), limit=500)
        if not bills:
            st.info("No pharmacy bills in the last 30 days.")
        else:
            opts = {f"{b['invoice_no']} · {b['created_at']:%d %b} · "
                    f"{b['patient_name'] or b['customer_name']} · {money(b['total'])}": b
                    for b in bills}
            b = opts[st.selectbox("Bill", list(opts.keys()))]
            items = [i for i in pharmacy.returnable_items(db(), b["invoice_id"]) if i["returnable"] > 0]
            if not items:
                st.caption("Nothing left to return on this bill.")
            else:
                iopts = {f"{i['description']} (can return {int(i['returnable'])})": i for i in items}
                with st.form("ret"):
                    it = iopts[st.selectbox("Item", list(iopts.keys()))]
                    qty = st.number_input("Quantity to return", 1, int(it["returnable"]), 1)
                    reason = st.text_input("Reason")
                    if st.form_submit_button("Process return"):
                        run(lambda: pharmacy.return_medicine(db(), user(), b["invoice_id"],
                                                             it["med_id"], qty, reason),
                            lambda refund: f"Return saved. Refund {money(refund)}.")
        st.subheader("Recent returns")
        data_table(money_cols(pharmacy.list_returns(db()), "refund_amount"), "rets", search=False)


# =====================================================================
#  Suppliers & purchases
# =====================================================================
def suppliers():
    st.header("🚚 Suppliers & Purchases")
    tab_p, tab_s, tab_hist = st.tabs(["Purchase entry", "Suppliers", "Purchase history"])
    sups = pharmacy.list_suppliers(db(), active_only=True)
    with tab_p:
        if not sups:
            st.warning("Add a supplier first.")
        else:
            existing = sorted({m.name: m for m in pharmacy.list_medicines(db())}.values(),
                              key=lambda m: m.name)
            mode = st.radio("Medicine", ["Existing medicine", "New medicine"], horizontal=True)
            with st.form("purchase", clear_on_submit=True):
                c1, c2, c3 = st.columns(3)
                sup = c1.selectbox("Supplier", sups, format_func=lambda s: s["name"])
                if mode == "Existing medicine" and existing:
                    m = c2.selectbox("Medicine", existing, format_func=lambda m: m.name)
                    name, cat, reorder = m.name, m.category, m.reorder_level
                    c3.text_input("Category", cat, disabled=True)
                else:
                    name = c2.text_input("Medicine name")
                    cat = c3.selectbox("Category", MEDICINE_CATEGORIES)
                    reorder = 20
                c1, c2, c3 = st.columns(3)
                batch = c1.text_input("Batch no.")
                expiry = c2.date_input("Expiry date", today() + timedelta(days=365),
                                       min_value=today() + timedelta(days=1))
                qty = c3.number_input("Quantity", 1, 100000, 100)
                c1, c2, c3 = st.columns(3)
                cost = c1.number_input("Cost price / unit", 0.01, 100000.0, 1.0, 0.5)
                sell = c2.number_input("Selling price / unit", 0.01, 100000.0, 1.5, 0.5)
                inv_no = c3.text_input("Supplier invoice no.")
                if st.form_submit_button("Save purchase", type="primary"):
                    run(lambda: pharmacy.record_purchase(db(), user(), sup["supplier_id"], name,
                                                         cat, batch, expiry, qty, cost, sell,
                                                         inv_no, today(), reorder),
                        f"Stock added: {name} × {qty}.")
    with tab_s:
        data_table([{"ID": s["supplier_id"], "Name": s["name"], "Phone": s["phone"],
                     "Email": s["email"], "Address": s["address"],
                     "Active": "Yes" if s["is_active"] else "No"}
                    for s in pharmacy.list_suppliers(db())], "sups", search=False)
        with st.form("sup_add", clear_on_submit=True):
            st.subheader("Add supplier")
            c1, c2 = st.columns(2)
            n = c1.text_input("Name")
            ph = c2.text_input("Phone")
            em = c1.text_input("Email")
            ad = c2.text_input("Address")
            if st.form_submit_button("Add supplier"):
                run(lambda: pharmacy.save_supplier(db(), user(), n, ph, em, ad), f"{n} added.")
    with tab_hist:
        data_table(money_cols(pharmacy.list_purchases(db()), "cost_price", "total"), "purch",
                   filters=("supplier",), export_name="Purchases")


# =====================================================================
#  Stock reports
# =====================================================================
def stock_reports():
    st.header("📑 Stock Reports")
    c1, c2 = st.columns(2)
    f = c1.date_input("From", today() - timedelta(days=29), key="sr_f")
    t = c2.date_input("To", today(), key="sr_t")
    sales = money_cols(reports.medicine_sales(db(), f, t), "amount")
    for s in sales:
        s["units"] = int(s["units"])
    returns = money_cols(pharmacy.list_returns(db()), "refund_amount")
    returns = [r for r in returns if f <= r["returned_at"].date() <= t]
    al = pharmacy.alerts(db())
    expired = [m.to_dict() for m in al["expired"]]
    expiring = [m.to_dict() for m in al["expiring"]]
    stock_value = sum(m.quantity * m.price for m in pharmacy.list_medicines(db()) if not m.is_expired())
    c = st.columns(4)
    c[0].metric("Sales", money(sum(s["amount"] for s in sales)))
    c[1].metric("Units sold", sum(s["units"] for s in sales))
    c[2].metric("Refunds", money(sum(r["refund_amount"] for r in returns)))
    c[3].metric("Stock value", money(stock_value))
    tabs = st.tabs(["Sales", "Returns", "Expired", "Expiring soon", "Low stock"])
    with tabs[0]:
        data_table(sales, "sr_sales")
    with tabs[1]:
        data_table(returns, "sr_ret")
    with tabs[2]:
        data_table(expired, "sr_exp", empty="No expired stock.")
    with tabs[3]:
        data_table(expiring, "sr_expg", empty="Nothing expiring in 30 days.")
    with tabs[4]:
        data_table(al["low"], "sr_low", empty="No low stock.")
    c1, c2 = st.columns(2)
    c1.download_button("⬇ Excel", exports.to_excel({"Sales": sales, "Returns": returns,
                                                    "Expired": expired, "Expiring": expiring,
                                                    "Low stock": al["low"]}),
                       file_name=f"stock_report_{f}_{t}.xlsx")
    c2.download_button("⬇ PDF", pdfs.table_report_pdf(settings(), f"Stock Report {f} to {t}", [
        ("Sales", ["Medicine", "Units", "Amount"],
         [(s["medicine"], s["units"], money(s["amount"])) for s in sales]),
        ("Returns", ["Date", "Invoice", "Medicine", "Qty", "Refund"],
         [(str(r["returned_at"])[:10], r["invoice_no"], r["medicine"], r["quantity"],
           money(r["refund_amount"])) for r in returns]),
        ("Expired", ["Medicine", "Batch", "Expiry", "Qty"],
         [(m["Medicine"], m["Batch"], m["Expiry"], m["Qty"]) for m in expired]),
        ("Expiring within 30 days", ["Medicine", "Batch", "Expiry", "Qty"],
         [(m["Medicine"], m["Batch"], m["Expiry"], m["Qty"]) for m in expiring]),
        ("Low stock", ["Medicine", "Stock", "Reorder level"],
         [(x["Medicine"], x["Stock"], x["Reorder level"]) for x in al["low"]]),
    ]), file_name=f"stock_report_{f}_{t}.pdf", mime="application/pdf")
