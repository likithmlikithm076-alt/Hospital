from flask import Blueprint, Response, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.forms import PrescriptionForm
from app.models import Appointment, Doctor, Patient, Prescription, PrescriptionItem, User
from app.security import log_audit, roles_required
from app.services.notifications import create_notification
from app.services.pdf import build_prescription_pdf
from app.utils import generate_prescription_code

prescriptions_bp = Blueprint("prescriptions", __name__, url_prefix="/prescriptions")


def _can_view_prescription(rx: Prescription) -> bool:
    if current_user.is_admin:
        return True
    if current_user.is_doctor and current_user.doctor_profile:
        return rx.doctor_id == current_user.doctor_profile.id
    if current_user.is_patient and current_user.patient_profile:
        return rx.patient_id == current_user.patient_profile.id
    return False


def _extract_medicine_rows() -> list[dict]:
    names = request.form.getlist("medicine_name[]")
    dosages = request.form.getlist("dosage[]")
    frequencies = request.form.getlist("frequency[]")
    durations = request.form.getlist("duration[]")
    instructions = request.form.getlist("instructions[]")

    rows = []
    for idx, name in enumerate(names):
        med = (name or "").strip()
        if not med:
            continue
        dosage = (dosages[idx] if idx < len(dosages) else "").strip() or "As directed"
        freq = (frequencies[idx] if idx < len(frequencies) else "").strip() or "Once daily"
        dur = (durations[idx] if idx < len(durations) else "").strip() or "5 days"
        inst = (instructions[idx] if idx < len(instructions) else "").strip() or None
        rows.append(
            {
                "medicine_name": med[:150],
                "dosage": dosage[:80],
                "frequency": freq[:80],
                "duration": dur[:80],
                "instructions": inst[:255] if inst else None,
            }
        )
    return rows


@prescriptions_bp.route("/")
@login_required
def list_prescriptions():
    q = (request.args.get("q") or "").strip()
    page = request.args.get("page", 1, type=int)

    query = Prescription.query
    if current_user.is_doctor:
        query = query.filter(Prescription.doctor_id == current_user.doctor_profile.id)
    elif current_user.is_patient:
        query = query.filter(Prescription.patient_id == current_user.patient_profile.id)

    if q:
        like_term = f"%{q}%"
        p_user = db.aliased(User)
        d_user = db.aliased(User)
        query = (
            query.join(Patient, Prescription.patient_id == Patient.id)
            .join(p_user, Patient.user_id == p_user.id)
            .join(Doctor, Prescription.doctor_id == Doctor.id)
            .join(d_user, Doctor.user_id == d_user.id)
            .filter(
                db.or_(
                    Prescription.prescription_code.ilike(like_term),
                    Prescription.diagnosis.ilike(like_term),
                    p_user.full_name.ilike(like_term),
                    d_user.full_name.ilike(like_term),
                )
            )
        )

    pagination = query.order_by(Prescription.created_at.desc()).paginate(
        page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False
    )
    return render_template("prescriptions/list.html", pagination=pagination, search_query=q)


