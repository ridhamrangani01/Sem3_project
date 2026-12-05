"""
Nidaan — Hospital Management System (Streamlit app).

Run:   .venv/bin/streamlit run app.py
"""

from datetime import datetime, timedelta

import streamlit as st

from medical import branding, files, security
from medical.db import Database
from medical.exceptions import MedicalError
from medical.services import auth, core, hospital, patients
from medical.utils import BLOOD_GROUPS, GENDERS, today
from ui import admin, doctor, patient, pharmacy, reception
from ui.common import db, flash, run, show_flash, user

branding.build_assets()          # cut the logo files out of the brand PNGs (first run only)
st.set_page_config(page_title=f"{branding.NAME} · Hospital Management",
                   page_icon=branding.asset(branding.APP_ICON) or "🏥", layout="wide",
                   initial_sidebar_state="expanded")

# permission key -> (icon, page function)
PAGES = {
    "admin_dashboard": ("📊", admin.dashboard),
    "users": ("👥", admin.users_page),
    "permissions": ("🛡️", admin.permissions_page),
    "departments": ("🏥", admin.departments_page),
    "doctors_admin": ("🩺", admin.doctors_page),
    "lab_tests_admin": ("🧪", admin.lab_tests_page),
    "wards_admin": ("🛏️", admin.wards_page),
    "reports": ("📈", admin.reports_page),
    "audit_log": ("🕵️", admin.audit_page),
    "notices_admin": ("📢", admin.notices_page),
    "hospital_settings": ("⚙️", admin.settings_page),
    "backup": ("💾", admin.backup_page),
    "doctor_dashboard": ("🏠", doctor.dashboard),
    "consultation": ("🩺", doctor.consultation),
    "patient_history": ("📂", doctor.patient_history),
    "lab_results_doctor": ("🧪", doctor.lab_results),
    "my_schedule": ("📅", doctor.schedule),
    "reception_dashboard": ("🛎️", reception.dashboard),
    "register_patient": ("📝", reception.register_patient),
    "patients": ("🧑", reception.patients_page),
    "appointments": ("📅", reception.appointments_page),
    "queue": ("🎫", reception.queue_page),
    "vitals": ("❤️", reception.vitals_page),
    "billing": ("💰", reception.billing_page),
    "lab_desk": ("🧪", reception.lab_desk),
    "admissions": ("🛏️", reception.admissions_page),
    "reminders": ("🔔", reception.reminders_page),
    "pharmacy_dashboard": ("💊", pharmacy.dashboard),
    "inventory": ("📦", pharmacy.inventory),
    "dispense": ("💉", pharmacy.dispense),
    "pharmacy_billing": ("🧾", pharmacy.counter),
    "suppliers": ("🚚", pharmacy.suppliers),
    "stock_reports": ("📑", pharmacy.stock_reports),
    "patient_dashboard": ("🏠", patient.dashboard),
    "book_appointment": ("📅", patient.book),
    "my_appointments": ("🗓️", patient.my_appointments),
    "my_records": ("📁", patient.records),
    "my_bills": ("💳", patient.bills),
    "my_profile": ("🙍", patient.profile),
    "symptom_checker": ("🤖", reception.symptom_checker),
}
COMMON = {"notifications": ("🔔", "Notifications"), "account": ("🔐", "My Account")}
ROLE_TITLES = {"admin": "Super Admin", "doctor": "Doctor", "receptionist": "Receptionist",
               "pharmacist": "Pharmacist", "patient": "Patient"}


# =====================================================================
#  Theme
# =====================================================================
def apply_theme():
    """Brand colours for light / dark mode (Streamlit theme options, no CSS)."""
    wanted = branding.mode(st.session_state.get("dark_mode", False))
    options = {"base": wanted, **branding.THEMES[wanted]}
    changed = False
    for name, value in options.items():
        if st.get_option(f"theme.{name}") != value:
            st._config.set_option(f"theme.{name}", value)
            changed = True
    if changed:
        st.rerun()


def brand_logo(s, full=True):
    """Uploaded logo (Hospital Settings) if any, else the Nidaan logo for this mode."""
    if s.get("logo_path") and files.exists(s["logo_path"]):
        return files.path_of(s["logo_path"])
    look = branding.mode(st.session_state.get("dark_mode", False))
    return branding.asset((branding.FULL if full else branding.WIDE)[look])


# =====================================================================
#  Login / registration
# =====================================================================
def logout(message=None, kind="info"):
    if "user" in st.session_state:
        try:
            core.audit(db(), user(), "LOGOUT", "users", user().user_id)
        except MedicalError:
            pass
    keep = {"db", "dark_mode"}
    for key in list(st.session_state.keys()):
        if key not in keep:
            del st.session_state[key]
    if message:
        flash(message, kind)
    st.rerun()


