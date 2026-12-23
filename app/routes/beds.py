from decimal import Decimal

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.forms import AdmissionForm, BedForm, ROOM_CATEGORY_CHOICES, RoomForm
from app.models import (
    Admission,
    Bed,
    Doctor,
    Invoice,
    InvoiceItem,
    Patient,
    Room,
    User,
    utc_now,
)
from app.security import log_audit, roles_required
from app.services.notifications import create_notification
from app.utils import generate_admission_code, generate_invoice_number

beds_bp = Blueprint("beds", __name__, url_prefix="/beds")


@beds_bp.route("/")
@roles_required("admin", "doctor")
def index():
    category = (request.args.get("category") or "").strip()
    status = (request.args.get("status") or "").strip()

    rooms_q = Room.query.order_by(Room.category.asc(), Room.room_number.asc())
    if category:
        rooms_q = rooms_q.filter(Room.category == category)
    rooms = rooms_q.all()

    total_beds = Bed.query.count()
    available_beds = Bed.query.filter_by(status="available").count()
    occupied_beds = Bed.query.filter_by(status="occupied").count()
    maintenance_beds = Bed.query.filter_by(status="maintenance").count()
    emergency_admitted = Admission.query.filter_by(
        status="admitted", admission_type="emergency"
    ).count()

    active_admissions = (
        Admission.query.filter_by(status="admitted")
        .order_by(Admission.admitted_at.desc())
        .all()
    )
    available_beds_list = (
        Bed.query.join(Room)
        .filter(Bed.status == "available", Room.is_active.is_(True))
        .order_by(Room.room_number.asc(), Bed.bed_number.asc())
        .all()
    )

    return render_template(
        "beds/index.html",
        rooms=rooms,
        categories=[c[0] for c in ROOM_CATEGORY_CHOICES],
        selected_category=category,
        selected_status=status,
        active_admissions=active_admissions,
        available_beds_list=available_beds_list,
        stats={
            "total": total_beds,
            "available": available_beds,
            "occupied": occupied_beds,
            "maintenance": maintenance_beds,
            "emergency": emergency_admitted,
        },
    )


@beds_bp.route("/rooms/new", methods=["GET", "POST"])
@roles_required("admin")
def room_create():
    form = RoomForm()
    if form.validate_on_submit():
        room_num = form.room_number.data.strip().upper()
        if Room.query.filter_by(room_number=room_num).first():
            flash(f"Room {room_num} already exists.", "warning")
            return render_template("beds/room_form.html", form=form, is_edit=False)

        room = Room(
            room_number=room_num,
            category=form.category.data,
            floor=(form.floor.data or "").strip() or None,
            daily_rate=form.daily_rate.data,
            description=(form.description.data or "").strip() or None,
            is_active=form.is_active.data,
        )
        db.session.add(room)
        db.session.flush()

        bed_count = form.initial_beds.data or 0
        for idx in range(1, bed_count + 1):
            db.session.add(Bed(room_id=room.id, bed_number=f"B{idx}", status="available"))

        log_audit("ROOM_CREATED", "Room", room.id, f"Added room {room.room_number} ({bed_count} beds)")
        db.session.commit()
        flash(f"Room {room.room_number} created with {bed_count} bed(s).", "success")
        return redirect(url_for("beds.index"))

    return render_template("beds/room_form.html", form=form, is_edit=False)


@beds_bp.route("/rooms/<int:room_id>/edit", methods=["GET", "POST"])
@roles_required("admin")
def room_edit(room_id: int):
    room = db.get_or_404(Room, room_id)
    form = RoomForm(obj=room)
    if form.validate_on_submit():
        room_num = form.room_number.data.strip().upper()
        conflict = Room.query.filter(Room.room_number == room_num, Room.id != room.id).first()
        if conflict:
            flash("Another room already uses that room number.", "warning")
            return render_template("beds/room_form.html", form=form, is_edit=True, room=room)

        room.room_number = room_num
        room.category = form.category.data
        room.floor = (form.floor.data or "").strip() or None
        room.daily_rate = form.daily_rate.data
        room.description = (form.description.data or "").strip() or None
        room.is_active = form.is_active.data
        log_audit("ROOM_UPDATED", "Room", room.id, f"Updated room {room.room_number}")
        db.session.commit()
        flash(f"Room {room.room_number} updated.", "success")
        return redirect(url_for("beds.index"))

    return render_template("beds/room_form.html", form=form, is_edit=True, room=room)


