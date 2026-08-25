from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .deps import get_current_user
from .models import Notification, PushSubscription, User
from .notification_service import notification_to_dict
from .schemas import (
    MessageResponse,
    NotificationConfigOut,
    NotificationListOut,
    NotificationOut,
    PushSubscriptionCreate,
    PushSubscriptionDelete,
)

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("/config", response_model=NotificationConfigOut)
def notification_config(_: User = Depends(get_current_user)):
    return {
        "push_enabled": settings.web_push_enabled,
        "vapid_public_key": settings.vapid_public_key if settings.web_push_enabled else None,
        "arrival_radius_m": settings.driver_arrival_radius_m,
    }


@router.get("", response_model=NotificationListOut)
def list_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    items = db.scalars(query.order_by(Notification.created_at.desc()).limit(limit)).all()
    unread_count = db.scalar(
        select(func.count()).select_from(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    ) or 0
    return {"items": [notification_to_dict(item) for item in items], "unread_count": unread_count}


@router.put("/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(Notification, notification_id)
    if item is None or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Notificación no encontrada")
    if item.read_at is None:
        item.read_at = datetime.utcnow()
        db.commit()
        db.refresh(item)
    return notification_to_dict(item)


@router.post("/read-all", response_model=MessageResponse)
def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))).all()
    now = datetime.utcnow()
    for item in items:
        item.read_at = now
    db.commit()
    return {"message": f"{len(items)} notificaciones marcadas como leídas"}


@router.post("/push-subscription", response_model=MessageResponse)
def save_push_subscription(
    payload: PushSubscriptionCreate,
    user_agent: str | None = Header(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == payload.endpoint))
    if existing is None:
        existing = PushSubscription(user_id=user.id, endpoint=payload.endpoint, p256dh=payload.p256dh, auth=payload.auth)
        db.add(existing)
    existing.user_id = user.id
    existing.p256dh = payload.p256dh
    existing.auth = payload.auth
    existing.expiration_time = payload.expiration_time
    existing.user_agent = (user_agent or "")[:255] or None
    existing.updated_at = datetime.utcnow()
    db.commit()
    return {"message": "Suscripción push guardada"}


@router.delete("/push-subscription", response_model=MessageResponse)
def delete_push_subscription(
    payload: PushSubscriptionDelete,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == payload.endpoint, PushSubscription.user_id == user.id))
    if item:
        db.delete(item)
        db.commit()
    return {"message": "Suscripción push eliminada"}
