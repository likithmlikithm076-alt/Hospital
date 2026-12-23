import os

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, send_from_directory, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.forms import LabOrderForm, LabTestForm
from app.models import Doctor, LabOrder, LaboratoryTest, MedicalReport, Patient, User, utc_now
from app.security import log_audit, roles_required
from app.services.notifications import create_notification
from app.utils import (
    generate_lab_order_code,
    generate_lab_test_code,
    generate_report_code,
    save_uploaded_file,
)

lab_bp = Blueprint("lab", __name__, url_prefix="/lab")


def _can_access_patient_lab(patient_id: int) -> bool:
    if current_user.is_admin:
        return True
    if current_user.is_patient and current_user.patient_profile:
        return current_user.patient_profile.id == patient_id
    if current_user.is_doctor and current_user.doctor_profile:
        # Doctors can view orders/reports they ordered or for patients assigned via appointments
        from app.models import Appointment

        if LabOrder.query.filter_by(patient_id=patient_id, doctor_id=current_user.doctor_profile.id).first():
            return True
        return bool(
            Appointment.query.filter_by(
                patient_id=patient_id, doctor_id=current_user.doctor_profile.id
            ).first()
        )
    return False


@lab_bp.route("/")
@login_required
def index():
    status = (request.args.get("status") or "").strip().lower()
    q = (request.args.get("q") or "").strip()

    orders_q = LabOrder.query
    if current_user.is_patient:
        orders_q = orders_q.filter(LabOrder.patient_id == current_user.patient_profile.id)
    elif current_user.is_doctor:
        orders_q = orders_q.filter(LabOrder.doctor_id == current_user.doctor_profile.id)

    if status in ("ordered", "in_progress", "completed"):
        orders_q = orders_q.filter(LabOrder.status == status)
    if q:
        like_term = f"%{q}%"
        orders_q = (
            orders_q.join(Patient, LabOrder.patient_id == Patient.id)
            .join(User, Patient.user_id == User.id)
            .join(LaboratoryTest, LabOrder.test_id == LaboratoryTest.id)
            .filter(
                db.or_(
                    LabOrder.order_code.ilike(like_term),
                    User.full_name.ilike(like_term),
                    LaboratoryTest.name.ilike(like_term),
                )
            )
        )

    orders = orders_q.order_by(LabOrder.ordered_at.desc()).all()
    tests = LaboratoryTest.query.order_by(LaboratoryTest.category.asc(), LaboratoryTest.name.asc()).all()

    reports_q = MedicalReport.query
    if current_user.is_patient:
        reports_q = reports_q.filter(MedicalReport.patient_id == current_user.patient_profile.id)
    elif current_user.is_doctor:
        from app.models import Appointment

        assigned_ids = (
            db.session.query(Appointment.patient_id)
            .filter(Appointment.doctor_id == current_user.doctor_profile.id)
            .distinct()
        )
        reports_q = reports_q.filter(MedicalReport.patient_id.in_(assigned_ids))
    reports = reports_q.order_by(MedicalReport.created_at.desc()).all()

    return render_template(
        "lab/index.html",
        orders=orders,
        tests=tests,
        reports=reports,
        selected_status=status,
        search_query=q,
    )


@lab_bp.route("/tests/new", methods=["GET", "POST"])
@roles_required("admin")
def test_create():
    form = LabTestForm()
    if form.validate_on_submit():
        name = form.name.data.strip()
        if LaboratoryTest.query.filter(db.func.lower(LaboratoryTest.name) == name.lower()).first():
            flash("A lab test with that name already exists.", "warning")
            return render_template("lab/test_form.html", form=form, is_edit=False)
        test = LaboratoryTest(
            test_code=generate_lab_test_code(),
            name=name,
            category=form.category.data.strip(),
            price=form.price.data,
            normal_range=(form.normal_range.data or "").strip() or None,
            description=(form.description.data or "").strip() or None,
            is_active=form.is_active.data,
        )
        db.session.add(test)
        db.session.flush()
        log_audit("LAB_TEST_CREATED", "LaboratoryTest", test.id, f"{test.test_code}: {test.name}")
        db.session.commit()
        flash(f"Lab test '{test.name}' added.", "success")
        return redirect(url_for("lab.index"))
    return render_template("lab/test_form.html", form=form, is_edit=False)


@lab_bp.route("/tests/<int:test_id>/edit", methods=["GET", "POST"])
@roles_required("admin")
def test_edit(test_id: int):
    test = db.get_or_404(LaboratoryTest, test_id)
    form = LabTestForm(obj=test)
    if form.validate_on_submit():
        test.name = form.name.data.strip()
        test.category = form.category.data.strip()
        test.price = form.price.data
        test.normal_range = (form.normal_range.data or "").strip() or None
        test.description = (form.description.data or "").strip() or None
        test.is_active = form.is_active.data
        log_audit("LAB_TEST_UPDATED", "LaboratoryTest", test.id, f"{test.test_code}")
        db.session.commit()
        flash(f"Lab test '{test.name}' updated.", "success")
        return redirect(url_for("lab.index"))
    return render_template("lab/test_form.html", form=form, is_edit=True, test=test)


