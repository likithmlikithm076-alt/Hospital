from datetime import date, datetime, timedelta
from decimal import Decimal

from flask import Blueprint, Response, abort, current_app, render_template, request
from sqlalchemy import func

from app.extensions import db
from app.models import (
    Admission,
    Appointment,
    Bed,
    Department,
    Doctor,
    Invoice,
    Medicine,
    Patient,
    Payment,
    Room,
    User,
)
from app.security import roles_required
from app.services.pdf import build_report_pdf
from app.utils import build_csv_response, parse_iso_date

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")


@reports_bp.route("/")
@roles_required("admin")
def index():
    today = date.today()
    default_start = today - timedelta(days=90)
    start_date = parse_iso_date(request.args.get("start_date")) or default_start
    end_date = parse_iso_date(request.args.get("end_date")) or today
    if start_date > end_date:
        start_date, end_date = end_date, start_date

    # Appointments in date range
    appt_q = Appointment.query.filter(
        Appointment.appointment_date >= start_date,
        Appointment.appointment_date <= end_date,
    )
    total_appts = appt_q.count()
    completed_appts = appt_q.filter(Appointment.status == "completed").count()
    cancelled_appts = appt_q.filter(Appointment.status == "cancelled").count()
    scheduled_appts = appt_q.filter(Appointment.status == "scheduled").count()

    # Revenue in date range
    start_dt = datetime.combine(start_date, datetime.min.time())
    end_dt = datetime.combine(end_date, datetime.max.time())
    revenue_collected = (
        db.session.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.paid_at >= start_dt, Payment.paid_at <= end_dt)
        .scalar()
        or Decimal("0.00")
    )
    invoices_in_range = Invoice.query.filter(
        Invoice.issue_date >= start_date,
        Invoice.issue_date <= end_date,
        Invoice.status != "void",
    ).all()
    total_invoiced = sum((i.total_amount for i in invoices_in_range), Decimal("0.00"))
    outstanding_balance = sum((i.balance_due for i in invoices_in_range), Decimal("0.00"))

    # Payment method breakdown
    method_rows = (
        db.session.query(Payment.payment_method, func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.paid_at >= start_dt, Payment.paid_at <= end_dt)
        .group_by(Payment.payment_method)
        .all()
    )

    # Department workload
    dept_rows = (
        db.session.query(Department.name, func.count(Appointment.id))
        .outerjoin(
            Appointment,
            db.and_(
                Appointment.department_id == Department.id,
                Appointment.appointment_date >= start_date,
                Appointment.appointment_date <= end_date,
            ),
        )
        .group_by(Department.id, Department.name)
        .order_by(func.count(Appointment.id).desc())
        .all()
    )

    # Doctor productivity table
    doctor_rows = (
        db.session.query(
            Doctor.employee_code,
            User.full_name,
            Department.name,
            func.count(Appointment.id).label("total"),
        )
        .join(User, Doctor.user_id == User.id)
        .join(Department, Doctor.department_id == Department.id)
        .outerjoin(
            Appointment,
            db.and_(
                Appointment.doctor_id == Doctor.id,
                Appointment.appointment_date >= start_date,
                Appointment.appointment_date <= end_date,
                Appointment.status != "cancelled",
            ),
        )
        .group_by(Doctor.id, Doctor.employee_code, User.full_name, Department.name)
        .order_by(func.count(Appointment.id).desc())
        .all()
    )

    return render_template(
        "reports/index.html",
        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),
        metrics={
            "total_appts": total_appts,
            "completed_appts": completed_appts,
            "cancelled_appts": cancelled_appts,
            "scheduled_appts": scheduled_appts,
            "total_invoiced": total_invoiced,
            "revenue_collected": revenue_collected,
            "outstanding_balance": outstanding_balance,
            "completion_rate": round((completed_appts / total_appts) * 100, 1) if total_appts else 0,
        },
        dept_labels=[r[0] for r in dept_rows],
        dept_values=[r[1] for r in dept_rows],
        method_labels=[r[0] for r in method_rows],
        method_values=[float(r[1]) for r in method_rows],
        doctor_rows=doctor_rows,
    )


