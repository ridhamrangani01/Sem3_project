-- =====================================================================
--  Medical Management System - database (MySQL / MariaDB via XAMPP)
--  Run with:  .venv/bin/python setup_db.py
-- =====================================================================

CREATE DATABASE IF NOT EXISTS medical_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE medical_db;

-- ---------- Settings, users, permissions ----------
CREATE TABLE IF NOT EXISTS settings (
    setting_key    VARCHAR(50) PRIMARY KEY,
    setting_value  TEXT
);

CREATE TABLE IF NOT EXISTS users (
    user_id               INT AUTO_INCREMENT PRIMARY KEY,
    username              VARCHAR(50)  NOT NULL UNIQUE,
    password_hash         VARCHAR(200) NOT NULL,
    role                  ENUM('admin','doctor','receptionist','pharmacist','patient') NOT NULL,
    full_name             VARCHAR(100) NOT NULL,
    email                 VARCHAR(100),
    phone                 VARCHAR(15),
    is_active             TINYINT(1) NOT NULL DEFAULT 1,
    must_change_password  TINYINT(1) NOT NULL DEFAULT 0,
    created_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login            DATETIME NULL
);

CREATE TABLE IF NOT EXISTS role_permissions (
    role        VARCHAR(20) NOT NULL,
    permission  VARCHAR(50) NOT NULL,
    PRIMARY KEY (role, permission)
);

CREATE TABLE IF NOT EXISTS departments (
    dept_id      INT AUTO_INCREMENT PRIMARY KEY,
    name         VARCHAR(50) NOT NULL UNIQUE,
    description  VARCHAR(255),
    is_active    TINYINT(1) NOT NULL DEFAULT 1
);

-- ---------- Doctors ----------
CREATE TABLE IF NOT EXISTS doctors (
    doctor_id       VARCHAR(10) PRIMARY KEY,
    user_id         INT NULL UNIQUE,
    name            VARCHAR(100) NOT NULL,
    dept_id         INT NOT NULL,
    qualification   VARCHAR(100),
    fee             DECIMAL(10,2) NOT NULL,
    phone           VARCHAR(15),
    email           VARCHAR(100),
    working_days    VARCHAR(30) NOT NULL,          -- "Mon,Tue,Wed"
    start_time      CHAR(5) NOT NULL DEFAULT '09:00',
    end_time        CHAR(5) NOT NULL DEFAULT '13:00',
    slot_minutes    INT NOT NULL DEFAULT 15,
    signature_path  VARCHAR(255),
    is_active       TINYINT(1) NOT NULL DEFAULT 1,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE SET NULL,
    FOREIGN KEY (dept_id) REFERENCES departments(dept_id)
);

CREATE TABLE IF NOT EXISTS doctor_leaves (
    leave_id    INT AUTO_INCREMENT PRIMARY KEY,
    doctor_id   VARCHAR(10) NOT NULL,
    leave_date  DATE NOT NULL,
    reason      VARCHAR(255),
    UNIQUE (doctor_id, leave_date),
    FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id) ON DELETE CASCADE
);

-- ---------- Patients ----------
CREATE TABLE IF NOT EXISTS patients (
    patient_id         VARCHAR(15) PRIMARY KEY,    -- PAT-2026-0001
    user_id            INT NULL UNIQUE,
    name               VARCHAR(100) NOT NULL,
    dob                DATE NOT NULL,
    gender             VARCHAR(10) NOT NULL,
    phone              VARCHAR(10) NOT NULL,
    email              VARCHAR(100),
    blood_group        VARCHAR(3) NOT NULL,
    allergies          VARCHAR(255),
    emergency_name     VARCHAR(100),
    emergency_phone    VARCHAR(10),
    address            VARCHAR(255),
    created_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE SET NULL
);

