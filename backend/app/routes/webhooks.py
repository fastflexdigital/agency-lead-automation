import time
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.follow_up import FollowUp, FollowUpStatus
from app.models.inbound_event import InboundEvent, InboundEventStatus
from app.schemas.webhook import CallbackResponse, FollowUpCallback
from app.services.n8n import verify_signature

router = APIRouter(prefix="/api/webhooks/n8n", tags=["n8n Webhooks"])


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
    )


async def _read_limited_body(request: Request) -> bytes:
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            declared_length = int(content_length)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Content-Length",
            ) from exc
        if declared_length > settings.n8n_callback_max_body_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Callback payload too large",
            )

    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > settings.n8n_callback_max_body_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Callback payload too large",
            )
    return bytes(body)


@router.post(
    "/follow-ups/{follow_up_id}/events",
    response_model=CallbackResponse,
)
async def receive_follow_up_callback(
    follow_up_id: int,
    request: Request,
    timestamp: Optional[str] = Header(
        None, alias="X-LeadFlow-Timestamp"
    ),
    signature: Optional[str] = Header(
        None, alias="X-LeadFlow-Signature"
    ),
    db: Session = Depends(get_db),
) -> CallbackResponse:
    secret = settings.n8n_callback_secret
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Callback secret is not configured",
        )
    if timestamp is None or signature is None:
        raise _unauthorized("Missing callback signature")

    try:
        timestamp_value = int(timestamp)
    except ValueError as exc:
        raise _unauthorized("Invalid callback timestamp") from exc

    if abs(int(time.time()) - timestamp_value) > (
        settings.n8n_callback_tolerance_seconds
    ):
        raise _unauthorized("Expired callback timestamp")

    if not signature.startswith("sha256="):
        raise _unauthorized("Invalid callback signature")
    signature_value = signature.removeprefix("sha256=")

    body = await _read_limited_body(request)
    if not verify_signature(body, timestamp, signature_value, secret):
        raise _unauthorized("Invalid callback signature")

    try:
        payload = FollowUpCallback.model_validate_json(body)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid callback payload",
        ) from exc

    follow_up = db.get(FollowUp, follow_up_id)
    if follow_up is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Follow-up not found",
        )

    existing_event = db.execute(
        select(InboundEvent).where(InboundEvent.event_id == payload.event_id)
    ).scalar_one_or_none()
    if existing_event is not None:
        return CallbackResponse(
            status="duplicate",
            follow_up_id=follow_up_id,
        )

    new_status = (
        FollowUpStatus.COMPLETED
        if payload.status == "Completed"
        else FollowUpStatus.FAILED
    )

    if follow_up.status in (
        FollowUpStatus.COMPLETED,
        FollowUpStatus.FAILED,
        FollowUpStatus.CANCELLED,
    ):
        if follow_up.status == new_status:
            db.add(
                InboundEvent(
                    event_id=payload.event_id,
                    event_type=payload.event_type,
                    follow_up_id=follow_up_id,
                    status=InboundEventStatus.PROCESSED,
                    processed_at=datetime.now(timezone.utc),
                )
            )
            db.commit()
            return CallbackResponse(
                status="already_applied",
                follow_up_id=follow_up_id,
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Follow-up is already {follow_up.status.value}",
        )

    now = datetime.now(timezone.utc)
    values = {
        "status": new_status,
        "completed_at": (
            (payload.completed_at or now)
            if new_status == FollowUpStatus.COMPLETED
            else None
        ),
        "next_attempt_at": None,
        "failure_reason": (
            None
            if new_status == FollowUpStatus.COMPLETED
            else (payload.error or "n8n_reported_failure")
        ),
    }
    result = db.execute(
        update(FollowUp)
        .where(
            FollowUp.id == follow_up_id,
            FollowUp.status.in_(
                [FollowUpStatus.PENDING, FollowUpStatus.PROCESSING]
            ),
        )
        .values(**values)
        .execution_options(synchronize_session=False)
    )

    if result.rowcount != 1:
        db.rollback()
        current = db.get(FollowUp, follow_up_id)
        if current is not None and current.status == new_status:
            return CallbackResponse(
                status="already_applied",
                follow_up_id=follow_up_id,
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Follow-up state changed before callback was applied",
        )

    db.add(
        InboundEvent(
            event_id=payload.event_id,
            event_type=payload.event_type,
            follow_up_id=follow_up_id,
            status=InboundEventStatus.PROCESSED,
            processed_at=now,
        )
    )

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing_event = db.execute(
            select(InboundEvent).where(
                InboundEvent.event_id == payload.event_id
            )
        ).scalar_one_or_none()
        if existing_event is not None:
            return CallbackResponse(
                status="duplicate",
                follow_up_id=follow_up_id,
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Callback could not be applied",
        ) from None

    return CallbackResponse(
        status="processed",
        follow_up_id=follow_up_id,
    )
