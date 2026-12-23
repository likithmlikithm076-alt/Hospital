from datetime import date, timedelta

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.extensions import db
from app.forms import MedicineForm, StockTransactionForm
from app.models import InventoryTransaction, Medicine
from app.security import log_audit, roles_required
from app.services.notifications import sync_inventory_alerts
from app.utils import generate_medicine_code

pharmacy_bp = Blueprint("pharmacy", __name__, url_prefix="/pharmacy")


@pharmacy_bp.route("/")
@roles_required("admin")
def index():
    q = (request.args.get("q") or "").strip()
    filter_mode = (request.args.get("filter") or "").strip().lower()
    today = date.today()
    soon = today + timedelta(days=30)

    query = Medicine.query
    if q:
        like_term = f"%{q}%"
        query = query.filter(
            db.or_(
                Medicine.name.ilike(like_term),
                Medicine.medicine_code.ilike(like_term),
                Medicine.category.ilike(like_term),
                Medicine.manufacturer.ilike(like_term),
                Medicine.batch_number.ilike(like_term),
            )
        )
    if filter_mode == "low_stock":
        query = query.filter(Medicine.quantity <= Medicine.reorder_level)
    elif filter_mode == "expiring":
        query = query.filter(Medicine.expiry_date <= soon)
    elif filter_mode == "expired":
        query = query.filter(Medicine.expiry_date < today)

    medicines = query.order_by(Medicine.name.asc()).all()
    recent_txns = (
        InventoryTransaction.query.order_by(InventoryTransaction.created_at.desc())
        .limit(15)
        .all()
    )

    stats = {
        "total_items": Medicine.query.count(),
        "low_stock": Medicine.query.filter(Medicine.quantity <= Medicine.reorder_level).count(),
        "expiring_soon": Medicine.query.filter(
            Medicine.expiry_date >= today, Medicine.expiry_date <= soon
        ).count(),
        "expired": Medicine.query.filter(Medicine.expiry_date < today).count(),
    }
    return render_template(
        "pharmacy/index.html",
        medicines=medicines,
        recent_txns=recent_txns,
        stats=stats,
        search_query=q,
        selected_filter=filter_mode,
        stock_form=StockTransactionForm(),
    )


@pharmacy_bp.route("/new", methods=["GET", "POST"])
@roles_required("admin")
def create():
    form = MedicineForm()
    if form.validate_on_submit():
        med = Medicine(
            medicine_code=generate_medicine_code(),
            name=form.name.data.strip(),
            category=form.category.data.strip(),
            manufacturer=form.manufacturer.data.strip(),
            batch_number=form.batch_number.data.strip().upper(),
            quantity=form.quantity.data,
            reorder_level=form.reorder_level.data,
            unit_price=form.unit_price.data,
            manufacturing_date=form.manufacturing_date.data,
            expiry_date=form.expiry_date.data,
        )
        db.session.add(med)
        db.session.flush()
        if med.quantity > 0:
            db.session.add(
                InventoryTransaction(
                    medicine_id=med.id,
                    transaction_type="in",
                    quantity=med.quantity,
                    unit_price=med.unit_price,
                    reason="Initial stock entry",
                    performed_by_id=current_user.id,
                )
            )
        log_audit("MEDICINE_CREATED", "Medicine", med.id, f"{med.medicine_code}: {med.name}")
        db.session.commit()
        sync_inventory_alerts()
        flash(f"Medicine '{med.name}' ({med.medicine_code}) added.", "success")
        return redirect(url_for("pharmacy.index"))
    return render_template("pharmacy/form.html", form=form, is_edit=False)


@pharmacy_bp.route("/<int:medicine_id>/edit", methods=["GET", "POST"])
@roles_required("admin")
def edit(medicine_id: int):
    med = db.get_or_404(Medicine, medicine_id)
    form = MedicineForm(obj=med)
    if form.validate_on_submit():
        med.name = form.name.data.strip()
        med.category = form.category.data.strip()
        med.manufacturer = form.manufacturer.data.strip()
        med.batch_number = form.batch_number.data.strip().upper()
        med.reorder_level = form.reorder_level.data
        med.unit_price = form.unit_price.data
        med.manufacturing_date = form.manufacturing_date.data
        med.expiry_date = form.expiry_date.data
        log_audit("MEDICINE_UPDATED", "Medicine", med.id, f"{med.medicine_code}")
        db.session.commit()
        sync_inventory_alerts()
        flash(f"Medicine '{med.name}' updated.", "success")
        return redirect(url_for("pharmacy.index"))
    return render_template("pharmacy/form.html", form=form, is_edit=True, med=med)


@pharmacy_bp.route("/<int:medicine_id>/stock", methods=["POST"])
@roles_required("admin")
def update_stock(medicine_id: int):
    med = db.get_or_404(Medicine, medicine_id)
    form = StockTransactionForm()
    if not form.validate_on_submit():
        flash("Enter a valid transaction type, quantity, and reason.", "danger")
        return redirect(url_for("pharmacy.index"))

    tx_type = form.transaction_type.data
    qty = int(form.quantity.data)
    if tx_type == "in":
        if qty <= 0:
            flash("Stock-in quantity must be positive.", "danger")
            return redirect(url_for("pharmacy.index"))
        med.quantity += qty
    elif tx_type == "out":
        if qty <= 0:
            flash("Stock-out quantity must be positive.", "danger")
            return redirect(url_for("pharmacy.index"))
        if med.quantity - qty < 0:
            flash(
                f"Cannot dispense {qty} unit(s) of {med.name}. Only {med.quantity} in stock.",
                "danger",
            )
            return redirect(url_for("pharmacy.index"))
        med.quantity -= qty
    else:  # adjustment
        if qty < 0:
            flash("Stock quantity cannot be negative.", "danger")
            return redirect(url_for("pharmacy.index"))
        med.quantity = qty

    db.session.add(
        InventoryTransaction(
            medicine_id=med.id,
            transaction_type=tx_type,
            quantity=qty,
            unit_price=med.unit_price,
            reason=form.reason.data.strip(),
            performed_by_id=current_user.id,
        )
    )
    log_audit("STOCK_UPDATED", "Medicine", med.id, f"{med.medicine_code} {tx_type} {qty}")
    db.session.commit()
    sync_inventory_alerts()
    flash(f"Stock updated for {med.name}. Current quantity: {med.quantity}.", "success")
    return redirect(url_for("pharmacy.index"))
