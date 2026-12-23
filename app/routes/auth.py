from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db
from app.forms import LoginForm, PatientRegisterForm
from app.models import Patient, User
from app.security import is_safe_url, log_audit, redirect_to_dashboard
from app.utils import generate_patient_code

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect_to_dashboard()

    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(form.password.data):
            flash("Invalid email or password. Please try again.", "danger")
            return render_template("auth/login.html", form=form), 401
        if not user.is_active:
            flash("Your account has been deactivated. Please contact the hospital admin.", "warning")
            return render_template("auth/login.html", form=form), 403

        login_user(user, remember=form.remember.data)
        log_audit("USER_LOGIN", "User", user.id, f"{user.role} signed in")
        db.session.commit()

        next_page = request.args.get("next")
        if next_page and is_safe_url(next_page):
            return redirect(next_page)
        flash(f"Welcome back, {user.full_name}!", "success")
        return redirect_to_dashboard(user)

    return render_template("auth/login.html", form=form)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect_to_dashboard()

    form = PatientRegisterForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        if User.query.filter_by(email=email).first():
            flash("An account with this email address already exists.", "warning")
            return render_template("auth/register.html", form=form), 409

        user = User(
            full_name=form.full_name.data.strip(),
            email=email,
            phone=form.phone.data.strip(),
            role="patient",
            is_active=True,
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
        )
        db.session.add(patient)
        log_audit("PATIENT_REGISTERED", "Patient", patient.id, f"Self-registered {patient.patient_code}")
        db.session.commit()

        login_user(user)
        flash(
            f"Account created! Your Patient ID is {patient.patient_code}. Welcome to CarePulse.",
            "success",
        )
        return redirect(url_for("patient.dashboard"))

    return render_template("auth/register.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    log_audit("USER_LOGOUT", "User", current_user.id, f"{current_user.role} signed out")
    db.session.commit()
    logout_user()
    flash("You have been signed out safely.", "info")
    return redirect(url_for("main.index"))