@beds_bp.route("/beds/new", methods=["GET", "POST"])
@roles_required("admin")
def bed_create():
    form = BedForm()
    rooms = Room.query.order_by(Room.room_number.asc()).all()
    form.room_id.choices = [(r.id, f"{r.room_number} ({r.category})") for r in rooms]
    if not rooms:
        flash("Please create a room first.", "warning")
        return redirect(url_for("beds.room_create"))

    if request.method == "GET" and request.args.get("room_id", type=int):
        form.room_id.data = request.args.get("room_id", type=int)

    if form.validate_on_submit():
        bed_num = form.bed_number.data.strip().upper()
        if Bed.query.filter_by(room_id=form.room_id.data, bed_number=bed_num).first():
            flash("That bed number already exists in the selected room.", "warning")
            return render_template("beds/bed_form.html", form=form)

        bed = Bed(
            room_id=form.room_id.data,
            bed_number=bed_num,
            status=form.status.data if form.status.data != "occupied" else "available",
            notes=(form.notes.data or "").strip() or None,
        )
        db.session.add(bed)
        db.session.flush()
        log_audit("BED_CREATED", "Bed", bed.id, f"Added bed {bed.bed_number}")
        db.session.commit()
        flash(f"Bed {bed.bed_number} added successfully.", "success")
        return redirect(url_for("beds.index"))

    return render_template("beds/bed_form.html", form=form)


@beds_bp.route("/<int:bed_id>/status", methods=["POST"])
@roles_required("admin")
def bed_status(bed_id: int):
    bed = db.get_or_404(Bed, bed_id)
    new_status = (request.form.get("status") or "").strip().lower()
    if bed.status == "occupied":
        flash("Discharge or transfer the patient before changing an occupied bed's status.", "warning")
        return redirect(url_for("beds.index"))
    if new_status not in ("available", "maintenance"):
        flash("Invalid bed status.", "danger")
        return redirect(url_for("beds.index"))
    bed.status = new_status
    log_audit("BED_STATUS", "Bed", bed.id, f"{bed.label} -> {new_status}")
    db.session.commit()
    flash(f"Bed {bed.label} marked as {new_status.title()}.", "info")
    return redirect(url_for("beds.index"))


@beds_bp.route("/admit", methods=["GET", "POST"])
@roles_required("admin")
def admit():
    form = AdmissionForm()
    patients = Patient.query.join(User).filter(User.is_active.is_(True)).order_by(User.full_name.asc()).all()
    doctors = Doctor.query.join(User).filter(User.is_active.is_(True)).order_by(User.full_name.asc()).all()
    avail_beds = (
        Bed.query.join(Room)
        .filter(Bed.status == "available", Room.is_active.is_(True))
        .order_by(Room.category.asc(), Room.room_number.asc(), Bed.bed_number.asc())
        .all()
    )

    form.patient_id.choices = [(p.id, f"{p.user.full_name} ({p.patient_code})") for p in patients]
    form.doctor_id.choices = [(0, "— Unassigned —")] + [
        (d.id, f"{d.display_name} ({d.department.name})") for d in doctors
    ]
    form.bed_id.choices = [
        (b.id, f"{b.room.room_number} - Bed {b.bed_number} ({b.room.category}, {b.room.daily_rate}/day)")
        for b in avail_beds
    ]

    if request.method == "GET" and request.args.get("bed_id", type=int):
        form.bed_id.data = request.args.get("bed_id", type=int)

    if not avail_beds:
        flash("No beds are currently available for admission.", "warning")

    if form.validate_on_submit():
        bed = db.session.get(Bed, form.bed_id.data)
        if not bed or bed.status != "available":
            flash("Selected bed is no longer available. Please choose another bed.", "danger")
            return render_template("beds/admit.html", form=form), 409

        patient = db.session.get(Patient, form.patient_id.data)
        if not patient:
            flash("Select a valid patient.", "danger")
            return render_template("beds/admit.html", form=form)

        adm = Admission(
            admission_code=generate_admission_code(),
            patient_id=patient.id,
            doctor_id=form.doctor_id.data or None,
            bed_id=bed.id,
            admission_type=form.admission_type.data,
            status="admitted",
            reason=form.reason.data.strip(),
            diagnosis=(form.diagnosis.data or "").strip() or None,
            daily_rate_snapshot=bed.room.daily_rate,
        )
        adm.sync_bed_key()
        bed.status = "occupied"
        db.session.add(adm)
        try:
            db.session.flush()
            create_notification(
                patient.user_id,
                f"Admission Confirmed ({adm.admission_code})",
                f"You have been admitted to {bed.label} ({bed.room.category}).",
                category="admission",
                link_url="/patient/dashboard",
            )
            log_audit("PATIENT_ADMITTED", "Admission", adm.id, f"{patient.patient_code} -> {bed.label}")
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("That bed was just assigned to another patient. Please choose a different bed.", "danger")
            return render_template("beds/admit.html", form=form), 409

        flash(f"Patient {patient.user.full_name} admitted to {bed.label} ({adm.admission_code}).", "success")
        return redirect(url_for("beds.index"))

    return render_template("beds/admit.html", form=form)


