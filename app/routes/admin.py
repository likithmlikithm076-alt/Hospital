from datetime import date, timedelta
from decimal import Decimal

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from sqlalchemy import func

from app.extensions import db
from app.forms import DepartmentForm, DoctorForm, PatientForm, validate_strong_password
from app.models import (
    Admission,
    Appointment,
    AuditLog,
    Bed,
    Department,
    Doctor,
    Invoice,
    Medicine,
    Patient,
    Payment,
    Prescription,
    Room,
    User,
)
from app.security import log_audit, roles_required
from app.utils import generate_employee_code, generate_patient_code

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/dashboard")
@roles_required("admin")
def dashboard():
    today = date.today()
    month_start = today.replace(day=1)

    total_patients = Patient.query.count()
    total_doctors = Doctor.query.count()
    active_doctors = Doctor.query.join(User).filter(User.is_active.is_(True)).count()
    total_departments = Department.query.filter_by(is_active=True).count()
    total_appointments = Appointment.query.count()
    todays_appointments = Appointment.query.filter(
        Appointment.appointment_date == today,
        Appointment.status != "cancelled",
    ).count()
    pending_appointments = Appointment.query.filter(
        Appointment.status.in_(["pending", "scheduled", "rescheduled"])
    ).count()
    completed_appointments = Appointment.query.filter_by(status="completed").count()
    scheduled_upcoming = Appointment.query.filter(
        Appointment.appointment_date >= today,
        Appointment.status.in_(["pending", "confirmed", "scheduled", "rescheduled"]),
    ).count()
    total_prescriptions = Prescription.query.count()

    available_beds = Bed.query.filter_by(status="available").count()
    occupied_beds = Bed.query.filter_by(status="occupied").count()
    total_beds = Bed.query.count()
    emergency_admissions = Admission.query.filter_by(
        status="admitted", admission_type="emergency"
    ).count()
    low_stock_medicines = Medicine.query.filter(Medicine.quantity <= Medicine.reorder_level).count()

    total_revenue = (
        db.session.query(func.coalesce(func.sum(Payment.amount), 0)).scalar() or Decimal("0.00")
    )
    pending_bills_count = Invoice.query.filter(Invoice.status.in_(["unpaid", "partial"])).count()
    outstanding_rows = Invoice.query.filter(Invoice.status.in_(["unpaid", "partial"])).all()
    outstanding_amount = sum((inv.balance_due for inv in outstanding_rows), Decimal("0.00"))
    monthly_revenue = (
        db.session.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(Payment.paid_at >= month_start)
        .scalar()
        or Decimal("0.00")
    )

    # Last 7 days appointment trend for Chart.js
    trend_labels = []
    trend_values = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        trend_labels.append(day.strftime("%d %b"))
        cnt = Appointment.query.filter(
            Appointment.appointment_date == day,
            Appointment.status != "cancelled",
        ).count()
        trend_values.append(cnt)

    # Monthly registrations & revenue (last 6 months)
    month_labels = []
    month_patients = []
    month_revenue_series = []
    for m_off in range(5, -1, -1):
        ref_y = today.year
        ref_m = today.month - m_off
        while ref_m <= 0:
            ref_m += 12
            ref_y -= 1
        m_start = date(ref_y, ref_m, 1)
        if ref_m == 12:
            m_end = date(ref_y + 1, 1, 1)
        else:
            m_end = date(ref_y, ref_m + 1, 1)
        month_labels.append(m_start.strftime("%b %Y"))
        p_cnt = (
            Patient.query.join(User)
            .filter(User.created_at >= m_start, User.created_at < m_end)
            .count()
        )
        r_sum = (
            db.session.query(func.coalesce(func.sum(Payment.amount), 0))
            .filter(Payment.paid_at >= m_start, Payment.paid_at < m_end)
            .scalar()
            or 0
        )
        month_patients.append(p_cnt)
        month_revenue_series.append(float(r_sum))

    # Status distribution for doughnut chart
    status_counts_raw = (
        db.session.query(Appointment.status, func.count(Appointment.id))
        .group_by(Appointment.status)
        .all()
    )
    status_counts = {s: c for s, c in status_counts_raw}

    # Department breakdown
    dept_stats = (
        db.session.query(Department.name, func.count(Appointment.id))
        .outerjoin(Appointment, Appointment.department_id == Department.id)
        .group_by(Department.id, Department.name)
        .order_by(func.count(Appointment.id).desc())
        .all()
    )

    recent_appointments = (
        Appointment.query.order_by(Appointment.appointment_date.desc(), Appointment.time_slot.desc())
        .limit(8)
        .all()
    )
    recent_patients = (
        Patient.query.join(User).order_by(User.created_at.desc()).limit(6).all()
    )
    recent_payments = (
        Payment.query.order_by(Payment.paid_at.desc()).limit(6).all()
    )
    recent_logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(6).all()

    return render_template(
        "admin/dashboard.html",
        stats={
            "total_patients": total_patients,
            "total_doctors": total_doctors,
            "active_doctors": active_doctors,
            "total_departments": total_departments,
            "total_appointments": total_appointments,
            "todays_appointments": todays_appointments,
            "pending_appointments": pending_appointments,
            "completed_appointments": completed_appointments,
            "scheduled_upcoming": scheduled_upcoming,
            "total_prescriptions": total_prescriptions,
            "available_beds": available_beds,
            "occupied_beds": occupied_beds,
            "total_beds": total_beds,
            "emergency_admissions": emergency_admissions,
            "low_stock_medicines": low_stock_medicines,
            "total_revenue": total_revenue,
            "monthly_revenue": monthly_revenue,
            "pending_bills_count": pending_bills_count,
            "outstanding_amount": outstanding_amount,
        },
        trend_labels=trend_labels,
        trend_values=trend_values,
        month_labels=month_labels,
        month_patients=month_patients,
        month_revenue_series=month_revenue_series,
        status_counts=status_counts,
        dept_labels=[d[0] for d in dept_stats],
        dept_values=[d[1] for d in dept_stats],
        recent_appointments=recent_appointments,
        recent_patients=recent_patients,
        recent_payments=recent_payments,
        recent_logs=recent_logs,
    )


