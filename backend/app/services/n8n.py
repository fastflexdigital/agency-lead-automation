import logging
from typing import Any

import httpx

from app.config import settings
from app.models.lead import Lead

logger = logging.getLogger(__name__)


def build_lead_created_event(lead: Lead) -> dict[str, Any]:
    return {
        "event": "lead.created",
        "lead_id": lead.id,
        "name": lead.name,
        "email": lead.email,
        "phone": lead.phone,
        "company": lead.company,
        "source": lead.source,
        "created_at": lead.created_at.isoformat(),
    }


def send_lead_created_event(event: dict[str, Any]) -> bool:
    url = settings.n8n_webhook_url
    if not url:
        logger.debug("N8N_WEBHOOK_URL is not set; skipping lead.created event")
        return False

    try:
        response = httpx.post(
            url,
            json=event,
            timeout=settings.n8n_webhook_timeout_seconds,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning(
            "n8n webhook failed for lead %s (%s)",
            event.get("lead_id"),
            type(exc).__name__,
        )
        return False
    except Exception as exc:  # noqa: BLE001 - never break lead creation
        logger.warning(
            "Unexpected n8n webhook error for lead %s (%s)",
            event.get("lead_id"),
            type(exc).__name__,
        )
        return False

    logger.info("Sent lead.created event for lead %s", event.get("lead_id"))
    return True
