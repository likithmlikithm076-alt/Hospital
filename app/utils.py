import csv
import io
import os
import secrets
import uuid
from datetime import date, datetime

from flask import Response, current_app
from werkzeug.utils import secure_filename

from app.extensions import db
from app.models import (
    Admission,
    Appointment,
    Doctor,
    Invoice,
    LabOrder,
    LaboratoryTest,
    MedicalReport,
    Medicine,
    Patient,
    Prescription,
    Staff,
)


def generate_code(prefix: str, model, column_name: str, width: int = 4) -> str:
    """Generate a readable unique code like DOC-1001 or APT-20261221-0001."""
    count = db.session.query(model).count() + 1
    for attempt in range(50):
        candidate = f"{prefix}-{count + attempt:0{width}d}"
        exists = db.session.query(model.id).filter(getattr(model, column_name) == candidate).first()
        if not exists:
            return candidate
    return f"{prefix}-{secrets.token_hex(3).upper()}"


def generate_employee_code() -> str:
    return generate_code("DOC", Doctor, "employee_code", width=4)


def generate_patient_code() -> str:
    return generate_code("PAT", Patient, "patient_code", width=4)


def generate_appointment_code(appt_date: date | None = None) -> str:
    stamp = (appt_date or date.today()).strftime("%Y%m%d")
    return generate_code(f"APT-{stamp}", Appointment, "appointment_code", width=3)


def generate_prescription_code() -> str:
    stamp = date.today().strftime("%Y%m")
    return generate_code(f"RX-{stamp}", Prescription, "prescription_code", width=4)


def generate_invoice_number() -> str:
    stamp = date.today().strftime("%Y%m")
    return generate_code(f"INV-{stamp}", Invoice, "invoice_number", width=4)


def generate_admission_code() -> str:
    stamp = date.today().strftime("%Y%m")
    return generate_code(f"ADM-{stamp}", Admission, "admission_code", width=4)


def generate_lab_test_code() -> str:
    return generate_code("LAB", LaboratoryTest, "test_code", width=4)


def generate_lab_order_code() -> str:
    stamp = date.today().strftime("%Y%m%d")
    return generate_code(f"ORD-{stamp}", LabOrder, "order_code", width=3)


def generate_report_code() -> str:
    stamp = date.today().strftime("%Y%m")
    return generate_code(f"RPT-{stamp}", MedicalReport, "report_code", width=4)


def generate_medicine_code() -> str:
    return generate_code("MED", Medicine, "medicine_code", width=4)


def generate_staff_code() -> str:
    return generate_code("STF", Staff, "staff_code", width=4)


def save_uploaded_file(file_storage, subdir: str, allowed_exts: set[str]) -> tuple[str, str, int]:
    """Safely validate and save an uploaded file using a random UUID name.

    Returns (original_filename, stored_relative_path, size_bytes).
    """
    if not file_storage or not file_storage.filename:
        raise ValueError("No file selected.")
    original = secure_filename(file_storage.filename)
    if "." not in original:
        raise ValueError("File must have a valid extension.")
    ext = original.rsplit(".", 1)[1].lower()
    if ext not in allowed_exts:
        raise ValueError(f"Unsupported file type. Allowed: {', '.join(sorted(allowed_exts)).upper()}.")

    upload_root = current_app.config["UPLOAD_FOLDER"]
    target_dir = os.path.join(upload_root, subdir)
    os.makedirs(target_dir, exist_ok=True)

    stored_name = f"{uuid.uuid4().hex}.{ext}"
    abs_path = os.path.join(target_dir, stored_name)
    file_storage.save(abs_path)
    size_bytes = os.path.getsize(abs_path)
    return original, f"{subdir}/{stored_name}", size_bytes


def format_currency(amount) -> str:
    symbol = current_app.config.get("HOSPITAL_CURRENCY", "₹")
    try:
        num = float(amount or 0)
    except (TypeError, ValueError):
        num = 0.0
    return f"{symbol}{num:,.2f}"


def status_badge_class(status: str) -> str:
    mapping = {
        "pending": "badge-soft-warning",
        "confirmed": "badge-soft-info",
        "scheduled": "badge-soft-primary",
        "rescheduled": "badge-soft-info",
        "completed": "badge-soft-success",
        "cancelled": "badge-soft-danger",
        "no_show": "badge-soft-secondary",
        "unpaid": "badge-soft-warning",
        "partial": "badge-soft-info",
        "paid": "badge-soft-success",
        "void": "badge-soft-secondary",
        "active": "badge-soft-success",
        "inactive": "badge-soft-danger",
        "available": "badge-soft-success",
        "occupied": "badge-soft-danger",
        "maintenance": "badge-soft-warning",
        "busy": "badge-soft-warning",
        "on_leave": "badge-soft-secondary",
        "admitted": "badge-soft-info",
        "discharged": "badge-soft-success",
        "emergency": "badge-soft-danger",
        "regular": "badge-soft-primary",
        "ordered": "badge-soft-warning",
        "in_progress": "badge-soft-info",
        "in_stock": "badge-soft-success",
        "low_stock": "badge-soft-warning",
        "out_of_stock": "badge-soft-danger",
        "expired": "badge-soft-danger",
    }
    return mapping.get((status or "").lower(), "badge-soft-secondary")


def sanitize_csv_cell(value) -> str:
    """Protect exported CSV files from spreadsheet formula injection."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def build_csv_response(filename: str, headers: list[str], rows: list[list]) -> Response:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([sanitize_csv_cell(cell) for cell in row])
    return Response(
        buffer.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return datetime.strptime(raw.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None