# ---------------------------------------------------------------------------
# Department CRUD
# ---------------------------------------------------------------------------
@admin_bp.route("/departments")
@roles_required("admin")
def departments():
    q = (request.args.get("q") or "").strip()
    page = request.args.get("page", 1, type=int)

    query = Department.query
    if q:
        like_term = f"%{q}%"
        query = query.filter(
            db.or_(
                Department.name.ilike(like_term),
                Department.code.ilike(like_term),
                Department.floor_location.ilike(like_term),
            )
        )

    pagination = query.order_by(Department.name.asc()).paginate(
        page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False
    )
    return render_template("admin/departments.html", pagination=pagination, search_query=q)


@admin_bp.route("/departments/new", methods=["GET", "POST"])
@roles_required("admin")
def department_create():
    form = DepartmentForm()
    if form.validate_on_submit():
        name = form.name.data.strip()
        code = form.code.data.strip().upper()
        if Department.query.filter(
            db.or_(func.lower(Department.name) == name.lower(), Department.code == code)
        ).first():
            flash("A department with that name or code already exists.", "warning")
            return render_template("admin/department_form.html", form=form, is_edit=False)

        dept = Department(
            name=name,
            code=code,
            floor_location=(form.floor_location.data or "").strip() or None,
            description=(form.description.data or "").strip() or None,
            is_active=form.is_active.data,
        )
        db.session.add(dept)
        db.session.flush()
        log_audit("DEPARTMENT_CREATED", "Department", dept.id, f"Created {dept.code} ({dept.name})")
        db.session.commit()
        flash(f"Department '{dept.name}' added successfully.", "success")
        return redirect(url_for("admin.departments"))

    return render_template("admin/department_form.html", form=form, is_edit=False)