@beds_bp.route("/admissions")
@roles_required("admin", "doctor")
def admissions():
    status = (request.args.get("status") or "").strip().lower()
    query = Admission.query
    if status in ("admitted", "discharged"):
        query = query.filter(Admission.status == status)
    if current_user.is_doctor and current_user.doctor_profile:
        query = query.filter(Admission.doctor_id == current_user.doctor_profile.id)
    records = query.order_by(Admission.admitted_at.desc()).all()
    return render_template("beds/admissions.html", admissions=records, selected_status=status)


@beds_bp.route("/admissions/<int:admission_id>/discharge", methods=["POST"])
@roles_required("admin")
def discharge(admission_id: int):
    adm = db.get_or_404(Admission, admission_id)
    if adm.status != "admitted":
        flash("This patient has already been discharged.", "info")
        return redirect(url_for("beds.index"))

    summary = (request.form.get("discharge_summary") or "").strip()
    generate_inv = request.form.get("generate_invoice") == "1"

    adm.discharged_at = utc_now()
    adm.status = "discharged"
    adm.discharge_summary = summary or None
    adm.total_room_charge = adm.computed_room_charge
    adm.sync_bed_key()
    adm.bed.status = "available"

    if generate_inv and adm.total_room_charge > Decimal("0.00"):
        inv = Invoice(
            invoice_number=generate_invoice_number(),
            admission_id=adm.id,
            patient_id=adm.patient_id,
            created_by_id=current_user.id,
            tax_rate=Decimal("5.00"),
            notes=f"Inpatient room charges for admission {adm.admission_code} ({adm.stay_days} day(s)).",
        )
        db.session.add(inv)
        db.session.flush()
        db.session.add(
            InvoiceItem(
                invoice_id=inv.id,
                description=f"{adm.bed.room.category} — {adm.bed.label} ({adm.stay_days} day(s))",
                quantity=adm.stay_days,
                unit_price=adm.daily_rate_snapshot,
                line_total=adm.total_room_charge,
            )
        )
        db.session.flush()
        inv.recalculate_totals()
        create_notification(
            adm.patient.user_id,
            f"Discharge Invoice {inv.invoice_number}",
            f"A discharge invoice of {inv.total_amount:.2f} has been generated.",
            category="billing",
            link_url=f"/billing/{inv.id}",
        )

    create_notification(
        adm.patient.user_id,
        f"Discharged ({adm.admission_code})",
        f"You have been discharged from {adm.bed.label}. Wishing you a speedy recovery!",
        category="admission",
        link_url="/patient/dashboard",
    )
    log_audit("PATIENT_DISCHARGED", "Admission", adm.id, f"{adm.admission_code} room charge {adm.total_room_charge}")
    db.session.commit()
    flash(f"Patient discharged. Room charge calculated: {adm.total_room_charge:.2f}. Bed {adm.bed.label} is now available.", "success")
    return redirect(url_for("beds.index"))


@beds_bp.route("/admissions/<int:admission_id>/transfer", methods=["POST"])
@roles_required("admin")
def transfer(admission_id: int):
    adm = db.get_or_404(Admission, admission_id)
    if adm.status != "admitted":
        flash("Only currently admitted patients can be transferred.", "warning")
        return redirect(url_for("beds.index"))

    new_bed_id = request.form.get("new_bed_id", type=int)
    new_bed = db.session.get(Bed, new_bed_id) if new_bed_id else None
    if not new_bed or new_bed.status != "available":
        flash("Please choose an available target bed.", "danger")
        return redirect(url_for("beds.index"))

    old_bed = adm.bed
    old_label = old_bed.label
    old_bed.status = "available"
    adm.bed_id = new_bed.id
    adm.daily_rate_snapshot = new_bed.room.daily_rate
    adm.sync_bed_key()
    new_bed.status = "occupied"

    try:
        db.session.flush()
        log_audit("BED_TRANSFERRED", "Admission", adm.id, f"{old_label} -> {new_bed.label}")
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("Transfer failed because the target bed is already occupied.", "danger")
        return redirect(url_for("beds.index")), 409

    flash(f"Patient transferred from {old_label} to {new_bed.label}.", "success")
    return redirect(url_for("beds.index"))
