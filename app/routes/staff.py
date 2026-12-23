from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.extensions import db
from app.forms import STAFF_ROLE_CHOICES, StaffForm
from app.models import Department, Staff
from app.security import log_audit, roles_required
from app.utils import generate_staff_code

staff_bp = Blueprint("staff", __name__, url_prefix="/staff")


@staff_bp.route("/")
@roles_required("admin")
def index():
    q = (request.args.get("q") or "").strip()
    role_filter = (request.args.get("role") or "").strip()
    dept_id = request.args.get("department", type=int)

    query = Staff.query
    if role_filter:
        query = query.filter(Staff.role_title == role_filter)
    if dept_id:
        query = query.filter(Staff.department_id == dept_id)
    if q:
        like_term = f"%{q}%"
        query = query.filter(
            db.or_(
                Staff.full_name.ilike(like_term),
                Staff.staff_code.ilike(like_term),
                Staff.email.ilike(like_term),
                Staff.role_title.ilike(like_term),
            )
        )

    members = query.order_by(Staff.full_name.asc()).all()
    departments = Department.query.order_by(Department.name.asc()).all()
    return render_template(
        "staff/index.html",
        members=members,
        departments=departments,
        roles=[r[0] for r in STAFF_ROLE_CHOICES],
        search_query=q,
        selected_role=role_filter,
        selected_department=dept_id,
    )


@staff_bp.route("/new", methods=["GET", "POST"])
@roles_required("admin")
def create():
    form = StaffForm()
    depts = Department.query.order_by(Department.name.asc()).all()
    form.department_id.choices = [(0, "— General / Administration —")] + [(d.id, d.name) for d in depts]

    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        if Staff.query.filter_by(email=email).first():
            flash("A staff member with that email already exists.", "warning")
            return render_template("staff/form.html", form=form, is_edit=False)

        member = Staff(
            staff_code=generate_staff_code(),
            full_name=form.full_name.data.strip(),
            role_title=form.role_title.data,
            department_id=form.department_id.data or None,
            email=email,
            phone=(form.phone.data or "").strip() or None,
            shift=form.shift.data,
            join_date=form.join_date.data,
            notes=(form.notes.data or "").strip() or None,
            is_active=form.is_active.data,
        )
        db.session.add(member)
        db.session.flush()
        log_audit("STAFF_CREATED", "Staff", member.id, f"{member.staff_code} ({member.role_title})")
        db.session.commit()
        flash(f"Staff member '{member.full_name}' added.", "success")
        return redirect(url_for("staff.index"))

    return render_template("staff/form.html", form=form, is_edit=False)


@staff_bp.route("/<int:staff_id>/edit", methods=["GET", "POST"])
@roles_required("admin")
def edit(staff_id: int):
    member = db.get_or_404(Staff, staff_id)
    form = StaffForm(obj=member)
    depts = Department.query.order_by(Department.name.asc()).all()
    form.department_id.choices = [(0, "— General / Administration —")] + [(d.id, d.name) for d in depts]
    if request.method == "GET":
        form.department_id.data = member.department_id or 0

    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        conflict = Staff.query.filter(Staff.email == email, Staff.id != member.id).first()
        if conflict:
            flash("Another staff member already uses that email.", "warning")
            return render_template("staff/form.html", form=form, is_edit=True, member=member)

        member.full_name = form.full_name.data.strip()
        member.role_title = form.role_title.data
        member.department_id = form.department_id.data or None
        member.email = email
        member.phone = (form.phone.data or "").strip() or None
        member.shift = form.shift.data
        member.join_date = form.join_date.data
        member.notes = (form.notes.data or "").strip() or None
        member.is_active = form.is_active.data
        log_audit("STAFF_UPDATED", "Staff", member.id, f"{member.staff_code}")
        db.session.commit()
        flash(f"Staff record for '{member.full_name}' updated.", "success")
        return redirect(url_for("staff.index"))

    return render_template("staff/form.html", form=form, is_edit=True, member=member)


@staff_bp.route("/<int:staff_id>/toggle-status", methods=["POST"])
@roles_required("admin")
def toggle_status(staff_id: int):
    member = db.get_or_404(Staff, staff_id)
    member.is_active = not member.is_active
    state = "activated" if member.is_active else "deactivated"
    log_audit("STAFF_STATUS", "Staff", member.id, f"{member.staff_code} {state}")
    db.session.commit()
    flash(f"{member.full_name} has been {state}.", "info")
    return redirect(url_for("staff.index"))