def login_screen():
    s = core.get_settings(db())
    left, mid, right = st.columns([1, 2, 1])
    with mid:
        logo = brand_logo(s)
        if logo:
            _, centre, _ = st.columns([1, 1.2, 1])
            centre.image(logo, width="stretch")
        else:
            st.title(s["hospital_name"])
        st.caption(f"**{s['hospital_name']}** · {s['address']} · {s['phone']}")
        show_flash()
        tab_login, tab_register, tab_help = st.tabs(["🔐 Login", "🆕 New patient? Register",
                                                     "🤖 Which doctor do I need?"])
        with tab_login:
            with st.form("login"):
                login_id = st.text_input("Username, email or Patient ID")
                password = st.text_input("Password", type="password")
                go = st.form_submit_button("Login", type="primary", width="stretch")
            if go:
                fails = st.session_state.get("login_fails", 0)
                locked_until = st.session_state.get("locked_until")
                if locked_until and datetime.now() < locked_until:
                    st.error(f"Too many attempts. Try again after {locked_until:%H:%M:%S}.")
                else:
                    try:
                        u = auth.login(db(), login_id, password)
                        st.session_state.user_id = u.user_id
                        st.session_state.user = u
                        st.session_state.last_activity = datetime.now()
                        st.session_state.pop("login_fails", None)
                        st.rerun()
                    except MedicalError as e:
                        fails += 1
                        st.session_state.login_fails = fails
                        if fails >= 5:
                            st.session_state.locked_until = datetime.now() + timedelta(minutes=2)
                            st.session_state.login_fails = 0
                            st.error("Too many wrong attempts. Login is locked for 2 minutes.")
                        else:
                            st.error(e.message)
            with st.expander("Demo accounts"):
                st.markdown("| Role | Login | Password |\n|---|---|---|\n"
                            "| Super Admin | `admin` | `Admin@123` |\n"
                            "| Doctor | `dr.mehta` | `Doctor@123` |\n"
                            "| Receptionist | `reception` | `Reception@123` |\n"
                            "| Pharmacist | `pharmacist` | `Pharma@123` |\n"
                            "| Patient | `patient` | `Patient@123` |")
        with tab_register:
            registration()
        with tab_help:
            st.session_state.setdefault("chat", [])
            guest_symptom_helper()


def registration():
    reg = st.session_state.setdefault("reg", {})
    if not reg.get("otp"):
        st.write("**Step 1 of 2** — verify your email")
        with st.form("reg1"):
            c1, c2 = st.columns(2)
            email = c1.text_input("Email *")
            phone = c2.text_input("Mobile (10 digits) *")
            if st.form_submit_button("Send OTP", type="primary"):
                try:
                    otp, expires, sent = patients.start_self_registration(db(), email, phone)
                    reg.update(otp=otp, expires=expires, email=email.strip().lower(),
                               phone=phone.strip(), sent=sent, tries=0)
                    st.rerun()
                except MedicalError as e:
                    st.error(e.message)
        return
    st.write(f"**Step 2 of 2** — OTP sent to **{reg['email']}**")
    if not reg.get("sent"):
        st.info(f"Demo mode (no email server set up): your OTP is **{reg['otp']}**")
    with st.form("reg2"):
        otp = st.text_input("Enter the 6-digit OTP *", max_chars=6)
        c1, c2, c3 = st.columns(3)
        name = c1.text_input("Full name *")
        dob = c2.date_input("Date of birth *", today() - timedelta(days=365 * 25),
                            min_value=today() - timedelta(days=365 * 120), max_value=today())
        gender = c3.selectbox("Gender *", GENDERS)
        blood = c1.selectbox("Blood group *", BLOOD_GROUPS)
        allergies = c2.text_input("Allergies")
        address = c3.text_input("City / address")
        c1, c2 = st.columns(2)
        em_name = c1.text_input("Emergency contact name")
        em_phone = c2.text_input("Emergency contact phone")
        c1, c2 = st.columns(2)
        pw1 = c1.text_input("Create password *", type="password",
                            help="At least 6 characters, letters and numbers")
        pw2 = c2.text_input("Confirm password *", type="password")
        submitted = st.form_submit_button("Create account", type="primary")
    if st.button("⬅ Start again"):
        st.session_state.reg = {}
        st.rerun()
    if submitted:
        if datetime.now() > reg["expires"]:
            st.error("OTP expired. Please start again.")
            return
        if otp.strip() != reg["otp"]:
            reg["tries"] = reg.get("tries", 0) + 1
            if reg["tries"] >= 3:
                st.session_state.reg = {}
                st.error("Wrong OTP 3 times. Please start again.")
            else:
                st.error("Wrong OTP.")
            return
        if pw1 != pw2:
            st.error("Passwords do not match.")
            return
        try:
            pid, username = patients.complete_self_registration(
                db(), core.SYSTEM, pw1, name, dob, gender, reg["phone"], blood, reg["email"],
                allergies, em_name, em_phone, address)
        except MedicalError as e:
            st.error(e.message)
            return
        st.session_state.reg = {}
        flash(f"Account created! Your Patient ID is {pid}. Log in with your email "
              f"or username '{username}'.")
        st.rerun()


