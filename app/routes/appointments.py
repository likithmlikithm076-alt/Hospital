from datetime import date, datetime

from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.forms import AppointmentBookingForm, AppointmentCancelForm, AppointmentRescheduleForm
from app.models import Appointment, Department, Doctor, Patient, User, utc_now
from app.security import log_audit, roles_required
from app.services.notifications import create_notification, notify_admins
from app.utils import generate_appointment_code, parse_iso_date

appointments_bp = Blueprint("appointments", __name__, url_prefix="/appointments")


def _can_view_appointment(appt: Appointment) -> bool:
    if current_user.is_admin:
        return True
    if current_user.is_doctor and current_user.doctor_profile:
        return appt.doctor_id == current_user.doctor_profile.id
    if current_user.is_patient and current_user.patient_profile:
        return appt.patient_id == current_user.patient_profile.id
    return False


def _available_slots_for_doctor(doctor: Doctor, target_date: date) -> dict:
    """Return all slots for a doctor on a given date with booked/past flags."""
    if not doctor.user.is_active:
        return {"available": False, "message": "Doctor is currently unavailable.", "slots": []}
    if target_date < date.today():
        return {"available": False, "message": "Cannot book appointments in the past.", "slots": []}
    if not doctor.is_available_on_date(target_date):
        return {
            "available": False,
            "message": f"Dr. {doctor.user.full_name.replace('Dr. ', '')} is available on {', '.join(doctor.available_day_list)}.",
            "slots": [],
        }

    booked_slots = {
        row[0].strftime("%H:%M")
        for row in db.session.query(Appointment.time_slot)
        .filter(
            Appointment.doctor_id == doctor.id,
            Appointment.appointment_date == target_date,
            Appointment.status.in_(["pending", "confirmed", "scheduled", "rescheduled", "completed"]),
        )
        .all()
    }

    now_time = datetime.now().time()
    is_today = target_date == date.today()

    slots = []
    for slot_t in doctor.generate_time_slots():
        val = slot_t.strftime("%H:%M")
        label = slot_t.strftime("%I:%M %p").lstrip("0")
        is_booked = val in booked_slots
        is_past = is_today and slot_t <= now_time
        slots.append(
            {
                "value": val,
                "label": label,
                "booked": is_booked,
                "past": is_past,
                "selectable": not is_booked and not is_past,
            }
        )

    return {"available": True, "message": "", "slots": slots}


# ---------------------------------------------------------------------------
# JSON Endpoints for Dynamic Booking UI
# ---------------------------------------------------------------------------
@appointments_bp.route("/api/doctors")
@login_required
def api_doctors():
    dept_id = request.args.get("department_id", type=int)
    query = Doctor.query.join(User).filter(User.is_active.is_(True))
    if dept_id:
        query = query.filter(Doctor.department_id == dept_id)
    doctors = query.order_by(User.full_name.asc()).all()
    return jsonify(
        [
            {
                "id": d.id,
                "name": d.display_name,
                "department_id": d.department_id,
                "specialization": d.specialization,
                "fee": float(d.consultation_fee),
                "available_days": d.available_days,
                "room": d.room_number or "TBD",
            }
            for d in doctors
        ]
    )


@appointments_bp.route("/api/slots")
@login_required
def api_slots():
    doctor_id = request.args.get("doctor_id", type=int)
    date_str = request.args.get("date", "")
    target_date = parse_iso_date(date_str)
    if not doctor_id or not target_date:
        return jsonify({"available": False, "message": "Select a doctor and valid date.", "slots": []}), 400
    doctor = db.session.get(Doctor, doctor_id)
    if not doctor:
        return jsonify({"available": False, "message": "Doctor not found.", "slots": []}), 404
    return jsonify(_available_slots_for_doctor(doctor, target_date))


