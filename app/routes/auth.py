from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db
from app.forms import ForgotPasswordForm, LoginForm, PatientRegisterForm, ResetPasswordForm
from app.models import Patient, User
from app.security import (
    clear_login_failures,
    generate_reset_token,
    is_login_rate_limited,
    is_safe_url,
    log_audit,
    record_login_failure,
    redirect_to_dashboard,
    verify_reset_token,
)
from app.services.notifications import create_notification
from app.utils import generate_patient_code

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect_to_dashboard()

    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        if is_login_rate_limited(email):
            flash("Too many failed login attempts. Please wait a few minutes and try again.", "danger")
            return render_template("auth/login.html", form=form), 429

        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(form.password.data):
            record_login_failure(email)
            flash("Invalid email or password. Please try again.", "danger")
            return render_template("auth/login.html", form=form), 401
        if not user.is_active:
            flash("Your account has been deactivated. Please contact the hospital admin.", "warning")
            return render_template("auth/login.html", form=form), 403

        clear_login_failures(email)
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


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if current_user.is_authenticated:
        return redirect_to_dashboard()

    form = ForgotPasswordForm()
    demo_reset_link = None
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email, is_active=True).first()
        if user:
            token = generate_reset_token(user.email)
            reset_url = url_for("auth.reset_password", token=token, _external=True)
            log_audit("PASSWORD_RESET_REQUESTED", "User", user.id, "Generated timed recovery token")
            db.session.commit()
            if current_app.config.get("DEBUG") or current_app.config.get("TESTING"):
                demo_reset_link = reset_url
        flash(
            "If an active account matches that email, a secure password recovery link has been generated (valid for 30 minutes).",
            "info",
        )
    return render_template("auth/forgot_password.html", form=form, demo_reset_link=demo_reset_link)


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token: str):
    if current_user.is_authenticated:
        return redirect_to_dashboard()

    email = verify_reset_token(token)
    if not email:
        flash("That password recovery link is invalid or has expired. Please request a new one.", "danger")
        return redirect(url_for("auth.forgot_password"))

    user = User.query.filter_by(email=email, is_active=True).first()
    if not user:
        flash("Account not found or inactive.", "danger")
        return redirect(url_for("auth.login"))

    form = ResetPasswordForm()
    if form.validate_on_submit():
        user.set_password(form.new_password.data)
        clear_login_failures(user.email)
        create_notification(
            user.id,
            "Password Reset Successful",
            "Your CarePulse account password was reset using a recovery link.",
            category="security",
            link_url="/profile",
        )
        log_audit("PASSWORD_RESET_COMPLETED", "User", user.id, "User reset password via token")
        db.session.commit()
        flash("Your password has been reset successfully. You can now sign in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/reset_password.html", form=form)