def _build_report_dataset(report_type: str):
    if report_type == "appointments":
        appts = Appointment.query.order_by(
            Appointment.appointment_date.desc(), Appointment.time_slot.desc()
        ).all()
        return (
            "Appointments Report",
            ["Code", "Date", "Slot", "Patient", "Patient ID", "Doctor", "Department", "Status", "Reason"],
            [
                [
                    a.appointment_code,
                    a.appointment_date.isoformat(),
                    a.slot_label,
                    a.patient.user.full_name,
                    a.patient.patient_code,
                    a.doctor.display_name,
                    a.department.name,
                    a.status,
                    a.reason,
                ]
                for a in appts
            ],
        )

    if report_type == "revenue":
        invoices = Invoice.query.order_by(Invoice.issue_date.desc()).all()
        return (
            "Revenue & Billing Report",
            ["Invoice #", "Issue Date", "Patient", "Patient ID", "Subtotal", "Discount", "Tax", "Total", "Paid", "Balance", "Status"],
            [
                [
                    inv.invoice_number,
                    inv.issue_date.isoformat(),
                    inv.patient.user.full_name,
                    inv.patient.patient_code,
                    f"{inv.subtotal:.2f}",
                    f"{inv.discount:.2f}",
                    f"{inv.tax_amount:.2f}",
                    f"{inv.total_amount:.2f}",
                    f"{inv.amount_paid:.2f}",
                    f"{inv.balance_due:.2f}",
                    inv.status,
                ]
                for inv in invoices
            ],
        )

    if report_type == "pending_payments":
        invoices = Invoice.query.filter(Invoice.status.in_(["unpaid", "partial"])).order_by(Invoice.issue_date.desc()).all()
        return (
            "Pending Payments Report",
            ["Invoice #", "Issue Date", "Patient", "Total", "Paid", "Balance Due", "Status"],
            [
                [
                    inv.invoice_number,
                    inv.issue_date.isoformat(),
                    inv.patient.user.full_name,
                    f"{inv.total_amount:.2f}",
                    f"{inv.amount_paid:.2f}",
                    f"{inv.balance_due:.2f}",
                    inv.status,
                ]
                for inv in invoices
            ],
        )

    if report_type == "patients":
        patients = Patient.query.join(User).order_by(Patient.patient_code.asc()).all()
        return (
            "Patient Registration Report",
            ["Patient ID", "Full Name", "Email", "Phone", "Gender", "Blood Group", "DOB", "Allergies"],
            [
                [
                    p.patient_code,
                    p.user.full_name,
                    p.user.email,
                    p.user.phone or "",
                    p.gender or "",
                    p.blood_group or "",
                    p.date_of_birth.isoformat() if p.date_of_birth else "",
                    p.allergies or "",
                ]
                for p in patients
            ],
        )

    if report_type == "doctors":
        doctors = Doctor.query.join(User).order_by(Doctor.employee_code.asc()).all()
        return (
            "Doctor Performance Directory",
            ["Doctor ID", "Name", "Department", "Specialization", "Qualification", "Exp (Yrs)", "Fee", "Room", "Days", "Status"],
            [
                [
                    d.employee_code,
                    d.display_name,
                    d.department.name,
                    d.specialization,
                    d.qualification,
                    d.experience_years,
                    f"{d.consultation_fee:.2f}",
                    d.room_number or "",
                    d.available_days,
                    "Active" if d.user.is_active else "Inactive",
                ]
                for d in doctors
            ],
        )

    if report_type == "beds":
        beds = Bed.query.join(Room).order_by(Room.room_number.asc(), Bed.bed_number.asc()).all()
        return (
            "Bed Occupancy Report",
            ["Room", "Category", "Floor", "Bed #", "Daily Rate", "Status"],
            [
                [
                    b.room.room_number,
                    b.room.category,
                    b.room.floor or "-",
                    b.bed_number,
                    f"{b.room.daily_rate:.2f}",
                    b.status,
                ]
                for b in beds
            ],
        )

    if report_type == "admissions":
        adms = Admission.query.order_by(Admission.admitted_at.desc()).all()
        return (
            "Admission & Discharge Report",
            ["Code", "Patient", "Type", "Bed", "Admitted", "Discharged", "Status", "Room Charge"],
            [
                [
                    a.admission_code,
                    a.patient.user.full_name,
                    a.admission_type,
                    a.bed.label,
                    a.admitted_at.strftime("%Y-%m-%d"),
                    a.discharged_at.strftime("%Y-%m-%d") if a.discharged_at else "-",
                    a.status,
                    f"{a.computed_room_charge:.2f}",
                ]
                for a in adms
            ],
        )

    if report_type == "medicines":
        meds = Medicine.query.order_by(Medicine.name.asc()).all()
        return (
            "Medicine Stock Inventory Report",
            ["Code", "Medicine", "Category", "Batch", "Qty", "Reorder", "Price", "Expiry", "Status"],
            [
                [
                    m.medicine_code,
                    m.name,
                    m.category,
                    m.batch_number,
                    m.quantity,
                    m.reorder_level,
                    f"{m.unit_price:.2f}",
                    m.expiry_date.isoformat(),
                    m.stock_status,
                ]
                for m in meds
            ],
        )

    return None


@reports_bp.route("/export/<string:report_type>")
@roles_required("admin")
def export_csv(report_type: str):
    dataset = _build_report_dataset(report_type)
    if not dataset:
        abort(404)
    _, headers, rows = dataset
    stamp = date.today().strftime("%Y%m%d")
    return build_csv_response(f"{report_type}_{stamp}.csv", headers, rows)


@reports_bp.route("/export-pdf/<string:report_type>")
@roles_required("admin")
def export_pdf(report_type: str):
    dataset = _build_report_dataset(report_type)
    if not dataset:
        abort(404)
    title, headers, rows = dataset
    stamp = date.today().strftime("%Y%m%d")
    subtitle = f"Generated on {date.today().strftime('%d %b %Y')} — Total records: {len(rows)}"
    pdf_bytes = build_report_pdf(title, subtitle, headers, rows, current_app.config)
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{report_type}_{stamp}.pdf"'},
    )
