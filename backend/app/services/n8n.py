import hashlib
import hmac
import logging
import time
from dataclasses import dataclass
from typing import Any, Optional

import httpx

from app.config import settings
from app.models.follow_up import FollowUp
from app.models.lead import Lead

logger = logging.getLogger(__name__)


@dataclass
class WebhookResult:
    success: bool
    status_code: Optional[int] = None
    error: Optional[str] = None
    duration_ms: Optional[int] = None


def build_lead_created_event(
    lead: Lead, event_id: Optional[str] = None
) -> dict[str, Any]:
    event = {
        "event": "lead.created",
        "lead_id": lead.id,
        "name": lead.name,
        "email": lead.email,
        "phone": lead.phone,
        "company": lead.company,
        "source": lead.source,
        "created_at": lead.created_at.isoformat(),
    }
    if event_id is not None:
        event["event_id"] = event_id
    return event


def build_callback_url(follow_up_id: int) -> Optional[str]:
    base_url = settings.public_base_url
    if not base_url:
        return None
    return (
        f"{base_url.rstrip('/')}/api/webhooks/n8n/follow-ups/"
        f"{follow_up_id}/events"
    )


def build_follow_up_due_event(
    follow_up: FollowUp, attempt: int, event_id: str
) -> dict[str, Any]:
    lead = follow_up.lead
    return {
        "event": "follow_up.due",
        "event_id": event_id,
        "follow_up_id": follow_up.id,
        "lead_id": lead.id,
        "name": lead.name,
        "email": lead.email,
        "phone": lead.phone,
        "due_at": follow_up.due_at.isoformat(),
        "attempt": attempt,
        "notes": follow_up.notes,
        "callback_url": build_callback_url(follow_up.id),
    }


def sign_payload(body: bytes, timestamp: str, secret: str) -> str:
    signed = f"{timestamp}.".encode("utf-8") + body
    return hmac.new(
        secret.encode("utf-8"), signed, hashlib.sha256
    ).hexdigest()


def verify_signature(
    body: bytes, timestamp: str, signature: str, secret: str
) -> bool:
    expected = sign_payload(body, timestamp, secret)
    return hmac.compare_digest(expected, signature)


def post_webhook(payload: dict[str, Any]) -> WebhookResult:
    url = settings.n8n_webhook_url
    if not url:
        return WebhookResult(success=False, error="webhook_not_configured")

    started = time.monotonic()
    try:
        response = httpx.post(
            url,
            json=payload,
            timeout=settings.n8n_webhook_timeout_seconds,
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        return WebhookResult(
            success=False,
            status_code=exc.response.status_code,
            error=f"HTTPStatusError:{exc.response.status_code}",
            duration_ms=int((time.monotonic() - started) * 1000),
        )
    except httpx.HTTPError as exc:
        return WebhookResult(
            success=False,
            error=type(exc).__name__,
            duration_ms=int((time.monotonic() - started) * 1000),
        )
    except Exception as exc:  # noqa: BLE001 - delivery failures must not crash
        return WebhookResult(
            success=False,
            error=type(exc).__name__,
            duration_ms=int((time.monotonic() - started) * 1000),
        )

    return WebhookResult(
        success=True,
        status_code=response.status_code,
        duration_ms=int((time.monotonic() - started) * 1000),
    )