@prescriptions_bp.route("/create/<int:appointment_id>", methods=["GET", "POST"])
@roles_required("doctor", "admin")
def create(appointment_id: int):
    appt = db.get_or_404(Appointment, appointment_id)
    if current_user.is_doctor and appt.doctor_id != current_user.doctor_profile.id:
        abort(403)
    if appt.status == "cancelled":
        flash("Cannot issue a prescription for a cancelled appointment.", "warning")
        return redirect(url_for("appointments.detail", appointment_id=appt.id))
    if appt.prescription:
        return redirect(url_for("prescriptions.detail", prescription_id=appt.prescription.id))

    form = PrescriptionForm()
    if form.validate_on_submit():
        med_rows = _extract_medicine_rows()
        if not med_rows:
            flash("Please add at least one prescribed medicine.", "danger")
            return render_template(
                "prescriptions/form.html", form=form, appt=appt, is_edit=False, items=[]
            )

        rx = Prescription(
            prescription_code=generate_prescription_code(),
            appointment_id=appt.id,
            doctor_id=appt.doctor_id,
            patient_id=appt.patient_id,
            diagnosis=form.diagnosis.data.strip(),
            symptoms=(form.symptoms.data or "").strip() or None,
            vital_signs=(form.vital_signs.data or "").strip() or None,
            advice=(form.advice.data or "").strip() or None,
            follow_up_date=form.follow_up_date.data,
        )
        db.session.add(rx)
        db.session.flush()

        for row in med_rows:
            db.session.add(PrescriptionItem(prescription_id=rx.id, **row))

        # Auto-mark appointment completed when doctor saves a prescription
        if appt.status == "scheduled":
            appt.status = "completed"
            appt.sync_slot_keys()

        create_notification(
            appt.patient.user_id,
            f"Prescription Ready ({rx.prescription_code})",
            f"{appt.doctor.display_name} issued a prescription for your visit on {appt.appointment_date.strftime('%d %b %Y')}.",
            category="prescription",
            link_url=f"/prescriptions/{rx.id}",
        )
        log_audit("PRESCRIPTION_CREATED", "Prescription", rx.id, f"{rx.prescription_code}")
        db.session.commit()
        flash(f"Prescription {rx.prescription_code} saved successfully.", "success")
        return redirect(url_for("prescriptions.detail", prescription_id=rx.id))

    return render_template("prescriptions/form.html", form=form, appt=appt, is_edit=False, items=[])


@prescriptions_bp.route("/<int:prescription_id>")
@login_required
def detail(prescription_id: int):
    rx = db.get_or_404(Prescription, prescription_id)
    if not _can_view_prescription(rx):
        abort(403)
    return render_template("prescriptions/detail.html", rx=rx)


@prescriptions_bp.route("/<int:prescription_id>/pdf")
@login_required
def download_pdf(prescription_id: int):
    rx = db.get_or_404(Prescription, prescription_id)
    if not _can_view_prescription(rx):
        abort(403)
    pdf_bytes = build_prescription_pdf(rx, current_app.config)
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{rx.prescription_code}.pdf"'},
    )


@prescriptions_bp.route("/<int:prescription_id>/edit", methods=["GET", "POST"])
@roles_required("doctor", "admin")
def edit(prescription_id: int):
    rx = db.get_or_404(Prescription, prescription_id)
    if current_user.is_doctor and rx.doctor_id != current_user.doctor_profile.id:
        abort(403)

    form = PrescriptionForm(obj=rx)
    if form.validate_on_submit():
        med_rows = _extract_medicine_rows()
        if not med_rows:
            flash("Please keep at least one medicine on the prescription.", "danger")
            return render_template(
                "prescriptions/form.html",
                form=form,
                appt=rx.appointment,
                rx=rx,
                is_edit=True,
                items=rx.items,
            )

        rx.diagnosis = form.diagnosis.data.strip()
        rx.symptoms = (form.symptoms.data or "").strip() or None
        rx.vital_signs = (form.vital_signs.data or "").strip() or None
        rx.advice = (form.advice.data or "").strip() or None
        rx.follow_up_date = form.follow_up_date.data

        PrescriptionItem.query.filter_by(prescription_id=rx.id).delete()
        for row in med_rows:
            db.session.add(PrescriptionItem(prescription_id=rx.id, **row))

        log_audit("PRESCRIPTION_UPDATED", "Prescription", rx.id, f"{rx.prescription_code}")
        db.session.commit()
        flash(f"Prescription {rx.prescription_code} updated.", "success")
        return redirect(url_for("prescriptions.detail", prescription_id=rx.id))

    return render_template(
        "prescriptions/form.html",
        form=form,
        appt=rx.appointment,
        rx=rx,
        is_edit=True,
        items=rx.items,
    )
