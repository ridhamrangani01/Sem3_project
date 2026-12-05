-- Medical Management System - database tables
-- Run with:  python setup_db.py   (or paste into phpMyAdmin > medical_db > SQL)

CREATE DATABASE IF NOT EXISTS medical_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE medical_db;

CREATE TABLE IF NOT EXISTS users (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    username   VARCHAR(50)  NOT NULL UNIQUE,
    password   VARCHAR(100) NOT NULL,
    role       ENUM('admin', 'doctor', 'receptionist') NOT NULL,
    doctor_id  VARCHAR(10)  NULL
);

CREATE TABLE IF NOT EXISTS patients (
    patient_id   VARCHAR(10)  PRIMARY KEY,
    name         VARCHAR(100) NOT NULL,
    age          INT          NOT NULL,
    gender       VARCHAR(10)  NOT NULL,
    phone        VARCHAR(10)  NOT NULL,
    blood_group  VARCHAR(3)   NOT NULL,
    address      VARCHAR(255),
    created_on   DATE         NOT NULL
);

CREATE TABLE IF NOT EXISTS doctors (
    doctor_id       VARCHAR(10)  PRIMARY KEY,
    name            VARCHAR(100) NOT NULL,
    specialization  VARCHAR(50)  NOT NULL,
    fee             DECIMAL(10,2) NOT NULL,
    phone           VARCHAR(10),
    available_days  VARCHAR(50)  NOT NULL   -- e.g. "Mon,Tue,Wed"
);

CREATE TABLE IF NOT EXISTS appointments (
    appt_id     INT AUTO_INCREMENT PRIMARY KEY,
    patient_id  VARCHAR(10) NOT NULL,
    doctor_id   VARCHAR(10) NOT NULL,
    appt_date   DATE        NOT NULL,
    time_slot   VARCHAR(5)  NOT NULL,      -- e.g. "10:00"
    status      ENUM('Booked', 'Completed', 'Cancelled') NOT NULL DEFAULT 'Booked',
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE,
    FOREIGN KEY (doctor_id)  REFERENCES doctors(doctor_id)  ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS medicines (
    med_id       VARCHAR(10)  PRIMARY KEY,
    name         VARCHAR(100) NOT NULL,
    category     VARCHAR(50)  NOT NULL,
    price        DECIMAL(10,2) NOT NULL,
    quantity     INT          NOT NULL,
    expiry_date  DATE         NOT NULL
);

CREATE TABLE IF NOT EXISTS prescriptions (
    presc_id    INT AUTO_INCREMENT PRIMARY KEY,
    patient_id  VARCHAR(10)  NOT NULL,
    doctor_id   VARCHAR(10)  NOT NULL,
    file_path   VARCHAR(255) NOT NULL,
    created_on  DATE         NOT NULL,
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE,
    FOREIGN KEY (doctor_id)  REFERENCES doctors(doctor_id)  ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS bills (
    bill_id        INT AUTO_INCREMENT PRIMARY KEY,
    patient_id     VARCHAR(10)   NOT NULL,
    doctor_fee     DECIMAL(10,2) NOT NULL,
    medicine_cost  DECIMAL(10,2) NOT NULL,
    room_charges   DECIMAL(10,2) NOT NULL DEFAULT 0,
    discount       DECIMAL(10,2) NOT NULL DEFAULT 0,
    total          DECIMAL(10,2) NOT NULL,
    bill_date      DATE          NOT NULL,
    file_path      VARCHAR(255),
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id) ON DELETE CASCADE
);
