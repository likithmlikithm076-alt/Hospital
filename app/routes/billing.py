from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from flask import Blueprint, Response, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.forms import InvoiceForm, PaymentForm
from app.models import Appointment, Invoice, InvoiceItem, Patient, Payment, User, quantize_money
from app.security import log_audit, roles_required
from app.services.notifications import create_notification
from app.services.pdf import build_invoice_pdf
from app.utils import generate_invoice_number

billing_bp = Blueprint("billing", __name__, url_prefix="/billing")


def _can_view_invoice(inv: Invoice) -> bool:
    if current_user.is_admin:
        return True
    if current_user.is_patient and current_user.patient_profile:
        return inv.patient_id == current_user.patient_profile.id
    if current_user.is_doctor and current_user.doctor_profile and inv.appointment:
        return inv.appointment.doctor_id == current_user.doctor_profile.id
    return False


def _extract_invoice_lines() -> list[dict]:
    descs = request.form.getlist("item_description[]")
    qtys = request.form.getlist("item_quantity[]")
    prices = request.form.getlist("item_unit_price[]")

    lines = []
    for idx, desc in enumerate(descs):
        text = (desc or "").strip()
        if not text:
            continue
        try:
            qty = max(1, int(qtys[idx])) if idx < len(qtys) else 1
            price = quantize_money(prices[idx]) if idx < len(prices) else Decimal("0.00")
        except (ValueError, InvalidOperation):
            continue
        if price < Decimal("0.00"):
            continue
        lines.append(
            {
                "description": text[:200],
                "quantity": qty,
                "unit_price": price,
                "line_total": quantize_money(Decimal(qty) * price),
            }
        )
    return lines


@billing_bp.route("/")
@login_required
def list_invoices():
    status = (request.args.get("status") or "").strip().lower()
    q = (request.args.get("q") or "").strip()
    page = request.args.get("page", 1, type=int)

    query = Invoice.query
    if current_user.is_patient:
        query = query.filter(Invoice.patient_id == current_user.patient_profile.id)
    elif current_user.is_doctor:
        query = query.join(Appointment, Invoice.appointment_id == Appointment.id).filter(
            Appointment.doctor_id == current_user.doctor_profile.id
        )

    if status in ("unpaid", "partial", "paid", "void"):
        query = query.filter(Invoice.status == status)
    if q:
        like_term = f"%{q}%"
        query = query.join(Patient, Invoice.patient_id == Patient.id).join(
            User, Patient.user_id == User.id
        ).filter(
            db.or_(
                Invoice.invoice_number.ilike(like_term),
                User.full_name.ilike(like_term),
                Patient.patient_code.ilike(like_term),
            )
        )

    all_matching = query.all()
    summary = {
        "billed": sum((i.total_amount for i in all_matching if i.status != "void"), Decimal("0.00")),
        "collected": sum((i.amount_paid for i in all_matching if i.status != "void"), Decimal("0.00")),
        "outstanding": sum((i.balance_due for i in all_matching if i.status != "void"), Decimal("0.00")),
    }

    pagination = query.order_by(Invoice.issue_date.desc(), Invoice.id.desc()).paginate(
        page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False
    )
    return render_template(
        "billing/list.html",
        pagination=pagination,
        selected_status=status,
        search_query=q,
        summary=summary,
    )


@billing_bp.route("/create", methods=["GET", "POST"])
@billing_bp.route("/create/appointment/<int:appointment_id>", methods=["GET", "POST"])
@roles_required("admin")
def create(appointment_id: int | None = None):
    linked_appt = db.get_or_404(Appointment, appointment_id) if appointment_id else None
    if linked_appt and linked_appt.invoice:
        flash("An invoice already exists for this appointment.", "info")
        return redirect(url_for("billing.detail", invoice_id=linked_appt.invoice.id))

    form = InvoiceForm()
    patients = Patient.query.join(User).order_by(User.full_name.asc()).all()
    form.patient_id.choices = [(p.id, f"{p.user.full_name} ({p.patient_code})") for p in patients]

    unbilled_appts = (
        Appointment.query.outerjoin(Invoice, Invoice.appointment_id == Appointment.id)
        .filter(Invoice.id.is_(None), Appointment.status != "cancelled")
        .order_by(Appointment.appointment_date.desc())
        .all()
    )
    form.appointment_id.choices = [(0, "— None (Standalone Invoice) —")] + [
        (
            a.id,
            f"{a.appointment_code} — {a.patient.user.full_name} with {a.doctor.display_name}",
        )
        for a in unbilled_appts
    ]

    prefill_lines = []
    if request.method == "GET":
        form.due_date.data = date.today() + timedelta(days=15)
        form.tax_rate.data = current_app.config.get("DEFAULT_TAX_RATE", Decimal("5.00"))
        if linked_appt:
            form.patient_id.data = linked_appt.patient_id
            form.appointment_id.data = linked_appt.id
            prefill_lines.append(
                {
                    "description": f"{linked_appt.department.name} Consultation ({linked_appt.doctor.display_name})",
                    "quantity": 1,
                    "unit_price": f"{linked_appt.doctor.consultation_fee:.2f}",
                }
            )

    if form.validate_on_submit():
        lines = _extract_invoice_lines()
        if not lines:
            flash("Add at least one valid billable line item.", "danger")
            return render_template("billing/create.html", form=form, prefill_lines=prefill_lines)

        appt_id = form.appointment_id.data or 0
        if appt_id:
            chosen_appt = db.session.get(Appointment, appt_id)
            if not chosen_appt or chosen_appt.invoice:
                flash("Selected appointment is invalid or already billed.", "warning")
                return render_template("billing/create.html", form=form, prefill_lines=prefill_lines)
        else:
            chosen_appt = None

        inv = Invoice(
            invoice_number=generate_invoice_number(),
            appointment_id=chosen_appt.id if chosen_appt else None,
            patient_id=chosen_appt.patient_id if chosen_appt else form.patient_id.data,
            created_by_id=current_user.id,
            issue_date=date.today(),
            due_date=form.due_date.data,
            discount=form.discount.data or Decimal("0.00"),
            tax_rate=form.tax_rate.data or Decimal("0.00"),
            notes=(form.notes.data or "").strip() or None,
        )
        db.session.add(inv)
        db.session.flush()

        for line in lines:
            db.session.add(InvoiceItem(invoice_id=inv.id, **line))
        db.session.flush()
        inv.recalculate_totals()
        create_notification(
            inv.patient.user_id,
            f"New Invoice {inv.invoice_number}",
            f"An invoice for {inv.total_amount:.2f} has been generated.",
            category="billing",
            link_url=f"/billing/{inv.id}",
        )
        log_audit("INVOICE_CREATED", "Invoice", inv.id, f"{inv.invoice_number} total {inv.total_amount}")
        db.session.commit()
        flash(f"Invoice {inv.invoice_number} created.", "success")
        return redirect(url_for("billing.detail", invoice_id=inv.id))

    return render_template("billing/create.html", form=form, prefill_lines=prefill_lines)