@lab_bp.route("/orders/new", methods=["GET", "POST"])
@roles_required("admin", "doctor")
def order_create():
    form = LabOrderForm()
    if current_user.is_doctor:
        from app.models import Appointment

        pat_ids = (
            db.session.query(Appointment.patient_id)
            .filter(Appointment.doctor_id == current_user.doctor_profile.id)
            .distinct()
        )
        patients = Patient.query.filter(Patient.id.in_(pat_ids)).join(User).order_by(User.full_name.asc()).all()
        form.doctor_id.choices = [(current_user.doctor_profile.id, current_user.doctor_profile.display_name)]
    else:
        patients = Patient.query.join(User).order_by(User.full_name.asc()).all()
        doctors = Doctor.query.join(User).filter(User.is_active.is_(True)).order_by(User.full_name.asc()).all()
        form.doctor_id.choices = [(0, "— Walk-in / Admin —")] + [
            (d.id, f"{d.display_name} ({d.department.name})") for d in doctors
        ]

    tests = LaboratoryTest.query.filter_by(is_active=True).order_by(LaboratoryTest.name.asc()).all()
    form.patient_id.choices = [(p.id, f"{p.user.full_name} ({p.patient_code})") for p in patients]
    form.test_id.choices = [(t.id, f"{t.name} ({t.category} — {t.price:.2f})") for t in tests]

    if not tests:
        flash("Please add at least one lab test first.", "warning")
        return redirect(url_for("lab.index"))

    if form.validate_on_submit():
        order = LabOrder(
            order_code=generate_lab_order_code(),
            patient_id=form.patient_id.data,
            doctor_id=(
                current_user.doctor_profile.id
                if current_user.is_doctor
                else (form.doctor_id.data or None)
            ),
            test_id=form.test_id.data,
            status="ordered",
            technician_notes=(form.technician_notes.data or "").strip() or None,
        )
        db.session.add(order)
        db.session.flush()
        create_notification(
            order.patient.user_id,
            f"Lab Test Ordered: {order.test.name}",
            f"Order {order.order_code} has been scheduled at our diagnostic lab.",
            category="lab",
            link_url="/lab/",
        )
        log_audit("LAB_ORDER_CREATED", "LabOrder", order.id, f"{order.order_code}")
        db.session.commit()
        flash(f"Lab order {order.order_code} created.", "success")
        return redirect(url_for("lab.index"))

    return render_template("lab/order_form.html", form=form)


@lab_bp.route("/orders/<int:order_id>/update", methods=["POST"])
@roles_required("admin", "doctor")
def order_update(order_id: int):
    order = db.get_or_404(LabOrder, order_id)
    if current_user.is_doctor and order.doctor_id != current_user.doctor_profile.id:
        abort(403)

    new_status = (request.form.get("status") or order.status).strip().lower()
    if new_status not in ("ordered", "in_progress", "completed"):
        flash("Invalid lab order status.", "danger")
        return redirect(url_for("lab.index"))

    order.status = new_status
    order.result_value = (request.form.get("result_value") or "").strip() or None
    order.technician_notes = (request.form.get("technician_notes") or "").strip() or None
    if new_status == "completed" and not order.completed_at:
        order.completed_at = utc_now()
        create_notification(
            order.patient.user_id,
            f"Lab Results Ready: {order.test.name}",
            f"Results for order {order.order_code} are now available in your portal.",
            category="lab",
            link_url="/lab/",
        )

    log_audit("LAB_ORDER_UPDATED", "LabOrder", order.id, f"{order.order_code} -> {new_status}")
    db.session.commit()
    flash(f"Lab order {order.order_code} updated.", "success")
    return redirect(url_for("lab.index"))


@lab_bp.route("/reports/upload", methods=["POST"])
@roles_required("admin", "doctor")
def report_upload():
    patient_id = request.form.get("patient_id", type=int)
    lab_order_id = request.form.get("lab_order_id", type=int) or None
    title = (request.form.get("title") or "").strip()
    category = (request.form.get("category") or "Lab Report").strip()
    notes = (request.form.get("notes") or "").strip() or None
    file_obj = request.files.get("report_file")

    patient = db.session.get(Patient, patient_id) if patient_id else None
    if not patient or not title:
        flash("Select a patient and enter a report title.", "danger")
        return redirect(url_for("lab.index"))

    if current_user.is_doctor and not _can_access_patient_lab(patient.id):
        abort(403)

    try:
        orig_name, stored_rel, size_bytes = save_uploaded_file(
            file_obj, "reports", current_app.config["ALLOWED_REPORT_EXTENSIONS"]
        )
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("lab.index"))

    report = MedicalReport(
        report_code=generate_report_code(),
        patient_id=patient.id,
        lab_order_id=lab_order_id,
        uploaded_by_id=current_user.id,
        title=title[:150],
        category=category[:60],
        original_filename=orig_name,
        stored_filename=stored_rel,
        mime_type=file_obj.mimetype,
        file_size=size_bytes,
        notes=notes,
    )
    db.session.add(report)
    db.session.flush()
    create_notification(
        patient.user_id,
        f"New Medical Report: {report.title}",
        f"Report {report.report_code} has been uploaded to your health records.",
        category="report",
        link_url="/lab/",
    )
    log_audit("REPORT_UPLOADED", "MedicalReport", report.id, f"{report.report_code} ({orig_name})")
    db.session.commit()
    flash(f"Medical report '{report.title}' uploaded successfully.", "success")
    return redirect(url_for("lab.index"))


@lab_bp.route("/reports/<int:report_id>/download")
@login_required
def report_download(report_id: int):
    report = db.get_or_404(MedicalReport, report_id)
    if not _can_access_patient_lab(report.patient_id):
        abort(403)
    upload_root = current_app.config["UPLOAD_FOLDER"]
    abs_path = os.path.join(upload_root, report.stored_filename)
    if not os.path.isfile(abs_path):
        flash("Report file not found on server.", "danger")
        return redirect(url_for("lab.index"))
    directory, filename = os.path.split(abs_path)
    return send_from_directory(
        directory,
        filename,
        as_attachment=True,
        download_name=report.original_filename,
    )