@admin_bp.route("/departments/<int:dept_id>/edit", methods=["GET", "POST"])
@roles_required("admin")
def department_edit(dept_id: int):
    dept = db.get_or_404(Department, dept_id)
    form = DepartmentForm(obj=dept)
    if form.validate_on_submit():
        name = form.name.data.strip()
        code = form.code.data.strip().upper()
        conflict = Department.query.filter(
            Department.id != dept.id,
            db.or_(func.lower(Department.name) == name.lower(), Department.code == code),
        ).first()
        if conflict:
            flash("Another department already uses that name or code.", "warning")
            return render_template("admin/department_form.html", form=form, is_edit=True, dept=dept)

        dept.name = name
        dept.code = code
        dept.floor_location = (form.floor_location.data or "").strip() or None
        dept.description = (form.description.data or "").strip() or None
        dept.is_active = form.is_active.data
        log_audit("DEPARTMENT_UPDATED", "Department", dept.id, f"Updated {dept.code}")
        db.session.commit()
        flash(f"Department '{dept.name}' updated.", "success")
        return redirect(url_for("admin.departments"))

    return render_template("admin/department_form.html", form=form, is_edit=True, dept=dept)


@admin_bp.route("/departments/<int:dept_id>/delete", methods=["POST"])
@roles_required("admin")
def department_delete(dept_id: int):
    dept = db.get_or_404(Department, dept_id)
    if dept.doctors.count() > 0 or dept.appointments.count() > 0:
        flash(
            f"Cannot delete '{dept.name}' while doctors or appointments are linked to it. Deactivate it instead.",
            "warning",
        )
        return redirect(url_for("admin.departments"))
    name = dept.name
    log_audit("DEPARTMENT_DELETED", "Department", dept.id, f"Deleted {dept.code}")
    db.session.delete(dept)
    db.session.commit()
    flash(f"Department '{name}' deleted.", "info")
    return redirect(url_for("admin.departments"))


# ---------------------------------------------------------------------------
# Doctor CRUD
# ---------------------------------------------------------------------------
def _populate_department_choices(form: DoctorForm):
    depts = Department.query.order_by(Department.name.asc()).all()
    form.department_id.choices = [(d.id, f"{d.name} ({d.code})") for d in depts]


@admin_bp.route("/doctors")
@roles_required("admin")
def doctors():
    q = (request.args.get("q") or "").strip()
    dept_id = request.args.get("department", type=int)
    page = request.args.get("page", 1, type=int)

    query = Doctor.query.join(User).join(Department)
    if dept_id:
        query = query.filter(Doctor.department_id == dept_id)
    if q:
        like_term = f"%{q}%"
        query = query.filter(
            db.or_(
                User.full_name.ilike(like_term),
                User.email.ilike(like_term),
                Doctor.employee_code.ilike(like_term),
                Doctor.specialization.ilike(like_term),
            )
        )

    pagination = query.order_by(User.full_name.asc()).paginate(
        page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False
    )
    departments_list = Department.query.order_by(Department.name.asc()).all()
    return render_template(
        "admin/doctors.html",
        pagination=pagination,
        departments=departments_list,
        selected_department=dept_id,
        search_query=q,
    )


