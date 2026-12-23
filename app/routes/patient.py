from datetime import date, datetime
from decimal import Decimal

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.extensions import db
from app.forms import BLOOD_GROUP_CHOICES, GENDER_CHOICES, PHONE_RE
from app.models import Appointment, Invoice, Prescription
from app.security import log_audit, roles_required

patient_bp = Blueprint("patient", __name__, url_prefix="/patient")


@patient_bp.route("/dashboard")
@roles_required("patient")
def dashboard():
    patient = current_user.patient_profile
    if not patient:
        abort(403)
    today = date.today()

    upcoming_appointments = (
        Appointment.query.filter(
            Appointment.patient_id == patient.id,
            Appointment.appointment_date >= today,
            Appointment.status == "scheduled",
        )
        .order_by(Appointment.appointment_date.asc(), Appointment.time_slot.asc())
        .limit(5)
        .all()
    )
    recent_prescriptions = (
        Prescription.query.filter_by(patient_id=patient.id)
        .order_by(Prescription.created_at.desc())
        .limit(5)
        .all()
    )
    unpaid_invoices = (
        Invoice.query.filter(
            Invoice.patient_id == patient.id,
            Invoice.status.in_(["unpaid", "partial"]),
        )
        .order_by(Invoice.issue_date.desc())
        .all()
    )
    balance_due = sum((inv.balance_due for inv in unpaid_invoices), Decimal("0.00"))
    completed_visits = Appointment.query.filter_by(
        patient_id=patient.id, status="completed"
    ).count()

    return render_template(
        "patient/dashboard.html",
        patient=patient,
        upcoming_appointments=upcoming_appointments,
        recent_prescriptions=recent_prescriptions,
        unpaid_invoices=unpaid_invoices,
        stats={
            "upcoming": len(upcoming_appointments),
            "completed": completed_visits,
            "prescriptions": Prescription.query.filter_by(patient_id=patient.id).count(),
            "balance_due": balance_due,
        },
    )


@patient_bp.route("/profile", methods=["GET", "POST"])
@roles_required("patient")
def profile():
    patient = current_user.patient_profile
    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        phone = (request.form.get("phone") or "").strip()
        dob_raw = (request.form.get("date_of_birth") or "").strip()
        gender = (request.form.get("gender") or "").strip()
        blood_group = (request.form.get("blood_group") or "").strip()
        address = (request.form.get("address") or "").strip()
        ec_name = (request.form.get("emergency_contact_name") or "").strip()
        ec_phone = (request.form.get("emergency_contact_phone") or "").strip()
        allergies = (request.form.get("allergies") or "").strip()

        if len(full_name) < 2:
            flash("Please provide your full name.", "danger")
            return redirect(url_for("patient.profile"))
        if phone and not PHONE_RE.match(phone):
            flash("Please enter a valid phone number.", "danger")
            return redirect(url_for("patient.profile"))
        if ec_phone and not PHONE_RE.match(ec_phone):
            flash("Please enter a valid emergency contact phone number.", "danger")
            return redirect(url_for("patient.profile"))

        dob = None
        if dob_raw:
            try:
                dob = datetime.strptime(dob_raw, "%Y-%m-%d").date()
                if dob > date.today():
                    flash("Date of birth cannot be in the future.", "danger")
                    return redirect(url_for("patient.profile"))
            except ValueError:
                flash("Invalid date of birth format.", "danger")
                return redirect(url_for("patient.profile"))

        current_user.full_name = full_name[:120]
        current_user.phone = phone[:20] or None
        patient.date_of_birth = dob
        patient.gender = gender if gender in dict(GENDER_CHOICES) and gender else None
        patient.blood_group = (
            blood_group if blood_group in dict(BLOOD_GROUP_CHOICES) and blood_group else None
        )
        patient.address = address[:500] or None
        patient.emergency_contact_name = ec_name[:120] or None
        patient.emergency_contact_phone = ec_phone[:20] or None
        patient.allergies = allergies[:500] or None

        log_audit("PATIENT_SELF_UPDATE", "Patient", patient.id, "Updated personal health profile")
        db.session.commit()
        flash("Your profile and emergency details have been updated.", "success")
        return redirect(url_for("patient.profile"))

    return render_template(
        "patient/profile.html",
        patient=patient,
        gender_choices=GENDER_CHOICES,
        blood_group_choices=BLOOD_GROUP_CHOICES,
    )