def guest_symptom_helper():
    from medical.services import chatbot
    text = st.text_input("Describe your symptoms", placeholder="e.g. ear pain and sore throat")
    if text:
        depts = [d["name"] for d in hospital.list_departments(db(), active_only=True)]
        reply, _, emergency = chatbot.suggest(text, depts)
        (st.error if emergency else st.info)(reply)


# =====================================================================
#  Common pages
# =====================================================================
def notifications_page():
    st.header("🔔 Notifications")
    rows = core.get_notifications(db(), user().user_id, 100)
    if any(not r["is_read"] for r in rows) and st.button("Mark all as read"):
        core.mark_all_read(db(), user().user_id)
        st.rerun()
    if not rows:
        st.caption("No notifications.")
    for n in rows:
        dot = "🔵 " if not n["is_read"] else ""
        st.markdown(f"{dot}**{n['title']}** · _{n['created_at']:%d %b %Y %H:%M}_ · "
                    f"{n['channels']}  \n{n['message']}")


def account_page(forced=False):
    st.header("🔐 Change Password" if forced else "🔐 My Account")
    u = user()
    if forced:
        st.warning("Please set a new password before continuing.")
    else:
        st.write(f"**{u.full_name}** · {ROLE_TITLES[u.role]} · username `{u.username}` · "
                 f"{u.email or ''}")
    with st.form("pw"):
        old = st.text_input("Current password", type="password")
        new = st.text_input("New password", type="password")
        new2 = st.text_input("Confirm new password", type="password")
        if st.form_submit_button("Change password", type="primary"):
            if new != new2:
                st.error("New passwords do not match.")
            else:
                run(lambda: auth.change_password(db(), u, old, new), "Password changed.")


# =====================================================================
#  Main
# =====================================================================
def sidebar(u):
    s = core.get_settings(db())
    with st.sidebar:
        logo = brand_logo(s, full=False)
        if logo:
            st.logo(logo, size="large", icon_image=branding.asset(branding.MARK) or logo)
        st.markdown(f"**{s['hospital_name']}**  \n_{s.get('tagline') or branding.TAGLINE}_")
        st.caption(f"🙏 Namaste, {u.full_name} · **{ROLE_TITLES[u.role]}**")
        keys = [k for k in auth.PERMISSIONS if k in u.permissions and k in PAGES]
        unread = core.unread_count(db(), u.user_id)
        all_keys = keys + list(COMMON.keys())
        if "nav_request" in st.session_state:
            wanted = st.session_state.pop("nav_request")
            if wanted in all_keys:
                st.session_state.nav = wanted
        if st.session_state.get("nav") not in all_keys:
            st.session_state.nav = all_keys[0]

        def label(k):
            if k in COMMON:
                icon, text = COMMON[k]
                if k == "notifications" and unread:
                    text += f" ({unread})"
            else:
                icon, text = PAGES[k][0], auth.PERMISSIONS[k][0]
            return f"{icon}  {text}"

        page = st.radio("Menu", all_keys, format_func=label, key="nav",
                        label_visibility="collapsed")
        st.divider()
        st.toggle("🌙 Dark mode", key="dark_mode")
        if st.button("Logout", width="stretch"):
            logout("You have been logged out.")
        timeout = int(s.get("session_timeout_min") or 15)
        st.caption(f"Auto logout after {timeout} min of inactivity.")
    return page, timeout


def main():
    try:
        files.create_folders()
        if "db" not in st.session_state:
            st.session_state.db = Database()
        db().fetch_value("SELECT 1")
    except MedicalError as e:
        st.error(e.message)
        st.info("Start **MySQL** in XAMPP, then run `.venv/bin/python setup_db.py` once.")
        return
    except Exception as e:  # e.g. tables missing
        st.error(f"Database is not ready: {e}")
        st.info("Run `.venv/bin/python setup_db.py` once to create the tables.")
        return

    apply_theme()
    if "user_id" not in st.session_state:
        login_screen()
        return

    # reload the user every run -> blocked users / changed permissions apply at once
    try:
        u = auth.reload_user(db(), st.session_state.user_id)
    except MedicalError:
        logout("Your account no longer exists.", "error")
        return
    if not u.is_active:
        logout("Your account has been blocked by the admin.", "error")
        return
    timeout = int(core.get_settings(db()).get("session_timeout_min") or 15)
    if security.session_expired(st.session_state.get("last_activity"), timeout):
        logout(f"You were logged out after {timeout} minutes of inactivity.", "warning")
        return
    st.session_state.last_activity = datetime.now()
    st.session_state.user = u

    if u.must_change_password:
        show_flash()
        account_page(forced=True)
        if st.button("Logout"):
            logout()
        return

    page, _ = sidebar(u)
    show_flash()
    try:
        if page == "notifications":
            notifications_page()
        elif page == "account":
            account_page()
        elif page in u.permissions:
            PAGES[page][1]()
        else:
            st.error("You do not have permission to open this page.")
    except MedicalError as e:
        st.error(e.message)


main()