@admin_bp.route("/doctors/new", methods=["GET", "POST"])
@roles_required("admin")
def doctor_create():
    form = DoctorForm()
    _populate_department_choices(form)
    if not form.department_id.choices:
        flash("Please create at least one department before adding a doctor.", "warning")
        return redirect(url_for("admin.department_create"))

    if form.validate_on_submit():
        if not form.password.data:
            form.password.errors.append("An initial password is required for new doctor accounts.")
            return render_template("admin/doctor_form.html", form=form, is_edit=False)
        try:
            validate_strong_password(form, form.password)
        except Exception as exc:
            form.password.errors.append(str(exc))
            return render_template("admin/doctor_form.html", form=form, is_edit=False)

        email = form.email.data.strip().lower()
        if User.query.filter_by(email=email).first():
            flash("A user account with that email already exists.", "warning")
            return render_template("admin/doctor_form.html", form=form, is_edit=False)

        user = User(
            full_name=form.full_name.data.strip(),
            email=email,
            phone=(form.phone.data or "").strip() or None,
            role="doctor",
            is_active=form.is_active.data,
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.flush()

        doctor = Doctor(
            user_id=user.id,
            department_id=form.department_id.data,
            employee_code=generate_employee_code(),
            specialization=form.specialization.data.strip(),
            qualification=form.qualification.data.strip(),
            experience_years=form.experience_years.data,
            consultation_fee=form.consultation_fee.data,
            room_number=(form.room_number.data or "").strip() or None,
            available_days=",".join(
                [p.strip() for p in form.available_days.data.split(",") if p.strip()]
            ),
            slot_start_time=form.slot_start_time.data,
            slot_end_time=form.slot_end_time.data,
            slot_duration_minutes=form.slot_duration_minutes.data,
            bio=(form.bio.data or "").strip() or None,
        )
        db.session.add(doctor)
        db.session.flush()
        log_audit("DOCTOR_CREATED", "Doctor", doctor.id, f"Added {doctor.employee_code}")
        db.session.commit()
        flash(f"Doctor '{doctor.display_name}' ({doctor.employee_code}) added.", "success")
        return redirect(url_for("admin.doctors"))

    return render_template("admin/doctor_form.html", form=form, is_edit=False)


@admin_bp.route("/doctors/<int:doctor_id>/edit", methods=["GET", "POST"])
@roles_required("admin")
def doctor_edit(doctor_id: int):
    doctor = db.get_or_404(Doctor, doctor_id)
    form = DoctorForm(
        full_name=doctor.user.full_name,
        email=doctor.user.email,
        phone=doctor.user.phone,
        department_id=doctor.department_id,
        specialization=doctor.specialization,
        qualification=doctor.qualification,
        experience_years=doctor.experience_years,
        consultation_fee=doctor.consultation_fee,
        room_number=doctor.room_number,
        available_days=doctor.available_days,
        slot_start_time=doctor.slot_start_time,
        slot_end_time=doctor.slot_end_time,
        slot_duration_minutes=doctor.slot_duration_minutes,
        bio=doctor.bio,
        is_active=doctor.user.is_active,
    )
    _populate_department_choices(form)

    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        conflict = User.query.filter(User.email == email, User.id != doctor.user_id).first()
        if conflict:
            flash("Another account already uses that email address.", "warning")
            return render_template("admin/doctor_form.html", form=form, is_edit=True, doctor=doctor)

        if form.password.data:
            try:
                validate_strong_password(form, form.password)
            except Exception as exc:
                form.password.errors.append(str(exc))
                return render_template(
                    "admin/doctor_form.html", form=form, is_edit=True, doctor=doctor
                )
            doctor.user.set_password(form.password.data)

        doctor.user.full_name = form.full_name.data.strip()
        doctor.user.email = email
        doctor.user.phone = (form.phone.data or "").strip() or None
        doctor.user.is_active = form.is_active.data
        doctor.department_id = form.department_id.data
        doctor.specialization = form.specialization.data.strip()
        doctor.qualification = form.qualification.data.strip()
        doctor.experience_years = form.experience_years.data
        doctor.consultation_fee = form.consultation_fee.data
        doctor.room_number = (form.room_number.data or "").strip() or None
        doctor.available_days = ",".join(
            [p.strip() for p in form.available_days.data.split(",") if p.strip()]
        )
        doctor.slot_start_time = form.slot_start_time.data
        doctor.slot_end_time = form.slot_end_time.data
        doctor.slot_duration_minutes = form.slot_duration_minutes.data
        doctor.bio = (form.bio.data or "").strip() or None

        log_audit("DOCTOR_UPDATED", "Doctor", doctor.id, f"Updated {doctor.employee_code}")
        db.session.commit()
        flash(f"Doctor profile for '{doctor.display_name}' updated.", "success")
        return redirect(url_for("admin.doctors"))

    return render_template("admin/doctor_form.html", form=form, is_edit=True, doctor=doctor)


@admin_bp.route("/doctors/<int:doctor_id>/toggle-status", methods=["POST"])
@roles_required("admin")
def doctor_toggle_status(doctor_id: int):
    doctor = db.get_or_404(Doctor, doctor_id)
    doctor.user.is_active = not doctor.user.is_active
    state = "activated" if doctor.user.is_active else "deactivated"
    log_audit("DOCTOR_STATUS", "Doctor", doctor.id, f"{doctor.employee_code} {state}")
    db.session.commit()
    flash(f"{doctor.display_name} has been {state}.", "info")
    return redirect(url_for("admin.doctors"))


@admin_bp.route("/doctors/<int:doctor_id>/delete", methods=["POST"])
@roles_required("admin")
def doctor_delete(doctor_id: int):
    doctor = db.get_or_404(Doctor, doctor_id)
    if doctor.appointments.count() > 0 or doctor.prescriptions.count() > 0:
        flash(
            f"Cannot delete {doctor.display_name} because historical appointments exist. Deactivate the account instead.",
            "warning",
        )
        return redirect(url_for("admin.doctors"))
    name = doctor.display_name
    user = doctor.user
    log_audit("DOCTOR_DELETED", "Doctor", doctor.id, f"Deleted {doctor.employee_code}")
    db.session.delete(user)
    db.session.commit()
    flash(f"Doctor '{name}' removed.", "info")
    return redirect(url_for("admin.doctors"))


# ---------------------------------------------------------------------------
# Patient CRUD
# ---------------------------------------------------------------------------
@admin_bp.route("/patients")
@roles_required("admin")
def patients():
    q = (request.args.get("q") or "").strip()
    blood_group = (request.args.get("blood_group") or "").strip()
    page = request.args.get("page", 1, type=int)

    query = Patient.query.join(User)
    if blood_group:
        query = query.filter(Patient.blood_group == blood_group)
    if q:
        like_term = f"%{q}%"
        query = query.filter(
            db.or_(
                User.full_name.ilike(like_term),
                User.email.ilike(like_term),
                User.phone.ilike(like_term),
                Patient.patient_code.ilike(like_term),
            )
        )

    pagination = query.order_by(User.created_at.desc()).paginate(
        page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False
    )
    return render_template(
        "admin/patients.html",
        pagination=pagination,
        search_query=q,
        selected_blood_group=blood_group,
    )


@admin_bp.route("/patients/new", methods=["GET", "POST"])
@roles_required("admin")
def patient_create():
    form = PatientForm()
    if form.validate_on_submit():
        if not form.password.data:
            form.password.errors.append("An initial password is required for new patient accounts.")
            return render_template("admin/patient_form.html", form=form, is_edit=False)
        try:
            validate_strong_password(form, form.password)
        except Exception as exc:
            form.password.errors.append(str(exc))
            return render_template("admin/patient_form.html", form=form, is_edit=False)

        email = form.email.data.strip().lower()
        if User.query.filter_by(email=email).first():
            flash("A user account with that email already exists.", "warning")
            return render_template("admin/patient_form.html", form=form, is_edit=False)

        user = User(
            full_name=form.full_name.data.strip(),
            email=email,
            phone=(form.phone.data or "").strip() or None,
            role="patient",
            is_active=form.is_active.data,
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.flush()

        patient = Patient(
            user_id=user.id,
            patient_code=generate_patient_code(),
            date_of_birth=form.date_of_birth.data,
            gender=form.gender.data or None,
            blood_group=form.blood_group.data or None,
            address=(form.address.data or "").strip() or None,
            emergency_contact_name=(form.emergency_contact_name.data or "").strip() or None,
            emergency_contact_phone=(form.emergency_contact_phone.data or "").strip() or None,
            allergies=(form.allergies.data or "").strip() or None,
            medical_history=(form.medical_history.data or "").strip() or None,
        )
        db.session.add(patient)
        db.session.flush()
        log_audit("PATIENT_CREATED", "Patient", patient.id, f"Added {patient.patient_code}")
        db.session.commit()
        flash(f"Patient '{user.full_name}' ({patient.patient_code}) registered.", "success")
        return redirect(url_for("admin.patients"))

    return render_template("admin/patient_form.html", form=form, is_edit=False)


@admin_bp.route("/patients/<int:patient_id>")
@roles_required("admin")
def patient_detail(patient_id: int):
    patient = db.get_or_404(Patient, patient_id)
    appointments = (
        patient.appointments.order_by(
            Appointment.appointment_date.desc(), Appointment.time_slot.desc()
        ).all()
    )
    prescriptions = patient.prescriptions.order_by(Prescription.created_at.desc()).all()
    invoices = patient.invoices.order_by(Invoice.issue_date.desc()).all()
    return render_template(
        "admin/patient_detail.html",
        patient=patient,
        appointments=appointments,
        prescriptions=prescriptions,
        invoices=invoices,
    )


@admin_bp.route("/patients/<int:patient_id>/edit", methods=["GET", "POST"])
@roles_required("admin")
def patient_edit(patient_id: int):
    patient = db.get_or_404(Patient, patient_id)
    form = PatientForm(
        full_name=patient.user.full_name,
        email=patient.user.email,
        phone=patient.user.phone,
        date_of_birth=patient.date_of_birth,
        gender=patient.gender or "",
        blood_group=patient.blood_group or "",
        address=patient.address,
        emergency_contact_name=patient.emergency_contact_name,
        emergency_contact_phone=patient.emergency_contact_phone,
        allergies=patient.allergies,
        medical_history=patient.medical_history,
        is_active=patient.user.is_active,
    )
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        conflict = User.query.filter(User.email == email, User.id != patient.user_id).first()
        if conflict:
            flash("Another account already uses that email address.", "warning")
            return render_template(
                "admin/patient_form.html", form=form, is_edit=True, patient=patient
            )

        if form.password.data:
            try:
                validate_strong_password(form, form.password)
            except Exception as exc:
                form.password.errors.append(str(exc))
                return render_template(
                    "admin/patient_form.html", form=form, is_edit=True, patient=patient
                )
            patient.user.set_password(form.password.data)

        patient.user.full_name = form.full_name.data.strip()
        patient.user.email = email
        patient.user.phone = (form.phone.data or "").strip() or None
        patient.user.is_active = form.is_active.data
        patient.date_of_birth = form.date_of_birth.data
        patient.gender = form.gender.data or None
        patient.blood_group = form.blood_group.data or None
        patient.address = (form.address.data or "").strip() or None
        patient.emergency_contact_name = (form.emergency_contact_name.data or "").strip() or None
        patient.emergency_contact_phone = (form.emergency_contact_phone.data or "").strip() or None
        patient.allergies = (form.allergies.data or "").strip() or None
        patient.medical_history = (form.medical_history.data or "").strip() or None

        log_audit("PATIENT_UPDATED", "Patient", patient.id, f"Updated {patient.patient_code}")
        db.session.commit()
        flash(f"Patient record for '{patient.user.full_name}' updated.", "success")
        return redirect(url_for("admin.patient_detail", patient_id=patient.id))

    return render_template("admin/patient_form.html", form=form, is_edit=True, patient=patient)


@admin_bp.route("/patients/<int:patient_id>/toggle-status", methods=["POST"])
@roles_required("admin")
def patient_toggle_status(patient_id: int):
    patient = db.get_or_404(Patient, patient_id)
    patient.user.is_active = not patient.user.is_active
    state = "activated" if patient.user.is_active else "deactivated"
    log_audit("PATIENT_STATUS", "Patient", patient.id, f"{patient.patient_code} {state}")
    db.session.commit()
    flash(f"Patient '{patient.user.full_name}' has been {state}.", "info")
    return redirect(url_for("admin.patients"))


@admin_bp.route("/patients/<int:patient_id>/delete", methods=["POST"])
@roles_required("admin")
def patient_delete(patient_id: int):
    patient = db.get_or_404(Patient, patient_id)
    if patient.appointments.count() > 0 or patient.invoices.count() > 0:
        flash(
            "Cannot delete a patient with existing appointments or invoices. Deactivate the account instead.",
            "warning",
        )
        return redirect(url_for("admin.patients"))
    name = patient.user.full_name
    user = patient.user
    log_audit("PATIENT_DELETED", "Patient", patient.id, f"Deleted {patient.patient_code}")
    db.session.delete(user)
    db.session.commit()
    flash(f"Patient '{name}' removed.", "info")
    return redirect(url_for("admin.patients"))


# ---------------------------------------------------------------------------
# Audit Logs
# ---------------------------------------------------------------------------
@admin_bp.route("/audit-logs")
@roles_required("admin")
def audit_logs():
    page = request.args.get("page", 1, type=int)
    pagination = AuditLog.query.order_by(AuditLog.created_at.desc()).paginate(
        page=page, per_page=25, error_out=False
    )
    return render_template("admin/audit_logs.html", pagination=pagination)
