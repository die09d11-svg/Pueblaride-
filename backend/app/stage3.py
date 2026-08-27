from __future__ import annotations

from datetime import datetime
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from .config import settings
from .db import get_db
from .deps import get_current_user, require_role
from .geocoding import reverse_geocode, search_addresses
from .models import (
    ChatMessage,
    DocumentStatus,
    DriverDocument,
    DriverProfile,
    EmergencyContact,
    EmergencyEvent,
    EmergencyStatus,
    PaymentMethod,
    PaymentRecord,
    PaymentStatus,
    Rating,
    Ride,
    RideEvent,
    RideStatus,
    User,
    UserRole,
)
from .realtime import manager
from .notification_service import notify_admins, notify_user
from .schemas import (
    ChatMessageCreate,
    ChatMessageOut,
    DocumentReview,
    DriverDocumentOut,
    EmergencyContactCreate,
    EmergencyContactOut,
    EmergencyEventOut,
    EmergencyUpdate,
    GeocodeOut,
    MessageResponse,
    PaymentConfigOut,
    PaymentRecordOut,
    RatingCreate,
    RatingOut,
    RideOut,
    ShareRideOut,
)
from .presenters import ride_to_dict


router = APIRouter(prefix="/api")
ALLOWED_DOCUMENT_TYPES = {"INE", "LICENSE", "VEHICLE_CARD", "INSURANCE", "PHOTO"}
ALLOWED_CONTENT_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/webp"}


def _ride_options():
    return (
        joinedload(Ride.client).joinedload(User.location),
        joinedload(Ride.driver).joinedload(User.location),
        joinedload(Ride.driver).joinedload(User.driver_profile),
    )


def _ride_for_participant(db: Session, ride_id: int, user: User) -> Ride:
    ride = db.scalar(select(Ride).where(Ride.id == ride_id).options(*_ride_options()))
    if ride is None:
        raise HTTPException(status_code=404, detail="Viaje no encontrado")
    if user.role == UserRole.ADMIN:
        return ride
    if user.id not in {ride.client_id, ride.driver_id}:
        raise HTTPException(status_code=403, detail="No perteneces a este viaje")
    return ride


def _message_dict(db: Session, message: ChatMessage) -> dict:
    sender = db.get(User, message.sender_id)
    return {
        "id": message.id,
        "ride_id": message.ride_id,
        "sender_id": message.sender_id,
        "sender_name": sender.name if sender else "Usuario",
        "body": message.body,
        "created_at": message.created_at,
    }


@router.get("/geocode/search", response_model=list[GeocodeOut])
def geocode_search(
    q: str = Query(min_length=3, max_length=160),
    _: User = Depends(get_current_user),
):
    return [item.__dict__ for item in search_addresses(q)]


@router.get("/geocode/reverse", response_model=GeocodeOut | None)
def geocode_reverse(
    lat: float = Query(ge=-90, le=90),
    lng: float = Query(ge=-180, le=180),
    _: User = Depends(get_current_user),
):
    item = reverse_geocode(lat, lng)
    return item.__dict__ if item else None


@router.get("/payments/config", response_model=PaymentConfigOut)
def payment_config(_: User = Depends(get_current_user)):
    return {
        "cash_enabled": True,
        "transfer_enabled": True,
        "card_enabled": settings.card_payments_enabled,
        "mode": settings.payments_mode,
        "commission_rate": settings.platform_commission_rate,
    }


@router.get("/emergency-contacts", response_model=list[EmergencyContactOut])
def emergency_contacts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(EmergencyContact).where(EmergencyContact.user_id == user.id).order_by(EmergencyContact.created_at.desc())
    ).all()


