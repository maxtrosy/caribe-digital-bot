"""FastAPI app exposing the WhatsApp webhook.

    GET  /webhook   Meta's verification handshake
    POST /webhook   incoming messages (signature-checked, answered in the background)
    POST /twilio    incoming messages from Twilio WhatsApp (sandbox demo), answered with TwiML
    GET  /health    liveness probe for the hosting platform

Run with:  uvicorn app.main:create_app --factory --port 8000
"""

from __future__ import annotations

import json
import logging

import httpx
from fastapi import BackgroundTasks, FastAPI, Request, Response
from pathlib import Path

from fastapi.responses import HTMLResponse, PlainTextResponse

from .config import Settings, load_settings
from .engine import Engine
from .messages import Incoming
from .notify import handoff_summary, lead_summary, notify_owner, push_to_sheet
from .store import Store
from .twilio import parse_form, twiml, verify_twilio_signature
from .whatsapp import WhatsAppClient, parse_webhook, verify_signature

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("bot")


def create_app(settings: Settings | None = None, client: WhatsAppClient | None = None,
               store: Store | None = None) -> FastAPI:
    settings = settings or load_settings()
    store = store or Store(settings.db_path)
    engine = Engine.from_file(settings.content_file, store, human_pause_hours=settings.human_pause_hours,
                              session_reset_hours=settings.session_reset_hours)
    if client is None and settings.whatsapp_enabled:
        client = WhatsAppClient(settings.access_token, settings.phone_number_id, settings.graph_api_version)
    http = httpx.AsyncClient(timeout=15)

    app = FastAPI(title="Caribe Digital WhatsApp bot")
    app.state.subscribe_result = "not attempted"

    @app.on_event("startup")
    async def subscribe() -> None:
        if client is not None and settings.waba_id and hasattr(client, "subscribe_app"):
            try:
                app.state.subscribe_result = await client.subscribe_app(settings.waba_id)
            except httpx.HTTPError as e:
                app.state.subscribe_result = f"error {e}"
            log.info("WABA subscribed_apps: %s", app.state.subscribe_result)
    app.state.store, app.state.engine, app.state.client = store, engine, client

    @app.get("/health")
    async def health() -> dict:
        # booleans only: never echo secret values
        return {"ok": True, "whatsapp": client is not None,
                "configured": {"access_token": bool(settings.access_token),
                               "phone_number_id": bool(settings.phone_number_id),
                               "app_secret": bool(settings.app_secret),
                               "verify_token": bool(settings.verify_token),
                               "waba_id": bool(settings.waba_id),
                               "twilio_auth_token": bool(settings.twilio_auth_token)},
                "waba_subscription": app.state.subscribe_result}

    privacy_file = Path(__file__).resolve().parent.parent / "content" / "privacidad.html"

    @app.get("/privacidad", response_class=HTMLResponse)
    async def privacy() -> str:
        return privacy_file.read_text(encoding="utf-8")

    @app.get("/webhook")
    async def verify(request: Request) -> Response:
        q = request.query_params
        if (q.get("hub.mode") == "subscribe" and settings.verify_token
                and q.get("hub.verify_token") == settings.verify_token):
            return PlainTextResponse(q.get("hub.challenge", ""))
        return Response(status_code=403)

    async def process(inc: Incoming) -> None:
        if not store.first_time_seen(inc.message_id):
            return  # Meta retried a webhook we already handled
        res = engine.handle(inc)
        if client is not None:
            await client.mark_read(inc.message_id)
            for msg in res.replies:
                await client.send(inc.wa_id, msg)
        if res.lead:
            log.info("New lead: %s", res.lead)
            await push_to_sheet(settings.leads_webhook_url, res.lead, http)
            await notify_owner(client, settings.owner_wa_id, lead_summary(res.lead))
        if res.handoff:
            await notify_owner(client, settings.owner_wa_id, handoff_summary(inc.wa_id, inc.profile_name))

    @app.post("/twilio")
    async def twilio_incoming(request: Request, background: BackgroundTasks) -> Response:
        form = {k: str(v) for k, v in (await request.form()).items()}
        base = settings.public_url or f"https://{request.headers.get('host', '')}"
        url = base + request.url.path + (f"?{request.url.query}" if request.url.query else "")
        if not verify_twilio_signature(settings.twilio_auth_token, url, form,
                                       request.headers.get("X-Twilio-Signature")):
            log.warning("Rejected Twilio webhook with a bad or missing signature")
            return Response(status_code=403)
        inc = parse_form(form)
        if inc is None or not store.first_time_seen(inc.message_id):
            return Response(twiml([]), media_type="application/xml")
        res = engine.handle(inc)
        if res.lead:
            log.info("New lead: %s", res.lead)
            background.add_task(push_to_sheet, settings.leads_webhook_url, res.lead, http)
        if res.handoff:
            log.info("Handoff requested by +%s (%s)", inc.wa_id, inc.profile_name)
        return Response(twiml(res.replies), media_type="application/xml")

    @app.post("/webhook")
    async def receive(request: Request, background: BackgroundTasks) -> Response:
        raw = await request.body()
        if not verify_signature(settings.app_secret, raw, request.headers.get("X-Hub-Signature-256")):
            log.warning("Rejected webhook with a bad or missing signature")
            return Response(status_code=401)
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            return Response(status_code=400)
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                for st in change.get("value", {}).get("statuses", []):
                    if st.get("status") == "failed":
                        errs = [(e.get("code"), e.get("title")) for e in st.get("errors", [])]
                        log.warning("Delivery failed to %s: %s", st.get("recipient_id"), errs)
        for inc in parse_webhook(payload):
            if inc.wa_id == settings.owner_wa_id:
                continue  # the owner's own messages (e.g. opening the 24h window) never trigger the bot
            background.add_task(process, inc)
        return Response(status_code=200)  # answer fast; Meta retries slow or failed deliveries

    return app

