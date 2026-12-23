from datetime import date, datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.extensions import db
from app.forms import DAYS_OF_WEEK
from app.models import Appointment, Patient, Prescription, User
from app.security import log_audit, roles_required

doctor_bp = Blueprint("doctor", __name__, url_prefix="/doctor")


@doctor_bp.route("/dashboard")
@roles_required("doctor")
def dashboard():
    doctor = current_user.doctor_profile
    if not doctor:
        abort(403)
    today = date.today()

    todays_appointments = (
        Appointment.query.filter(
            Appointment.doctor_id == doctor.id,
            Appointment.appointment_date == today,
        )
        .order_by(Appointment.time_slot.asc())
        .all()
    )
    upcoming_appointments = (
        Appointment.query.filter(
            Appointment.doctor_id == doctor.id,
            Appointment.appointment_date > today,
            Appointment.status == "scheduled",
        )
        .order_by(Appointment.appointment_date.asc(), Appointment.time_slot.asc())
        .limit(8)
        .all()
    )
    recent_prescriptions = (
        Prescription.query.filter_by(doctor_id=doctor.id)
        .order_by(Prescription.created_at.desc())
        .limit(5)
        .all()
    )

    unique_patient_ids = (
        db.session.query(Appointment.patient_id)
        .filter(Appointment.doctor_id == doctor.id)
        .distinct()
        .count()
    )
    completed_count = Appointment.query.filter_by(doctor_id=doctor.id, status="completed").count()
    scheduled_count = Appointment.query.filter(
        Appointment.doctor_id == doctor.id,
        Appointment.appointment_date >= today,
        Appointment.status == "scheduled",
    ).count()

    return render_template(
        "doctor/dashboard.html",
        doctor=doctor,
        todays_appointments=todays_appointments,
        upcoming_appointments=upcoming_appointments,
        recent_prescriptions=recent_prescriptions,
        stats={
            "today_count": len([a for a in todays_appointments if a.status != "cancelled"]),
            "upcoming_count": scheduled_count,
            "completed_count": completed_count,
            "unique_patients": unique_patient_ids,
        },
    )


@doctor_bp.route("/patients")
@roles_required("doctor")
def patients():
    doctor = current_user.doctor_profile
    q = (request.args.get("q") or "").strip()

    patient_ids_subq = (
        db.session.query(Appointment.patient_id)
        .filter(Appointment.doctor_id == doctor.id)
        .distinct()
    )
    query = Patient.query.filter(Patient.id.in_(patient_ids_subq)).join(User)
    if q:
        like_term = f"%{q}%"
        query = query.filter(
            db.or_(
                Patient.patient_code.ilike(like_term),
                Patient.blood_group.ilike(like_term),
                User.full_name.ilike(like_term),
            )
        )
    patients_list = query.all()
    return render_template("doctor/patients.html", patients=patients_list, search_query=q)


@doctor_bp.route("/patients/<int:patient_id>")
@roles_required("doctor")
def patient_record(patient_id: int):
    doctor = current_user.doctor_profile
    patient = db.get_or_404(Patient, patient_id)
    has_relationship = Appointment.query.filter_by(
        doctor_id=doctor.id, patient_id=patient.id
    ).first()
    if not has_relationship:
        abort(403)

    appointments = (
        Appointment.query.filter_by(doctor_id=doctor.id, patient_id=patient.id)
        .order_by(Appointment.appointment_date.desc(), Appointment.time_slot.desc())
        .all()
    )
    prescriptions = (
        Prescription.query.filter_by(patient_id=patient.id)
        .order_by(Prescription.created_at.desc())
        .all()
    )
    return render_template(
        "doctor/patient_record.html",
        patient=patient,
        appointments=appointments,
        prescriptions=prescriptions,
    )


@doctor_bp.route("/schedule", methods=["GET", "POST"])
@roles_required("doctor")
def schedule():
    doctor = current_user.doctor_profile
    if request.method == "POST":
        selected_days = [d for d in request.form.getlist("available_days") if d in DAYS_OF_WEEK]
        start_raw = request.form.get("slot_start_time", "").strip()
        end_raw = request.form.get("slot_end_time", "").strip()
        duration_raw = request.form.get("slot_duration_minutes", "30").strip()
        room = request.form.get("room_number", "").strip()
        bio = request.form.get("bio", "").strip()

        if not selected_days:
            flash("Please select at least one available day.", "danger")
            return redirect(url_for("doctor.schedule"))

        try:
            start_t = datetime.strptime(start_raw, "%H:%M").time()
            end_t = datetime.strptime(end_raw, "%H:%M").time()
            duration = int(duration_raw)
        except ValueError:
            flash("Invalid time or slot duration provided.", "danger")
            return redirect(url_for("doctor.schedule"))

        if end_t <= start_t:
            flash("End time must be later than start time.", "danger")
            return redirect(url_for("doctor.schedule"))
        if duration not in (15, 20, 30, 45, 60):
            flash("Choose a valid slot duration.", "danger")
            return redirect(url_for("doctor.schedule"))

        doctor.available_days = ",".join(selected_days)
        doctor.slot_start_time = start_t
        doctor.slot_end_time = end_t
        doctor.slot_duration_minutes = duration
        doctor.room_number = room[:20] or None
        doctor.bio = bio[:600] or None
        log_audit("SCHEDULE_UPDATED", "Doctor", doctor.id, "Doctor updated consultation schedule")
        db.session.commit()
        flash("Your consultation schedule has been updated.", "success")
        return redirect(url_for("doctor.schedule"))

    return render_template("doctor/schedule.html", doctor=doctor, days_of_week=DAYS_OF_WEEK)