# ---------------------------------------------------------------------------
# Appointments List & Booking
# ---------------------------------------------------------------------------
@appointments_bp.route("/")
@login_required
def list_appointments():
    status = (request.args.get("status") or "").strip().lower()
    date_filter = parse_iso_date(request.args.get("date"))
    q = (request.args.get("q") or "").strip()
    page = request.args.get("page", 1, type=int)

    query = Appointment.query
    if current_user.is_doctor:
        query = query.filter(Appointment.doctor_id == current_user.doctor_profile.id)
    elif current_user.is_patient:
        query = query.filter(Appointment.patient_id == current_user.patient_profile.id)

    if status in ("pending", "confirmed", "scheduled", "rescheduled", "completed", "cancelled", "no_show"):
        query = query.filter(Appointment.status == status)
    if date_filter:
        query = query.filter(Appointment.appointment_date == date_filter)
    if q:
        like_term = f"%{q}%"
        patient_user = db.aliased(User)
        doctor_user = db.aliased(User)
        query = (
            query.join(Patient, Appointment.patient_id == Patient.id)
            .join(patient_user, Patient.user_id == patient_user.id)
            .join(Doctor, Appointment.doctor_id == Doctor.id)
            .join(doctor_user, Doctor.user_id == doctor_user.id)
            .filter(
                db.or_(
                    Appointment.appointment_code.ilike(like_term),
                    Appointment.reason.ilike(like_term),
                    patient_user.full_name.ilike(like_term),
                    doctor_user.full_name.ilike(like_term),
                )
            )
        )

    pagination = query.order_by(
        Appointment.appointment_date.desc(), Appointment.time_slot.desc()
    ).paginate(page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False)

    return render_template(
        "appointments/list.html",
        pagination=pagination,
        selected_status=status,
        selected_date=request.args.get("date") or "",
        search_query=q,
    )


