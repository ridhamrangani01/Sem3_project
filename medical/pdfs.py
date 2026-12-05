"""
PDF documents (fpdf2): prescription, invoice, lab report, tabular reports.
All have the hospital letterhead (logo, name, address).
"""

import os

from fpdf import FPDF

from medical import branding
from medical.files import path_of
from medical.utils import money, now_str


def _rgb(hex_colour):
    return tuple(int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))


KUMKUM = _rgb(branding.KUMKUM)
TEMPLE_GOLD = _rgb(branding.TEMPLE_GOLD)


def _txt(value):
    """fpdf core fonts only support latin-1 characters."""
    text = "" if value is None else str(value)
    return text.replace("₹", "Rs.").replace("–", "-").replace("—", "-") \
               .encode("latin-1", "replace").decode("latin-1")


class LetterheadPDF(FPDF):
    def __init__(self, hospital, title):
        super().__init__(format="A4")
        self.hospital = hospital
        self.doc_title = title
        self.set_auto_page_break(True, margin=20)
        self.add_page()

    def header(self):
        logo = self.hospital.get("logo_path")
        logo = path_of(logo) if logo else branding.MARK      # uploaded logo, else brand mark
        x_text = 10
        if os.path.isfile(logo):
            try:
                self.image(logo, 10, 7, h=22)
                x_text = 28
            except Exception:
                pass
        self.set_xy(x_text, 8)
        self.set_font("Helvetica", "B", 16)
        self.set_text_color(*KUMKUM)
        self.cell(0, 8, _txt(self.hospital.get("hospital_name", "Hospital")),
                  new_x="LMARGIN", new_y="NEXT")
        if self.hospital.get("tagline"):
            self.set_x(x_text)
            self.set_font("Helvetica", "I", 9)
            self.set_text_color(*TEMPLE_GOLD)
            self.cell(0, 4, _txt(self.hospital["tagline"]), new_x="LMARGIN", new_y="NEXT")
        self.set_x(x_text)
        self.set_font("Helvetica", "", 9)
        self.set_text_color(80, 80, 80)
        line = " | ".join(v for v in (self.hospital.get("address"),
                                      self.hospital.get("phone"),
                                      self.hospital.get("email")) if v)
        self.cell(0, 5, _txt(line), new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*TEMPLE_GOLD)
        self.set_line_width(0.6)
        self.line(10, 31, 200, 31)
        self.set_y(34)
        self.set_text_color(0, 0, 0)
        self.set_font("Helvetica", "B", 13)
        self.cell(0, 8, _txt(self.doc_title), align="C", new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 8, _txt(f"Generated {now_str()}  -  Page {self.page_no()}"),
                  align="C")

    def key_values(self, pairs, col=2):
        self.set_font("Helvetica", "", 10)
        width = 190 / col
        for i, (k, v) in enumerate(pairs):
            self.set_font("Helvetica", "B", 10)
            self.cell(30, 6, _txt(k + ":"))
            self.set_font("Helvetica", "", 10)
            self.cell(width - 30, 6, _txt(v), new_x="RIGHT")
            if (i + 1) % col == 0:
                self.ln(6)
        if len(pairs) % col:
            self.ln(6)
        self.ln(2)

    def section(self, title):
        self.ln(2)
        self.set_font("Helvetica", "B", 11)
        self.set_fill_color(248, 238, 226)
        self.cell(0, 7, _txt(title), fill=True, new_x="LMARGIN", new_y="NEXT")
        self.ln(1)

    def paragraph(self, text):
        self.set_font("Helvetica", "", 10)
        self.multi_cell(0, 5, _txt(text or "-"), new_x="LMARGIN", new_y="NEXT")

    def table(self, headers, rows, widths=None):
        widths = widths or [190 / len(headers)] * len(headers)
        self.set_font("Helvetica", "B", 9)
        self.set_fill_color(*KUMKUM)
        self.set_text_color(255, 255, 255)
        for h, w in zip(headers, widths):
            self.cell(w, 7, _txt(h), border=1, fill=True, align="C")
        self.ln()
        self.set_text_color(0, 0, 0)
        self.set_font("Helvetica", "", 9)
        for i, row in enumerate(rows):
            self.set_fill_color(245, 245, 245) if i % 2 else self.set_fill_color(255, 255, 255)
            for value, w in zip(row, widths):
                text = _txt(value)
                while self.get_string_width(text) > w - 2 and len(text) > 3:
                    text = text[:-2]
                self.cell(w, 6, text, border=1, fill=True)
            self.ln()

    def output_bytes(self):
        return bytes(self.output())


