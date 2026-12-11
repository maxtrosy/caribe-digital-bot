"""Tell the owner about new leads and handoff requests."""

from __future__ import annotations

import logging
import time

import httpx

from .messages import Text

log = logging.getLogger(__name__)


def lead_summary(lead: dict) -> str:
    return (f"🔔 *Nuevo prospecto*\n"
            f"Negocio: {lead.get('business', '-')}\n"
            f"Tipo: {lead.get('business_type', '-')}\n"
            f"Le interesa: {lead.get('need', '-')}\n"
            f"Contacto: {lead.get('profile_name') or '-'} (+{lead.get('wa_id', '')})\n"
            f"Abrir chat: https://wa.me/{lead.get('wa_id', '')}")


def handoff_summary(wa_id: str, profile_name: str) -> str:
    return (f"👤 *{profile_name or 'Un cliente'}* (+{wa_id}) pidió hablar contigo.\n"
            f"Abrir chat: https://wa.me/{wa_id}")


async def push_to_sheet(url: str, lead: dict, http: httpx.AsyncClient) -> None:
    """POST the lead to a Google Apps Script web app (see scripts/google_apps_script.gs)."""
    if not url:
        return
    try:
        r = await http.post(url, json={**lead, "created_at": time.strftime("%Y-%m-%d %H:%M:%S")},
                            follow_redirects=True, timeout=15)
        if r.status_code >= 400:
            log.error("Sheet webhook failed (%s): %s", r.status_code, r.text[:300])
    except httpx.HTTPError as e:
        log.error("Sheet webhook error: %s", e)


async def notify_owner(client, owner_wa_id: str, body: str) -> None:
    """Send the owner a WhatsApp message.

    Note: WhatsApp only lets a business send free-form messages inside the 24-hour window that opens when
    that person last wrote to the bot number. The owner should message the bot number once a day (or use a
    template message). If it fails, the lead is still stored in SQLite and in the Sheet.
    """
    if client is None or not owner_wa_id:
        return
    ok = await client.send(owner_wa_id, Text(body))
    if not ok:
        log.warning("Could not notify owner (24-hour window probably closed); lead is stored anyway.")