@appointments_bp.route("/book", methods=["GET", "POST"])
@roles_required("patient", "admin")
def book():
    form = AppointmentBookingForm()

    departments = Department.query.filter_by(is_active=True).order_by(Department.name.asc()).all()
    form.department_id.choices = [(d.id, d.name) for d in departments]

    doctors = (
        Doctor.query.join(User)
        .filter(User.is_active.is_(True))
        .order_by(User.full_name.asc())
        .all()
    )
    form.doctor_id.choices = [
        (d.id, f"{d.display_name} — {d.department.name} ({d.consultation_fee:,.0f})")
        for d in doctors
    ]

    if current_user.is_admin:
        patients = (
            Patient.query.join(User)
            .filter(User.is_active.is_(True))
            .order_by(User.full_name.asc())
            .all()
        )
        form.patient_id.choices = [
            (p.id, f"{p.user.full_name} ({p.patient_code})") for p in patients
        ]
    else:
        form.patient_id.choices = [
            (current_user.patient_profile.id, current_user.full_name)
        ]

    # Preselect from query string (e.g., from /doctors directory)
    if request.method == "GET":
        pre_doc_id = request.args.get("doctor_id", type=int)
        if pre_doc_id:
            pre_doc = db.session.get(Doctor, pre_doc_id)
            if pre_doc and pre_doc.user.is_active:
                form.department_id.data = pre_doc.department_id
                form.doctor_id.data = pre_doc.id
        if not form.appointment_date.data:
            form.appointment_date.data = date.today()

    # Populate valid slot choices dynamically for WTForms validation
    selected_doc = db.session.get(Doctor, form.doctor_id.data) if form.doctor_id.data else None
    if selected_doc and form.appointment_date.data:
        slot_data = _available_slots_for_doctor(selected_doc, form.appointment_date.data)
        form.time_slot.choices = [
            (s["value"], s["label"]) for s in slot_data["slots"] if s["selectable"]
        ]
    else:
        form.time_slot.choices = []

    if request.method == "POST":
        # Allow selecting any valid generated slot before our explicit double-booking checks run
        # so we can return a crystal-clear double-booking error message.
        raw_slot = (request.form.get("time_slot") or "").strip()
        if selected_doc and raw_slot:
            all_vals = [
                (t.strftime("%H:%M"), t.strftime("%I:%M %p").lstrip("0"))
                for t in selected_doc.generate_time_slots()
            ]
            form.time_slot.choices = all_vals

    if form.validate_on_submit():
        doctor = db.session.get(Doctor, form.doctor_id.data)
        if not doctor or not doctor.user.is_active:
            flash("Selected doctor is not currently available.", "danger")
            return render_template("appointments/book.html", form=form, doctors=doctors)

        if doctor.department_id != form.department_id.data:
            form.department_id.data = doctor.department_id

        if current_user.is_patient:
            patient = current_user.patient_profile
        else:
            patient = db.session.get(Patient, form.patient_id.data)
            if not patient:
                flash("Please select a valid patient.", "danger")
                return render_template("appointments/book.html", form=form, doctors=doctors)

        appt_date = form.appointment_date.data
        if not doctor.is_available_on_date(appt_date):
            flash(
                f"{doctor.display_name} does not consult on {appt_date.strftime('%A')}s. "
                f"Available days: {', '.join(doctor.available_day_list)}.",
                "warning",
            )
            return render_template("appointments/book.html", form=form, doctors=doctors)

        try:
            slot_time = datetime.strptime(form.time_slot.data, "%H:%M").time()
        except ValueError:
            flash("Please pick a valid time slot.", "danger")
            return render_template("appointments/book.html", form=form, doctors=doctors)

        if appt_date == date.today() and slot_time <= datetime.now().time():
            flash("That time slot has already passed today. Please choose a later slot.", "warning")
            return render_template("appointments/book.html", form=form, doctors=doctors)

        # Application-level double-booking check (Doctor & Patient)
        doc_key = Appointment.build_doctor_slot_key(doctor.id, appt_date, slot_time)
        pat_key = Appointment.build_patient_slot_key(patient.id, appt_date, slot_time)

        if Appointment.query.filter_by(active_slot_key=doc_key).first():
            flash(
                f"Sorry, {doctor.display_name} is already booked on {appt_date.strftime('%d %b %Y')} "
                f"at {slot_time.strftime('%I:%M %p').lstrip('0')}. Please select another slot.",
                "danger",
            )
            return render_template("appointments/book.html", form=form, doctors=doctors), 409

        if Appointment.query.filter_by(patient_active_slot_key=pat_key).first():
            flash(
                f"The patient already has another active appointment on {appt_date.strftime('%d %b %Y')} "
                f"at {slot_time.strftime('%I:%M %p').lstrip('0')}.",
                "danger",
            )
            return render_template("appointments/book.html", form=form, doctors=doctors), 409

        appt = Appointment(
            appointment_code=generate_appointment_code(appt_date),
            patient_id=patient.id,
            doctor_id=doctor.id,
            department_id=doctor.department_id,
            appointment_date=appt_date,
            time_slot=slot_time,
            status="scheduled",
            reason=form.reason.data.strip(),
            notes=(form.notes.data or "").strip() or None,
        )
        appt.sync_slot_keys()
        db.session.add(appt)
        try:
            db.session.flush()
            create_notification(
                patient.user_id,
                f"Appointment Booked ({appt.appointment_code})",
                f"Confirmed with {doctor.display_name} on {appt_date.strftime('%d %b %Y')} at {appt.slot_label}.",
                category="appointment",
                link_url=f"/appointments/{appt.id}",
            )
            create_notification(
                doctor.user_id,
                f"New Appointment ({appt.appointment_code})",
                f"{patient.user.full_name} booked {appt_date.strftime('%d %b %Y')} at {appt.slot_label}.",
                category="appointment",
                link_url=f"/appointments/{appt.id}",
            )
            notify_admins(
                f"New Booking: {appt.appointment_code}",
                f"{patient.user.full_name} with {doctor.display_name} on {appt_date.strftime('%d %b %Y')}.",
                category="appointment",
                link_url=f"/appointments/{appt.id}",
            )
            log_audit(
                "APPOINTMENT_BOOKED",
                "Appointment",
                appt.id,
                f"{appt.appointment_code} with {doctor.employee_code}",
            )
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash(
                "That slot was just booked by someone else. Please pick another available time slot.",
                "danger",
            )
            return render_template("appointments/book.html", form=form, doctors=doctors), 409

        flash(
            f"Appointment {appt.appointment_code} confirmed for {appt_date.strftime('%d %b %Y')} "
            f"at {appt.slot_label} with {doctor.display_name}.",
            "success",
        )
        return redirect(url_for("appointments.detail", appointment_id=appt.id))

    return render_template("appointments/book.html", form=form, doctors=doctors)


