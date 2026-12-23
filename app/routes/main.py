from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.forms import PasswordChangeForm
from app.models import Department, Doctor, Patient, User
from app.security import log_audit

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    departments = (
        Department.query.filter_by(is_active=True).order_by(Department.name.asc()).limit(6).all()
    )
    doctors = (
        Doctor.query.join(User)
        .filter(User.is_active.is_(True))
        .order_by(Doctor.experience_years.desc())
        .limit(4)
        .all()
    )
    stats = {
        "departments": Department.query.filter_by(is_active=True).count(),
        "doctors": Doctor.query.join(User).filter(User.is_active.is_(True)).count(),
        "patients": Patient.query.count(),
    }
    return render_template("index.html", departments=departments, doctors=doctors, stats=stats)


@main_bp.route("/doctors")
def public_doctors():
    dept_id = request.args.get("department", type=int)
    q = (request.args.get("q") or "").strip()

    query = Doctor.query.join(User).join(Department).filter(User.is_active.is_(True))
    if dept_id:
        query = query.filter(Doctor.department_id == dept_id)
    if q:
        like_term = f"%{q}%"
        query = query.filter(
            db.or_(
                User.full_name.ilike(like_term),
                Doctor.specialization.ilike(like_term),
                Department.name.ilike(like_term),
            )
        )

    doctors = query.order_by(User.full_name.asc()).all()
    departments = Department.query.filter_by(is_active=True).order_by(Department.name.asc()).all()
    return render_template(
        "public_doctors.html",
        doctors=doctors,
        departments=departments,
        selected_department=dept_id,
        search_query=q,
    )


@main_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    password_form = PasswordChangeForm()
    if request.method == "POST" and password_form.validate_on_submit():
        if not current_user.check_password(password_form.current_password.data):
            flash("Your current password is incorrect.", "danger")
        else:
            current_user.set_password(password_form.new_password.data)
            log_audit("PASSWORD_CHANGED", "User", current_user.id, "User changed own password")
            db.session.commit()
            flash("Your password has been updated securely.", "success")
            return redirect(url_for("main.profile"))
    return render_template("profile.html", password_form=password_form)
