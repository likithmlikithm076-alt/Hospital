from datetime import date, timedelta

from app.extensions import db
from app.models import Medicine, Notification, User


def create_notification(
    user_id: int,
    title: str,
    message: str,
    category: str = "general",
    link_url: str | None = None,
) -> Notification | None:
    """Create a notification row inside the active transaction."""
    if not user_id:
        return None
    note = Notification(
        user_id=user_id,
        title=title[:120],
        message=message[:350],
        category=category[:40],
        link_url=link_url[:255] if link_url else None,
        is_read=False,
    )
    db.session.add(note)
    return note


def notify_admins(title: str, message: str, category: str = "system", link_url: str | None = None) -> None:
    admins = User.query.filter_by(role="admin", is_active=True).all()
    for admin in admins:
        create_notification(admin.id, title, message, category=category, link_url=link_url)


def sync_inventory_alerts() -> int:
    """Create unread admin alerts for low-stock and expiring/expired medicines if none exist yet."""
    today = date.today()
    soon = today + timedelta(days=30)
    admins = User.query.filter_by(role="admin", is_active=True).all()
    if not admins:
        return 0

    created = 0
    flagged_meds = Medicine.query.filter(
        db.or_(
            Medicine.quantity <= Medicine.reorder_level,
            Medicine.expiry_date <= soon,
        )
    ).all()

    for med in flagged_meds:
        if med.expiry_date < today:
            title = f"Expired Medicine: {med.name}"
            msg = f"Batch {med.batch_number} expired on {med.expiry_date.strftime('%d %b %Y')}."
            category = "pharmacy_expiry"
        elif med.expiry_date <= soon:
            title = f"Expiring Soon: {med.name}"
            msg = f"Batch {med.batch_number} expires on {med.expiry_date.strftime('%d %b %Y')}."
            category = "pharmacy_expiry"
        else:
            title = f"Low Stock: {med.name}"
            msg = f"Only {med.quantity} unit(s) left (reorder level: {med.reorder_level})."
            category = "pharmacy_stock"

        for admin in admins:
            exists = Notification.query.filter_by(
                user_id=admin.id, title=title, is_read=False
            ).first()
            if not exists:
                create_notification(
                    admin.id, title, msg, category=category, link_url="/pharmacy/"
                )
                created += 1
    if created:
        db.session.commit()
    return created
