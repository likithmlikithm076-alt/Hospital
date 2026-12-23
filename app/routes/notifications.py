from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Notification

notifications_bp = Blueprint("notifications", __name__, url_prefix="/notifications")


@notifications_bp.route("/")
@login_required
def index():
    page = request.args.get("page", 1, type=int)
    pagination = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .paginate(page=page, per_page=20, error_out=False)
    )
    return render_template("notifications/index.html", pagination=pagination)


@notifications_bp.route("/<int:note_id>/read", methods=["POST"])
@login_required
def mark_read(note_id: int):
    note = Notification.query.filter_by(id=note_id, user_id=current_user.id).first_or_404()
    note.is_read = True
    db.session.commit()
    next_url = request.form.get("next") or request.referrer
    if next_url and next_url.startswith("/"):
        return redirect(next_url)
    return redirect(url_for("notifications.index"))


@notifications_bp.route("/read-all", methods=["POST"])
@login_required
def mark_all_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    flash("All notifications marked as read.", "info")
    next_url = request.referrer
    if next_url and next_url.startswith("http"):
        return redirect(next_url)
    return redirect(url_for("notifications.index"))


@notifications_bp.route("/api/unread")
@login_required
def api_unread():
    count = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
    items = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(6)
        .all()
    )
    return jsonify(
        {
            "unread_count": count,
            "items": [
                {
                    "id": n.id,
                    "title": n.title,
                    "message": n.message,
                    "is_read": n.is_read,
                    "link_url": n.link_url,
                    "created_at": n.created_at.strftime("%d %b %H:%M"),
                }
                for n in items
            ],
        }
    )