-- ---------- Appointments, queue, vitals, visits ----------
CREATE TABLE IF NOT EXISTS appointments (
    appt_id        INT AUTO_INCREMENT PRIMARY KEY,
    patient_id     VARCHAR(15) NOT NULL,
    doctor_id      VARCHAR(10) NOT NULL,
    appt_date      DATE NOT NULL,
    time_slot      CHAR(5) NOT NULL,
    reason         VARCHAR(255),
    status         ENUM('Booked','Waiting','With Doctor','Completed','Cancelled','No Show')
                   NOT NULL DEFAULT 'Booked',
    token_no       INT NULL,
    checked_in_at  DATETIME NULL,
    is_follow_up   TINYINT(1) NOT NULL DEFAULT 0,
    invoice_id     INT NULL,                       -- set when the consultation is billed
    booked_by      VARCHAR(50),
    created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX (doctor_id, appt_date),
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE,
    FOREIGN KEY (doctor_id)  REFERENCES doctors(doctor_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS vitals (
    vital_id     INT AUTO_INCREMENT PRIMARY KEY,
    patient_id   VARCHAR(15) NOT NULL,
    appt_id      INT NULL,
    bp           VARCHAR(10),
    sugar        DECIMAL(6,1),
    weight       DECIMAL(5,1),
    temperature  DECIMAL(4,1),
    pulse        INT,
    recorded_by  VARCHAR(50),
    recorded_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE,
    FOREIGN KEY (appt_id) REFERENCES appointments(appt_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS visits (
    visit_id        INT AUTO_INCREMENT PRIMARY KEY,
    appt_id         INT NULL UNIQUE,
    patient_id      VARCHAR(15) NOT NULL,
    doctor_id       VARCHAR(10) NOT NULL,
    diagnosis       VARCHAR(255) NOT NULL,
    notes           TEXT,
    follow_up_date  DATE NULL,
    created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (appt_id) REFERENCES appointments(appt_id) ON DELETE SET NULL,
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE,
    FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id) ON DELETE CASCADE
);

-- ---------- Prescriptions ----------
CREATE TABLE IF NOT EXISTS prescriptions (
    presc_id      INT AUTO_INCREMENT PRIMARY KEY,
    visit_id      INT NOT NULL,
    patient_id    VARCHAR(15) NOT NULL,
    doctor_id     VARCHAR(10) NOT NULL,
    instructions  TEXT,
    status        ENUM('Pending','Partially Dispensed','Dispensed') NOT NULL DEFAULT 'Pending',
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (visit_id) REFERENCES visits(visit_id) ON DELETE CASCADE,
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE,
    FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS prescription_items (
    item_id        INT AUTO_INCREMENT PRIMARY KEY,
    presc_id       INT NOT NULL,
    medicine_name  VARCHAR(100) NOT NULL,
    dosage         VARCHAR(20) NOT NULL,          -- 1-0-1
    duration_days  INT NOT NULL,
    quantity       INT NOT NULL,
    instructions   VARCHAR(255),
    dispensed_qty  INT NOT NULL DEFAULT 0,
    FOREIGN KEY (presc_id) REFERENCES prescriptions(presc_id) ON DELETE CASCADE
);

-- ---------- Lab ----------
CREATE TABLE IF NOT EXISTS lab_tests (
    test_id    INT AUTO_INCREMENT PRIMARY KEY,
    name       VARCHAR(100) NOT NULL UNIQUE,
    price      DECIMAL(10,2) NOT NULL,
    is_active  TINYINT(1) NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS lab_orders (
    order_id      INT AUTO_INCREMENT PRIMARY KEY,
    visit_id      INT NULL,
    patient_id    VARCHAR(15) NOT NULL,
    doctor_id     VARCHAR(10) NOT NULL,
    test_id       INT NOT NULL,
    status        ENUM('Ordered','Completed') NOT NULL DEFAULT 'Ordered',
    result_notes  TEXT,
    result_file   VARCHAR(255),
    invoice_id    INT NULL,                        -- set when the test is billed
    ordered_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    result_at     DATETIME NULL,
    FOREIGN KEY (visit_id) REFERENCES visits(visit_id) ON DELETE SET NULL,
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE,
    FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id) ON DELETE CASCADE,
    FOREIGN KEY (test_id) REFERENCES lab_tests(test_id)
);

-- ---------- Pharmacy ----------
CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id  INT AUTO_INCREMENT PRIMARY KEY,
    name         VARCHAR(100) NOT NULL,
    phone        VARCHAR(15),
    email        VARCHAR(100),
    address      VARCHAR(255),
    is_active    TINYINT(1) NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS medicines (
    med_id         INT AUTO_INCREMENT PRIMARY KEY,
    name           VARCHAR(100) NOT NULL,
    category       VARCHAR(30) NOT NULL,
    batch_no       VARCHAR(30) NOT NULL,
    expiry_date    DATE NOT NULL,
    quantity       INT NOT NULL DEFAULT 0,
    price          DECIMAL(10,2) NOT NULL,          -- selling price per unit
    reorder_level  INT NOT NULL DEFAULT 20,
    supplier_id    INT NULL,
    UNIQUE (name, batch_no),
    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS purchases (
    purchase_id    INT AUTO_INCREMENT PRIMARY KEY,
    supplier_id    INT NOT NULL,
    med_id         INT NOT NULL,
    quantity       INT NOT NULL,
    cost_price     DECIMAL(10,2) NOT NULL,
    invoice_no     VARCHAR(50),
    purchase_date  DATE NOT NULL,
    created_by     VARCHAR(50),
    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id),
    FOREIGN KEY (med_id) REFERENCES medicines(med_id) ON DELETE CASCADE
);

-- ---------- Billing ----------
CREATE TABLE IF NOT EXISTS invoices (
    invoice_id       INT AUTO_INCREMENT PRIMARY KEY,
    invoice_no       VARCHAR(20) NOT NULL UNIQUE,     -- INV-2026-00001
    patient_id       VARCHAR(15) NULL,
    customer_name    VARCHAR(100),
    invoice_type     ENUM('Consultation','Lab','Pharmacy','Admission','Other') NOT NULL,
    presc_id         INT NULL,
    admission_id     INT NULL,
    subtotal         DECIMAL(10,2) NOT NULL,
    discount         DECIMAL(10,2) NOT NULL DEFAULT 0,
    tax_percent      DECIMAL(5,2)  NOT NULL DEFAULT 0,
    tax_amount       DECIMAL(10,2) NOT NULL DEFAULT 0,
    total            DECIMAL(10,2) NOT NULL,
    payment_mode     ENUM('Cash','UPI','Card','Online','Pending') NOT NULL,
    payment_status   ENUM('Paid','Pending') NOT NULL,
    transaction_ref  VARCHAR(50),
    created_by       VARCHAR(50),
    created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE SET NULL,
    FOREIGN KEY (presc_id) REFERENCES prescriptions(presc_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS invoice_items (
    item_id      INT AUTO_INCREMENT PRIMARY KEY,
    invoice_id   INT NOT NULL,
    description  VARCHAR(150) NOT NULL,
    med_id       INT NULL,
    quantity     INT NOT NULL DEFAULT 1,
    unit_price   DECIMAL(10,2) NOT NULL,
    amount       DECIMAL(10,2) NOT NULL,
    FOREIGN KEY (invoice_id) REFERENCES invoices(invoice_id) ON DELETE CASCADE,
    FOREIGN KEY (med_id) REFERENCES medicines(med_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS medicine_returns (
    return_id      INT AUTO_INCREMENT PRIMARY KEY,
    invoice_id     INT NOT NULL,
    med_id         INT NULL,
    quantity       INT NOT NULL,
    refund_amount  DECIMAL(10,2) NOT NULL,
    reason         VARCHAR(255),
    returned_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by     VARCHAR(50),
    FOREIGN KEY (invoice_id) REFERENCES invoices(invoice_id) ON DELETE CASCADE,
    FOREIGN KEY (med_id) REFERENCES medicines(med_id) ON DELETE SET NULL
);

-- ---------- IPD: wards, beds, admissions ----------
CREATE TABLE IF NOT EXISTS wards (
    ward_id         INT AUTO_INCREMENT PRIMARY KEY,
    name            VARCHAR(50) NOT NULL UNIQUE,
    ward_type       VARCHAR(30) NOT NULL,
    charge_per_day  DECIMAL(10,2) NOT NULL
);

CREATE TABLE IF NOT EXISTS beds (
    bed_id       INT AUTO_INCREMENT PRIMARY KEY,
    ward_id      INT NOT NULL,
    bed_no       VARCHAR(10) NOT NULL,
    is_occupied  TINYINT(1) NOT NULL DEFAULT 0,
    UNIQUE (ward_id, bed_no),
    FOREIGN KEY (ward_id) REFERENCES wards(ward_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS admissions (
    admission_id     INT AUTO_INCREMENT PRIMARY KEY,
    patient_id       VARCHAR(15) NOT NULL,
    doctor_id        VARCHAR(10) NOT NULL,
    bed_id           INT NOT NULL,
    reason           VARCHAR(255),
    admitted_at      DATETIME NOT NULL,
    discharged_at    DATETIME NULL,
    status           ENUM('Admitted','Discharged') NOT NULL DEFAULT 'Admitted',
    discharge_notes  TEXT,
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE,
    FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id) ON DELETE CASCADE,
    FOREIGN KEY (bed_id) REFERENCES beds(bed_id)
);

-- ---------- Communication ----------
CREATE TABLE IF NOT EXISTS notices (
    notice_id   INT AUTO_INCREMENT PRIMARY KEY,
    title       VARCHAR(150) NOT NULL,
    message     TEXT NOT NULL,
    audience    ENUM('all','doctor','receptionist','pharmacist','patient') NOT NULL DEFAULT 'all',
    is_active   TINYINT(1) NOT NULL DEFAULT 1,
    created_by  VARCHAR(50),
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS notifications (
    notif_id    INT AUTO_INCREMENT PRIMARY KEY,
    user_id     INT NOT NULL,
    title       VARCHAR(150) NOT NULL,
    message     TEXT NOT NULL,
    channels    VARCHAR(50) NOT NULL DEFAULT 'In-app',
    is_read     TINYINT(1) NOT NULL DEFAULT 0,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS feedback (
    feedback_id  INT AUTO_INCREMENT PRIMARY KEY,
    patient_id   VARCHAR(15) NOT NULL,
    doctor_id    VARCHAR(10) NOT NULL,
    appt_id      INT NOT NULL UNIQUE,
    rating       TINYINT NOT NULL,
    comment      VARCHAR(500),
    created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE,
    FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id) ON DELETE CASCADE,
    FOREIGN KEY (appt_id) REFERENCES appointments(appt_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS audit_log (
    log_id      INT AUTO_INCREMENT PRIMARY KEY,
    username    VARCHAR(50),
    role        VARCHAR(20),
    action      VARCHAR(20) NOT NULL,
    table_name  VARCHAR(30),
    record_id   VARCHAR(30),
    details     TEXT,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX (created_at)
);