@router.post("/emergency-contacts", response_model=EmergencyContactOut, status_code=201)
def add_emergency_contact(
    payload: EmergencyContactCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    count = db.scalar(select(func.count()).select_from(EmergencyContact).where(EmergencyContact.user_id == user.id)) or 0
    if count >= 5:
        raise HTTPException(status_code=409, detail="Máximo 5 contactos de emergencia")
    contact = EmergencyContact(user_id=user.id, **payload.model_dump())
    db.add(contact)
    try:
        db.commit()
        db.refresh(contact)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Ese teléfono ya está registrado como contacto")
    return contact


@router.delete("/emergency-contacts/{contact_id}", response_model=MessageResponse)
def delete_emergency_contact(
    contact_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    contact = db.get(EmergencyContact, contact_id)
    if contact is None or contact.user_id != user.id:
        raise HTTPException(status_code=404, detail="Contacto no encontrado")
    db.delete(contact)
    db.commit()
    return {"message": "Contacto eliminado"}


@router.post("/rides/{ride_id}/sos", response_model=EmergencyEventOut, status_code=201)
def create_sos(
    ride_id: int,
    background_tasks: BackgroundTasks,
    note: str | None = Query(default=None, max_length=255),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = _ride_for_participant(db, ride_id, user)
    if user.role == UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="El administrador no genera SOS")
    if ride.status not in {RideStatus.REQUESTED, RideStatus.ACCEPTED, RideStatus.DRIVER_ARRIVED, RideStatus.IN_PROGRESS}:
        raise HTTPException(status_code=409, detail="El SOS sólo está disponible durante un viaje activo")

    location = user.location
    event = EmergencyEvent(
        ride_id=ride.id,
        user_id=user.id,
        lat=location.lat if location else None,
        lng=location.lng if location else None,
        note=note,
    )
    db.add(event)
    db.add(RideEvent(ride_id=ride.id, actor_id=user.id, event_type="SOS", detail=note or "Alerta de seguridad"))
    db.commit()
    db.refresh(event)

    other_id = ride.driver_id if user.id == ride.client_id else ride.client_id
    if other_id:
        background_tasks.add_task(manager.send_user, other_id, {"type": "sos", "ride_id": ride.id, "event_id": event.id})
        background_tasks.add_task(notify_user, other_id, "Alerta SOS en tu viaje", f"{user.name} activó una alerta de seguridad.", "SOS", ride_id=ride.id, data={"event_id": event.id})
    background_tasks.add_task(notify_admins, "Alerta SOS activa", f"Alerta de seguridad en viaje #{ride.id}.", "SOS_ADMIN", ride_id=ride.id, data={"event_id": event.id})
    return event


@router.get("/admin/emergencies", response_model=list[EmergencyEventOut])
def admin_emergencies(_: User = Depends(require_role(UserRole.ADMIN)), db: Session = Depends(get_db)):
    return db.scalars(select(EmergencyEvent).order_by(EmergencyEvent.created_at.desc()).limit(100)).all()


@router.put("/admin/emergencies/{event_id}", response_model=EmergencyEventOut)
def update_emergency(
    event_id: int,
    payload: EmergencyUpdate,
    _: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    event = db.get(EmergencyEvent, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Alerta no encontrada")
    event.status = payload.status
    if payload.status == EmergencyStatus.RESOLVED:
        event.resolved_at = datetime.utcnow()
    db.commit()
    db.refresh(event)
    return event


@router.post("/rides/{ride_id}/rating", response_model=RatingOut, status_code=201)
def rate_ride(
    ride_id: int,
    payload: RatingCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = _ride_for_participant(db, ride_id, user)
    if user.role == UserRole.ADMIN or ride.status != RideStatus.COMPLETED:
        raise HTTPException(status_code=409, detail="Sólo los participantes pueden calificar un viaje completado")
    target_id = ride.driver_id if user.id == ride.client_id else ride.client_id
    if target_id is None:
        raise HTTPException(status_code=409, detail="El viaje no tiene contraparte para calificar")

    rating = Rating(ride_id=ride.id, author_id=user.id, target_id=target_id, score=payload.score, comment=payload.comment)
    db.add(rating)
    try:
        db.commit()
        db.refresh(rating)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Ya calificaste este viaje")

    target = db.get(User, target_id)
    if target and target.role == UserRole.DRIVER and target.driver_profile:
        average = db.scalar(select(func.avg(Rating.score)).where(Rating.target_id == target_id))
        target.driver_profile.rating = round(float(average or 5.0), 2)
        db.commit()
    return rating


@router.get("/rides/{ride_id}/messages", response_model=list[ChatMessageOut])
def ride_messages(ride_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _ride_for_participant(db, ride_id, user)
    messages = db.scalars(
        select(ChatMessage).where(ChatMessage.ride_id == ride_id).order_by(ChatMessage.created_at.asc()).limit(200)
    ).all()
    return [_message_dict(db, message) for message in messages]


@router.post("/rides/{ride_id}/messages", response_model=ChatMessageOut, status_code=201)
def send_message(
    ride_id: int,
    payload: ChatMessageCreate,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = _ride_for_participant(db, ride_id, user)
    if user.role == UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="El administrador no participa en el chat del viaje")
    if ride.status not in {RideStatus.ACCEPTED, RideStatus.DRIVER_ARRIVED, RideStatus.IN_PROGRESS}:
        raise HTTPException(status_code=409, detail="El chat está disponible una vez asignado el chofer")

    message = ChatMessage(ride_id=ride.id, sender_id=user.id, body=payload.body.strip())
    db.add(message)
    db.commit()
    db.refresh(message)
    result = _message_dict(db, message)
    other_id = ride.driver_id if user.id == ride.client_id else ride.client_id
    if other_id:
        background_tasks.add_task(manager.send_user, other_id, {"type": "chat", "ride_id": ride.id, "message_id": message.id})
        background_tasks.add_task(notify_user, other_id, f"Mensaje de {user.name}", payload.body.strip(), "CHAT_MESSAGE", ride_id=ride.id, data={"message_id": message.id})
    return result


@router.get("/driver/documents", response_model=list[DriverDocumentOut])
def driver_documents(user: User = Depends(require_role(UserRole.DRIVER)), db: Session = Depends(get_db)):
    return db.scalars(
        select(DriverDocument).where(DriverDocument.driver_id == user.id).order_by(DriverDocument.uploaded_at.desc())
    ).all()


@router.post("/driver/documents/{document_type}", response_model=DriverDocumentOut, status_code=201)
async def upload_driver_document(
    document_type: str,
    file: UploadFile = File(...),
    user: User = Depends(require_role(UserRole.DRIVER)),
    db: Session = Depends(get_db),
):
    doc_type = document_type.strip().upper()
    if doc_type not in ALLOWED_DOCUMENT_TYPES:
        raise HTTPException(status_code=422, detail=f"Tipo permitido: {', '.join(sorted(ALLOWED_DOCUMENT_TYPES))}")
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=415, detail="Sólo PDF, JPG, PNG o WEBP")

    content = await file.read(settings.max_document_mb * 1024 * 1024 + 1)
    if len(content) > settings.max_document_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"Archivo mayor a {settings.max_document_mb} MB")

    suffix = Path(file.filename or "documento").suffix.lower()
    if suffix not in {".pdf", ".jpg", ".jpeg", ".png", ".webp"}:
        suffix = ".bin"
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{user.id}_{doc_type.lower()}_{uuid4().hex}{suffix}"
    (upload_dir / stored_name).write_bytes(content)

    existing = db.scalar(
        select(DriverDocument).where(DriverDocument.driver_id == user.id, DriverDocument.document_type == doc_type)
    )
    if existing:
        old_path = upload_dir / existing.stored_name
        if old_path.exists() and old_path.name != stored_name:
            old_path.unlink(missing_ok=True)
        existing.original_name = file.filename or "documento"
        existing.stored_name = stored_name
        existing.content_type = file.content_type or "application/octet-stream"
        existing.status = DocumentStatus.PENDING
        existing.review_note = None
        existing.uploaded_at = datetime.utcnow()
        existing.reviewed_at = None
        document = existing
    else:
        document = DriverDocument(
            driver_id=user.id,
            document_type=doc_type,
            original_name=file.filename or "documento",
            stored_name=stored_name,
            content_type=file.content_type or "application/octet-stream",
        )
        db.add(document)
    if doc_type in {"INE", "LICENSE", "VEHICLE_CARD"}:
        profile = db.scalar(select(DriverProfile).where(DriverProfile.user_id == user.id))
        if profile:
            profile.is_verified = False
    db.commit()
    db.refresh(document)
    return document


@router.get("/admin/documents", response_model=list[DriverDocumentOut])
def admin_documents(_: User = Depends(require_role(UserRole.ADMIN)), db: Session = Depends(get_db)):
    return db.scalars(select(DriverDocument).order_by(DriverDocument.uploaded_at.desc()).limit(300)).all()


@router.get("/admin/documents/{document_id}/file")
def admin_document_file(
    document_id: int,
    _: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    document = db.get(DriverDocument, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado")
    path = Path(settings.upload_dir) / document.stored_name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Archivo no encontrado en almacenamiento")
    return FileResponse(path, media_type=document.content_type, filename=document.original_name)


@router.put("/admin/documents/{document_id}", response_model=DriverDocumentOut)
def review_driver_document(
    document_id: int,
    payload: DocumentReview,
    background_tasks: BackgroundTasks,
    _: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    document = db.get(DriverDocument, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado")
    if payload.status == DocumentStatus.PENDING:
        raise HTTPException(status_code=422, detail="La revisión debe verificar o rechazar")
    document.status = payload.status
    document.review_note = payload.review_note
    document.reviewed_at = datetime.utcnow()
    db.commit()
    db.refresh(document)

    required = {"INE", "LICENSE", "VEHICLE_CARD"}
    docs = db.scalars(select(DriverDocument).where(DriverDocument.driver_id == document.driver_id)).all()
    verified_types = {doc.document_type for doc in docs if doc.status == DocumentStatus.VERIFIED}
    profile = db.scalar(select(DriverProfile).where(DriverProfile.user_id == document.driver_id))
    if profile:
        profile.is_verified = required.issubset(verified_types)
        db.commit()
    status_label = "aprobado" if document.status == DocumentStatus.VERIFIED else "rechazado"
    background_tasks.add_task(
        notify_user, document.driver_id, "Documento revisado",
        f"Tu documento {document.document_type} fue {status_label}.",
        "DOCUMENT_REVIEWED", data={"document_id": document.id, "status": document.status.value},
    )
    if profile and profile.is_verified:
        background_tasks.add_task(
            notify_user, document.driver_id, "Expediente aprobado",
            "Tu expediente mínimo está verificado; ya puedes ponerte en línea.",
            "DRIVER_VERIFIED",
        )
    return document


@router.get("/rides/scheduled", response_model=list[RideOut])
def scheduled_rides(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == UserRole.ADMIN:
        condition = Ride.status == RideStatus.SCHEDULED
    elif user.role == UserRole.CLIENT:
        condition = (Ride.client_id == user.id) & (Ride.status == RideStatus.SCHEDULED)
    else:
        condition = (Ride.driver_id == user.id) & (Ride.status == RideStatus.SCHEDULED)
    rides = db.scalars(select(Ride).where(condition).order_by(Ride.scheduled_for.asc()).options(*_ride_options())).unique().all()
    return [ride_to_dict(ride) for ride in rides]


@router.post("/rides/{ride_id}/payment/confirm", response_model=PaymentRecordOut)
def confirm_manual_payment(
    ride_id: int,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = _ride_for_participant(db, ride_id, user)
    if ride.status != RideStatus.COMPLETED:
        raise HTTPException(status_code=409, detail="El viaje debe estar completado")
    if user.role not in {UserRole.DRIVER, UserRole.ADMIN}:
        raise HTTPException(status_code=403, detail="El chofer o administrador confirma el pago manual")
    if ride.payment_method == PaymentMethod.CARD and not settings.card_payments_enabled:
        raise HTTPException(status_code=409, detail="Pagos con tarjeta no configurados")

    amount = ride.final_fare if ride.final_fare is not None else ride.estimated_fare
    record = db.scalar(select(PaymentRecord).where(PaymentRecord.ride_id == ride.id))
    if record is None:
        record = PaymentRecord(ride_id=ride.id, method=ride.payment_method, amount_mxn=amount, provider="manual")
        db.add(record)
    record.status = PaymentStatus.PAID
    record.paid_at = datetime.utcnow()
    ride.payment_status = PaymentStatus.PAID
    db.commit()
    db.refresh(record)
    background_tasks.add_task(notify_user, ride.client_id, "Pago confirmado", f"El pago del viaje #{ride.id} quedó confirmado.", "PAYMENT_CONFIRMED", ride_id=ride.id)
    if ride.driver_id:
        background_tasks.add_task(notify_user, ride.driver_id, "Pago confirmado", f"El pago del viaje #{ride.id} quedó confirmado.", "PAYMENT_CONFIRMED", ride_id=ride.id)
    return record


@router.get("/public/rides/share/{token}", response_model=ShareRideOut)
def public_shared_ride(token: str, db: Session = Depends(get_db)):
    ride = db.scalar(select(Ride).where(Ride.share_token == token).options(*_ride_options()))
    if ride is None:
        raise HTTPException(status_code=404, detail="Enlace de viaje no encontrado")
    driver = ride.driver
    profile = driver.driver_profile if driver else None
    location = driver.location if driver and ride.status in {RideStatus.ACCEPTED, RideStatus.DRIVER_ARRIVED, RideStatus.IN_PROGRESS} else None
    return {
        "ride_id": ride.id,
        "status": ride.status,
        "origin_address": ride.origin_address,
        "destination_address": ride.destination_address,
        "origin_lat": ride.origin_lat,
        "origin_lng": ride.origin_lng,
        "destination_lat": ride.destination_lat,
        "destination_lng": ride.destination_lng,
        "driver_name": driver.name if driver else None,
        "vehicle": f"{profile.vehicle_make} {profile.vehicle_model} {profile.vehicle_color}" if profile else None,
        "plate": profile.plate if profile else None,
        "driver_lat": location.lat if location else None,
        "driver_lng": location.lng if location else None,
        "scheduled_for": ride.scheduled_for,
        "started_at": ride.started_at,
        "completed_at": ride.completed_at,
    }