@appointments_bp.route("/<int:appointment_id>")
@login_required
def detail(appointment_id: int):
    appt = db.get_or_404(Appointment, appointment_id)
    if not _can_view_appointment(appt):
        abort(403)
    cancel_form = AppointmentCancelForm()
    return render_template("appointments/detail.html", appt=appt, cancel_form=cancel_form)


@appointments_bp.route("/<int:appointment_id>/cancel", methods=["POST"])
@login_required
def cancel(appointment_id: int):
    appt = db.get_or_404(Appointment, appointment_id)
    if not _can_view_appointment(appt):
        abort(403)
    if not appt.can_cancel:
        flash("Only scheduled appointments can be cancelled.", "warning")
        return redirect(url_for("appointments.detail", appointment_id=appt.id))

    form = AppointmentCancelForm()
    reason = (form.cancellation_reason.data or "").strip() if form.validate_on_submit() else ""
    if not reason:
        flash("Please provide a valid cancellation reason (at least 3 characters).", "danger")
        return redirect(url_for("appointments.detail", appointment_id=appt.id))

    appt.status = "cancelled"
    appt.cancellation_reason = reason[:255]
    appt.cancelled_by_id = current_user.id
    appt.cancelled_at = utc_now()
    appt.sync_slot_keys()  # Releases UNIQUE slot keys so the slot can be re-booked!
    create_notification(
        appt.patient.user_id,
        f"Appointment Cancelled ({appt.appointment_code})",
        f"Visit with {appt.doctor.display_name} on {appt.appointment_date.strftime('%d %b %Y')} was cancelled.",
        category="appointment",
        link_url=f"/appointments/{appt.id}",
    )
    create_notification(
        appt.doctor.user_id,
        f"Appointment Cancelled ({appt.appointment_code})",
        f"Slot {appt.appointment_date.strftime('%d %b %Y')} {appt.slot_label} is now open.",
        category="appointment",
        link_url=f"/appointments/{appt.id}",
    )
    log_audit("APPOINTMENT_CANCELLED", "Appointment", appt.id, f"{appt.appointment_code}: {reason}")
    db.session.commit()
    flash(
        f"Appointment {appt.appointment_code} has been cancelled and the time slot is now released.",
        "info",
    )
    return redirect(url_for("appointments.detail", appointment_id=appt.id))