def prescription_pdf(hospital, presc, items, visit, patient, doctor):
    pdf = LetterheadPDF(hospital, "PRESCRIPTION")
    pdf.key_values([
        ("Patient", f"{patient.name} ({patient.patient_id})"),
        ("Date", str(presc["created_at"])[:16]),
        ("Age/Sex", f"{patient.age} yrs / {patient.gender}"),
        ("Blood", patient.blood_group),
        ("Doctor", f"Dr. {doctor.name}"),
        ("Dept", doctor.department),
    ])
    if patient.allergies:
        pdf.set_text_color(200, 0, 0)
        pdf.paragraph(f"ALLERGIES: {patient.allergies}")
        pdf.set_text_color(0, 0, 0)
    pdf.section("Diagnosis")
    pdf.paragraph(visit.get("diagnosis"))
    pdf.section("Rx - Medicines")
    pdf.table(["#", "Medicine", "Dosage", "Days", "Qty", "Instructions"],
              [(i, it["medicine_name"], it["dosage"], it["duration_days"],
                it["quantity"], it["instructions"] or "-")
               for i, it in enumerate(items, start=1)],
              [8, 55, 22, 14, 14, 77])
    if presc.get("instructions"):
        pdf.section("Advice")
        pdf.paragraph(presc["instructions"])
    if visit.get("follow_up_date"):
        pdf.section("Follow-up")
        pdf.paragraph(f"Please come back on {visit['follow_up_date']}.")
    _signature(pdf, doctor)
    return pdf.output_bytes()


def _signature(pdf, doctor):
    pdf.ln(8)
    y = pdf.get_y()
    sig = doctor.signature_path
    if sig and os.path.isfile(path_of(sig)) and not sig.lower().endswith(".pdf"):
        try:
            pdf.image(path_of(sig), 150, y, 40, 15)
            y += 16
        except Exception:
            pass
    pdf.set_xy(130, y)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(70, 5, _txt(f"Dr. {doctor.name}"), align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(130)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(70, 5, _txt(f"{doctor.qualification} - {doctor.department}"), align="C",
             new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(130)
    pdf.set_font("Helvetica", "I", 8)
    pdf.cell(70, 5, "Digitally signed", align="C")


def invoice_pdf(hospital, invoice, items):
    pdf = LetterheadPDF(hospital, "TAX INVOICE")
    pdf.key_values([
        ("Invoice No", invoice["invoice_no"]),
        ("Date", str(invoice["created_at"])[:16]),
        ("Patient", invoice.get("patient_name") or invoice.get("customer_name") or "-"),
        ("Patient ID", invoice.get("patient_id") or "Walk-in"),
        ("Type", invoice["invoice_type"]),
        ("Status", f"{invoice['payment_status']} ({invoice['payment_mode']})"),
    ])
    pdf.table(["#", "Description", "Qty", "Rate", "Amount"],
              [(i, it["description"], it["quantity"], f"{float(it['unit_price']):.2f}",
                f"{float(it['amount']):.2f}") for i, it in enumerate(items, start=1)],
              [10, 100, 20, 30, 30])
    pdf.ln(3)
    for label, value in (("Subtotal", invoice["subtotal"]),
                         ("Discount", -float(invoice["discount"])),
                         (f"Tax ({float(invoice['tax_percent']):g}%)", invoice["tax_amount"]),
                         ("TOTAL", invoice["total"])):
        pdf.set_font("Helvetica", "B" if label == "TOTAL" else "", 10)
        pdf.cell(150, 6, _txt(label), align="R")
        pdf.cell(40, 6, _txt(money(value)), align="R", new_x="LMARGIN", new_y="NEXT")
    if invoice.get("transaction_ref"):
        pdf.paragraph(f"Transaction ref: {invoice['transaction_ref']}")
    pdf.ln(6)
    pdf.paragraph(hospital.get("invoice_footer", "Thank you!"))
    return pdf.output_bytes()


def lab_report_pdf(hospital, order, patient):
    pdf = LetterheadPDF(hospital, "LABORATORY REPORT")
    pdf.key_values([
        ("Patient", f"{patient.name} ({patient.patient_id})"),
        ("Age/Sex", f"{patient.age} / {patient.gender}"),
        ("Test", order["test_name"]),
        ("Referred by", f"Dr. {order['doctor_name']}"),
        ("Ordered", str(order["ordered_at"])[:16]),
        ("Reported", str(order["result_at"] or "-")[:16]),
    ])
    pdf.section("Result")
    pdf.paragraph(order.get("result_notes"))
    return pdf.output_bytes()


def table_report_pdf(hospital, title, sections):
    """sections: list of (heading, headers, rows)"""
    pdf = LetterheadPDF(hospital, title)
    for heading, headers, rows in sections:
        pdf.section(heading)
        if rows:
            pdf.table(headers, rows)
        else:
            pdf.paragraph("No data.")
    return pdf.output_bytes()