@billing_bp.route("/<int:invoice_id>")
@login_required
def detail(invoice_id: int):
    inv = db.get_or_404(Invoice, invoice_id)
    if not _can_view_invoice(inv):
        abort(403)
    payment_form = PaymentForm(amount=inv.balance_due)
    return render_template("billing/detail.html", inv=inv, payment_form=payment_form)


@billing_bp.route("/<int:invoice_id>/pdf")
@login_required
def download_pdf(invoice_id: int):
    inv = db.get_or_404(Invoice, invoice_id)
    if not _can_view_invoice(inv):
        abort(403)
    pdf_bytes = build_invoice_pdf(inv, current_app.config)
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{inv.invoice_number}.pdf"'},
    )


@billing_bp.route("/<int:invoice_id>/pay", methods=["POST"])
@roles_required("admin")
def record_payment(invoice_id: int):
    inv = db.get_or_404(Invoice, invoice_id)
    if inv.status == "void":
        flash("Cannot record payment on a voided invoice.", "warning")
        return redirect(url_for("billing.detail", invoice_id=inv.id))
    if inv.balance_due <= Decimal("0.00"):
        flash("This invoice is already paid in full.", "info")
        return redirect(url_for("billing.detail", invoice_id=inv.id))

    form = PaymentForm()
    if form.validate_on_submit():
        pay_amount = quantize_money(form.amount.data)
        if pay_amount > inv.balance_due:
            flash(
                f"Payment amount cannot exceed the remaining balance ({inv.balance_due:.2f}).",
                "danger",
            )
            return redirect(url_for("billing.detail", invoice_id=inv.id))

        payment = Payment(
            invoice_id=inv.id,
            amount=pay_amount,
            payment_method=form.payment_method.data,
            reference_number=(form.reference_number.data or "").strip() or None,
            recorded_by_id=current_user.id,
            notes=(form.notes.data or "").strip() or None,
        )
        db.session.add(payment)
        db.session.flush()
        inv.recalculate_totals()
        create_notification(
            inv.patient.user_id,
            f"Payment Received ({inv.invoice_number})",
            f"Payment of {pay_amount:.2f} via {payment.payment_method} recorded. Balance: {inv.balance_due:.2f}.",
            category="payment",
            link_url=f"/billing/{inv.id}",
        )
        log_audit(
            "PAYMENT_RECORDED",
            "Invoice",
            inv.id,
            f"{inv.invoice_number} paid {pay_amount} via {payment.payment_method}",
        )
        db.session.commit()
        flash(f"Payment of {pay_amount:.2f} recorded via {payment.payment_method}.", "success")
    else:
        flash("Please enter a valid payment amount and method.", "danger")

    return redirect(url_for("billing.detail", invoice_id=inv.id))


@billing_bp.route("/<int:invoice_id>/void", methods=["POST"])
@roles_required("admin")
def void_invoice(invoice_id: int):
    inv = db.get_or_404(Invoice, invoice_id)
    if inv.amount_paid > Decimal("0.00"):
        flash("Cannot void an invoice that already has recorded payments.", "warning")
        return redirect(url_for("billing.detail", invoice_id=inv.id))
    inv.status = "void"
    log_audit("INVOICE_VOIDED", "Invoice", inv.id, f"Voided {inv.invoice_number}")
    db.session.commit()
    flash(f"Invoice {inv.invoice_number} has been voided.", "info")
    return redirect(url_for("billing.detail", invoice_id=inv.id))
