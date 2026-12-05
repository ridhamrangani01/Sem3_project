"""
Shared UI helpers: tables with search / filters / pagination, charts, messages,
patient picker, notices, downloads.
"""

from datetime import date, datetime
from decimal import Decimal

import matplotlib.pyplot as plt
import streamlit as st

from medical import exports
from medical.exceptions import MedicalError
from medical.services import communication, core, patients


# ---------------------------------------------------------------------
#  Context
# ---------------------------------------------------------------------
def db():
    return st.session_state.db


def user():
    return st.session_state.user


def dark():
    return st.session_state.get("dark_mode", False)


def settings():
    return core.get_settings(db())


# ---------------------------------------------------------------------
#  Messages that survive st.rerun()
# ---------------------------------------------------------------------
def flash(message, kind="success"):
    st.session_state.setdefault("_flash", []).append((kind, message))


def show_flash():
    for kind, message in st.session_state.pop("_flash", []):
        getattr(st, kind)(message, icon={"success": "✅", "error": "❌", "warning": "⚠️",
                                          "info": "ℹ️"}.get(kind))


def run(action, success=None, rerun=True):
    """Run an action; show MedicalError messages nicely. Returns the result or None."""
    try:
        result = action()
    except MedicalError as e:
        st.error(e.message, icon="❌")
        return None
    except (ValueError, TypeError) as e:
        st.error(f"Please check the values you entered. ({e})", icon="❌")
        return None
    if success:
        flash(success(result) if callable(success) else success)
    if rerun:
        st.rerun()
    return result


# ---------------------------------------------------------------------
#  Tables
# ---------------------------------------------------------------------
def _plain(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.isoformat()
    return value


def data_table(rows, key, search=True, filters=(), page_size=15, export_name=None,
               columns=None, height=None, empty="No records found."):
    """
    rows: list of dicts. filters: column names to offer a dropdown filter for.
    Shows search box, filters, pagination and an Excel download.
    Returns the filtered rows.
    """
    rows = [{k: _plain(v) for k, v in r.items() if columns is None or k in columns}
            for r in rows]
    if columns:
        rows = [{c: r.get(c) for c in columns} for r in rows]
    _fix_mixed_columns(rows)

    if search or filters:
        cols = st.columns([3] + [2] * len(filters)) if filters else [st.container()]
        if search:
            text = cols[0].text_input("🔍 Search", key=f"{key}_search",
                                      placeholder="Type to search...",
                                      label_visibility="collapsed").strip().lower()
            if text:
                rows = [r for r in rows if any(text in str(v).lower() for v in r.values())]
        for i, col_name in enumerate(filters, start=1):
            options = sorted({str(r.get(col_name)) for r in rows if r.get(col_name) is not None})
            choice = cols[i].selectbox(col_name, ["All"] + options, key=f"{key}_f_{col_name}",
                                       label_visibility="collapsed",
                                       format_func=lambda o, c=col_name: f"{c}: {o}")
            if choice != "All":
                rows = [r for r in rows if str(r.get(col_name)) == choice]

    if not rows:
        st.info(empty)
        return rows
    total = len(rows)
    pages = (total + page_size - 1) // page_size
    page = 1
    if pages > 1:
        left, right = st.columns([4, 1])
        page = right.number_input("Page", 1, pages, 1, key=f"{key}_page",
                                  label_visibility="collapsed")
        left.caption(f"Showing {(page - 1) * page_size + 1}-{min(page * page_size, total)} "
                     f"of {total} · page {page}/{pages}")
    else:
        st.caption(f"{total} record(s)")
    start = (page - 1) * page_size
    extra = {"height": height} if height else {}
    st.dataframe(rows[start:start + page_size], hide_index=True, width="stretch", **extra)
    if export_name:
        st.download_button("⬇ Excel", exports.to_excel({export_name: rows}),
                           file_name=f"{export_name.lower().replace(' ', '_')}.xlsx",
                           key=f"{key}_xlsx")
    return rows


def _fix_mixed_columns(rows):
    """A column with both numbers and text cannot be shown -> turn it all into text."""
    if not rows:
        return
    for col in rows[0].keys():
        kinds = {type(r.get(col)).__name__ for r in rows if r.get(col) not in (None, "")}
        numeric = kinds & {"int", "float"}
        if numeric and kinds - {"int", "float"}:
            for r in rows:
                r[col] = "" if r.get(col) is None else str(r[col])
        elif numeric:
            for r in rows:
                if r.get(col) == "":
                    r[col] = None


# ---------------------------------------------------------------------
#  Charts
# ---------------------------------------------------------------------
def chart(fig, where=None):
    (where or st).pyplot(fig, width="stretch")
    plt.close(fig)


# ---------------------------------------------------------------------
#  Pickers
# ---------------------------------------------------------------------
def patient_picker(key, label="Patient", default_id=None):
    """Search box + select. Returns a Patient or None."""
    text = st.text_input(f"Find {label.lower()} (ID, name, phone or email)", key=f"{key}_q",
                         value=default_id or "")
    found = patients.search_patients(db(), text, limit=30)
    if not found:
        st.warning("No patient found. Check the spelling or register the patient.")
        return None
    options = {p.display_info() + f" · {p.phone}": p for p in found}
    choice = st.selectbox(label, list(options.keys()), key=f"{key}_sel")
    return options[choice]


def patient_card(p, show_contact=True):
    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4)
        c1.markdown(f"**{p.name}**  \n`{p.patient_id}`")
        c2.markdown(f"**Age/Sex**  \n{p.age} yrs · {p.gender}")
        c3.markdown(f"**Blood group**  \n{p.blood_group}")
        if show_contact:
            c4.markdown(f"**Phone**  \n{p.phone}")
        if p.allergies:
            st.error(f"**Allergies:** {p.allergies}", icon="⚠️")


def notices_panel(audience):
    rows = communication.list_notices(db(), audience)
    if rows:
        with st.expander(f"📢 Notices ({len(rows)})", expanded=True):
            for n in rows[:5]:
                st.markdown(f"**{n['title']}** · _{n['created_at']:%d %b %Y}_  \n{n['message']}")


def download_pdf(label, data, filename, key):
    st.download_button(label, data, file_name=filename, mime="application/pdf", key=key)


def money_cols(rows, *columns):
    for r in rows:
        for c in columns:
            if r.get(c) is not None:
                r[c] = float(r[c])
    return rows
