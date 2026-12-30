import os

import click
from flask import Flask, render_template
from flask_wtf.csrf import CSRFError
from werkzeug.middleware.proxy_fix import ProxyFix

from app.extensions import csrf, db, login_manager, migrate
from app.utils import format_currency, status_badge_class
from config import config_map


def create_app(config_name: str | None = None) -> Flask:
    env_name = config_name or os.environ.get("FLASK_ENV", "development")
    cfg_class = config_map.get(env_name, config_map["default"])

    app = Flask(__name__)
    app.config.from_object(cfg_class)

    # Respect X-Forwarded-* headers behind Render / reverse proxies (HTTPS, cookies, CSRF)
    if not app.config.get("TESTING"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    # Ensure models are registered with SQLAlchemy metadata
    with app.app_context():
        from app import models  # noqa: F401

        # Optional safe auto-bootstrap for fresh cloud deployments (e.g., Render Free Tier)
        # Set AUTO_INIT_DB=true in environment variables to migrate, create tables & seed demo users.
        if (
            not app.config.get("TESTING")
            and os.environ.get("AUTO_INIT_DB", "false").lower() == "true"
        ):
            try:
                # 1. Apply any pending Alembic migrations (adds new columns to existing tables)
                try:
                    from flask_migrate import upgrade as db_upgrade

                    db_upgrade()
                except Exception as mig_exc:
                    db.session.rollback()
                    app.logger.warning("AUTO_INIT_DB migration step skipped/failed: %s", mig_exc)

                # 2. Ensure all tables exist
                db.create_all()

                # 3. Ensure admin account exists and seed demo data safely
                from app.models import User

                admin_email = os.environ.get("ADMIN_EMAIL", "admin@carepulse.example.com").strip().lower()
                admin_password = os.environ.get("ADMIN_PASSWORD", "Admin@12345")
                admin_user = User.query.filter_by(email=admin_email).first()
                if not admin_user:
                    admin_user = User(
                        full_name="Arjun Deshmukh",
                        email=admin_email,
                        role="admin",
                        phone="+91 80 4100 1001",
                        is_active=True,
                    )
                    admin_user.set_password(admin_password)
                    db.session.add(admin_user)
                    db.session.commit()
                    app.logger.info("AUTO_INIT_DB created admin account: %s", admin_email)
                elif os.environ.get("RESET_ADMIN_PASSWORD", "false").lower() == "true":
                    admin_user.set_password(admin_password)
                    admin_user.is_active = True
                    db.session.commit()
                    app.logger.info("AUTO_INIT_DB reset admin password for: %s", admin_email)

                from app.seed import seed_demo_data

                try:
                    seed_demo_data()
                except Exception as seed_exc:
                    db.session.rollback()
                    app.logger.warning("AUTO_INIT_DB demo seed skipped/failed: %s", seed_exc)
            except Exception as exc:
                db.session.rollback()
                app.logger.error("AUTO_INIT_DB failed: %s", exc)

    # Register Jinja globals & filters
    app.jinja_env.filters["currency"] = format_currency
    app.jinja_env.filters["status_badge"] = status_badge_class

    @app.context_processor
    def inject_hospital_meta():
        from datetime import date
        from flask_login import current_user

        unread_notifications = 0
        recent_notifications = []
        if current_user and current_user.is_authenticated:
            try:
                from app.models import Notification

                unread_notifications = Notification.query.filter_by(
                    user_id=current_user.id, is_read=False
                ).count()
                recent_notifications = (
                    Notification.query.filter_by(user_id=current_user.id)
                    .order_by(Notification.created_at.desc())
                    .limit(5)
                    .all()
                )
            except Exception:
                unread_notifications = 0
                recent_notifications = []

        return {
            "hospital_name": app.config["HOSPITAL_NAME"],
            "hospital_tagline": app.config["HOSPITAL_TAGLINE"],
            "hospital_address": app.config["HOSPITAL_ADDRESS"],
            "hospital_phone": app.config["HOSPITAL_PHONE"],
            "hospital_email": app.config["HOSPITAL_EMAIL"],
            "hospital_currency": app.config["HOSPITAL_CURRENCY"],
            "current_year": date.today().year,
            "unread_notifications": unread_notifications,
            "recent_notifications": recent_notifications,
        }

    # Security response headers
    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    # Register blueprints
    from app.routes.admin import admin_bp
    from app.routes.appointments import appointments_bp
    from app.routes.auth import auth_bp
    from app.routes.beds import beds_bp
    from app.routes.billing import billing_bp
    from app.routes.doctor import doctor_bp
    from app.routes.lab import lab_bp
    from app.routes.main import main_bp
    from app.routes.notifications import notifications_bp
    from app.routes.patient import patient_bp
    from app.routes.pharmacy import pharmacy_bp
    from app.routes.prescriptions import prescriptions_bp
    from app.routes.reports import reports_bp
    from app.routes.staff import staff_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(doctor_bp)
    app.register_blueprint(patient_bp)
    app.register_blueprint(appointments_bp)
    app.register_blueprint(prescriptions_bp)
    app.register_blueprint(billing_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(beds_bp)
    app.register_blueprint(lab_bp)
    app.register_blueprint(pharmacy_bp)
    app.register_blueprint(staff_bp)
    app.register_blueprint(notifications_bp)

    # Error handlers
    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(error):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        return render_template("errors/csrf.html", reason=error.description), 400

    # CLI commands
    @app.cli.command("seed-db")
    def seed_db_command():
        """Populate fictional demo departments, doctors, patients, appointments, and bills."""
        from app.seed import seed_demo_data

        summary = seed_demo_data()
        click.echo(f"Demo data ready: {summary}")

    @app.cli.command("init-db")
    def init_db_command():
        """Create all tables directly (handy for quick first-time local setups)."""
        db.create_all()
        click.echo("Database tables created.")

    @app.cli.command("create-admin")
    @click.option("--name", prompt="Admin full name")
    @click.option("--email", prompt="Admin email")
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    def create_admin_command(name: str, email: str, password: str):
        """Create an administrator account securely from the CLI."""
        from app.models import User

        normalized = email.strip().lower()
        if User.query.filter_by(email=normalized).first():
            click.echo("A user with that email already exists.")
            return
        user = User(full_name=name.strip(), email=normalized, role="admin", is_active=True)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        click.echo(f"Admin user {normalized} created successfully.")

    return app