@appointments_bp.route("/<int:appointment_id>/reschedule", methods=["GET", "POST"])
@login_required
def reschedule(appointment_id: int):
    appt = db.get_or_404(Appointment, appointment_id)
    if not _can_view_appointment(appt):
        abort(403)
    if not appt.can_reschedule:
        flash("Only active appointments can be rescheduled.", "warning")
        return redirect(url_for("appointments.detail", appointment_id=appt.id))

    form = AppointmentRescheduleForm()
    if request.method == "GET":
        form.appointment_date.data = appt.appointment_date

    doctor = appt.doctor
    if request.method == "POST":
        form.time_slot.choices = [
            (t.strftime("%H:%M"), t.strftime("%I:%M %p").lstrip("0"))
            for t in doctor.generate_time_slots()
        ]
    elif form.appointment_date.data:
        slot_data = _available_slots_for_doctor(doctor, form.appointment_date.data)
        form.time_slot.choices = [
            (s["value"], s["label"]) for s in slot_data["slots"] if s["selectable"]
        ]

    if form.validate_on_submit():
        new_date = form.appointment_date.data
        if not doctor.is_available_on_date(new_date):
            flash(
                f"{doctor.display_name} does not consult on {new_date.strftime('%A')}s. "
                f"Available: {', '.join(doctor.available_day_list)}.",
                "warning",
            )
            return render_template("appointments/reschedule.html", appt=appt, form=form)

        try:
            new_slot = datetime.strptime(form.time_slot.data, "%H:%M").time()
        except ValueError:
            flash("Select a valid time slot.", "danger")
            return render_template("appointments/reschedule.html", appt=appt, form=form)

        if new_date == date.today() and new_slot <= datetime.now().time():
            flash("Cannot reschedule to a past time slot.", "warning")
            return render_template("appointments/reschedule.html", appt=appt, form=form)

        doc_key = Appointment.build_doctor_slot_key(doctor.id, new_date, new_slot)
        conflict = Appointment.query.filter(
            Appointment.active_slot_key == doc_key, Appointment.id != appt.id
        ).first()
        if conflict:
            flash("That slot is already booked. Please choose another available time.", "danger")
            return render_template("appointments/reschedule.html", appt=appt, form=form), 409

        old_label = f"{appt.appointment_date.strftime('%d %b %Y')} {appt.slot_label}"
        appt.rescheduled_from = old_label
        appt.appointment_date = new_date
        appt.time_slot = new_slot
        appt.status = "rescheduled"
        appt.sync_slot_keys()
        try:
            db.session.flush()
            create_notification(
                appt.patient.user_id,
                f"Appointment Rescheduled ({appt.appointment_code})",
                f"Moved from {old_label} to {new_date.strftime('%d %b %Y')} {appt.slot_label}.",
                category="appointment",
                link_url=f"/appointments/{appt.id}",
            )
            create_notification(
                appt.doctor.user_id,
                f"Appointment Rescheduled ({appt.appointment_code})",
                f"{appt.patient.user.full_name} moved to {new_date.strftime('%d %b %Y')} {appt.slot_label}.",
                category="appointment",
                link_url=f"/appointments/{appt.id}",
            )
            log_audit(
                "APPOINTMENT_RESCHEDULED",
                "Appointment",
                appt.id,
                f"{appt.appointment_code}: {old_label} -> {new_date.isoformat()} {new_slot.strftime('%H:%M')}",
            )
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("That slot was just taken. Please pick another time.", "danger")
            return render_template("appointments/reschedule.html", appt=appt, form=form), 409

        flash(
            f"Appointment rescheduled to {new_date.strftime('%d %b %Y')} at {appt.slot_label}.",
            "success",
        )
        return redirect(url_for("appointments.detail", appointment_id=appt.id))

    return render_template("appointments/reschedule.html", appt=appt, form=form)


@appointments_bp.route("/<int:appointment_id>/status", methods=["POST"])
@roles_required("doctor", "admin")
def update_status(appointment_id: int):
    appt = db.get_or_404(Appointment, appointment_id)
    if current_user.is_doctor and appt.doctor_id != current_user.doctor_profile.id:
        abort(403)

    new_status = (request.form.get("status") or "").strip().lower()
    if new_status not in ("pending", "confirmed", "completed", "no_show", "scheduled"):
        flash("Invalid status value.", "danger")
        return redirect(url_for("appointments.detail", appointment_id=appt.id))

    if appt.status == "cancelled" and new_status in ("scheduled", "confirmed", "pending"):
        flash("Cancelled appointments cannot be reopened. Please book a new slot instead.", "warning")
        return redirect(url_for("appointments.detail", appointment_id=appt.id))

    appt.status = new_status
    appt.sync_slot_keys()
    if new_status == "confirmed":
        create_notification(
            appt.patient.user_id,
            f"Appointment Confirmed ({appt.appointment_code})",
            f"{appt.doctor.display_name} confirmed your visit on {appt.appointment_date.strftime('%d %b %Y')} at {appt.slot_label}.",
            category="appointment",
            link_url=f"/appointments/{appt.id}",
        )
    log_audit(
        "APPOINTMENT_STATUS",
        "Appointment",
        appt.id,
        f"{appt.appointment_code} -> {new_status}",
    )
    db.session.commit()
    flash(f"Appointment status updated to {new_status.replace('_', ' ').title()}.", "success")
    return redirect(url_for("appointments.detail", appointment_id=appt.id))
