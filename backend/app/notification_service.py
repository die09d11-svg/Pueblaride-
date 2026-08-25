from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime

from sqlalchemy import select

from .config import settings
from .db import SessionLocal
from .models import Notification, PushSubscription
from .realtime import manager

logger = logging.getLogger("puebla_ride.notifications")


def notification_to_dict(item: Notification) -> dict:
    data = None
    if item.data_json:
        try:
            data = json.loads(item.data_json)
        except json.JSONDecodeError:
            data = None
    return {
        "id": item.id,
        "user_id": item.user_id,
        "ride_id": item.ride_id,
        "notification_type": item.notification_type,
        "title": item.title,
        "body": item.body,
        "data": data,
        "read_at": item.read_at.isoformat() if item.read_at else None,
        "created_at": item.created_at.isoformat(),
    }


def _send_web_push(user_id: int, payload: dict) -> None:
    if not settings.web_push_enabled:
        return
    try:
        from pywebpush import WebPushException, webpush
    except ImportError:
        logger.warning("WEB Push configurado pero pywebpush no está instalado")
        return

    db = SessionLocal()
    try:
        subscriptions = db.scalars(select(PushSubscription).where(PushSubscription.user_id == user_id)).all()
        stale_ids: list[int] = []
        for sub in subscriptions:
            subscription_info = {
                "endpoint": sub.endpoint,
                "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
            }
            try:
                webpush(
                    subscription_info=subscription_info,
                    data=json.dumps(payload, ensure_ascii=False),
                    vapid_private_key=settings.vapid_private_key,
                    vapid_claims={"sub": settings.vapid_subject},
                    ttl=120,
                )
            except WebPushException as exc:
                status_code = getattr(getattr(exc, "response", None), "status_code", None)
                if status_code in {404, 410}:
                    stale_ids.append(sub.id)
                else:
                    logger.warning("No se pudo enviar push a usuario %s: %s", user_id, exc)
            except Exception:
                logger.exception("Fallo inesperado enviando Web Push a usuario %s", user_id)
        if stale_ids:
            for sub in db.scalars(select(PushSubscription).where(PushSubscription.id.in_(stale_ids))).all():
                db.delete(sub)
            db.commit()
    finally:
        db.close()


async def notify_user(
    user_id: int,
    title: str,
    body: str,
    notification_type: str,
    *,
    ride_id: int | None = None,
    data: dict | None = None,
) -> None:
    """Persiste, entrega por WebSocket y, si está configurado, por Web Push."""
    db = SessionLocal()
    try:
        item = Notification(
            user_id=user_id,
            ride_id=ride_id,
            notification_type=notification_type,
            title=title[:140],
            body=body[:500],
            data_json=json.dumps(data, ensure_ascii=False) if data else None,
        )
        db.add(item)
        db.commit()
        db.refresh(item)
        payload = {"type": "notification", "notification": notification_to_dict(item)}
    except Exception:
        db.rollback()
        logger.exception("No se pudo persistir notificación para usuario %s", user_id)
        return
    finally:
        db.close()

    await manager.send_user(user_id, payload)
    if settings.web_push_enabled:
        await asyncio.to_thread(_send_web_push, user_id, payload)


async def notify_admins(title: str, body: str, notification_type: str, *, ride_id: int | None = None, data: dict | None = None):
    from .models import User, UserRole

    db = SessionLocal()
    try:
        admin_ids = db.scalars(select(User.id).where(User.role == UserRole.ADMIN)).all()
    finally:
        db.close()
    for admin_id in admin_ids:
        await notify_user(admin_id, title, body, notification_type, ride_id=ride_id, data=data)
