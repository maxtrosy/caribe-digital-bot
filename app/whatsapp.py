"""Meta WhatsApp Cloud API: webhook parsing, signature check and outgoing payloads."""

from __future__ import annotations

import hashlib
import hmac
import logging

import httpx

from .messages import (BODY_MAX, BUTTON_TEXT_MAX, LIST_MAX_ROWS, REPLY_BUTTONS_MAX, ROW_DESC_MAX, ROW_TITLE_MAX,
                       TEXT_MAX, Buttons, Incoming, ListMenu, Outgoing, Text)

log = logging.getLogger(__name__)


def _cut(s: str, n: int) -> str:
    return s if len(s) <= n else s[: n - 1] + "…"


def verify_signature(app_secret: str, raw_body: bytes, header: str | None) -> bool:
    """Check Meta's X-Hub-Signature-256 header (HMAC-SHA256 of the raw body with the app secret)."""
    if not app_secret:
        return False
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def parse_webhook(payload: dict) -> list[Incoming]:
    """Extract user messages from a webhook body. Status updates (sent/delivered/read) are ignored."""
    out: list[Incoming] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            names = {c.get("wa_id"): c.get("profile", {}).get("name", "") for c in value.get("contacts", [])}
            for m in value.get("messages", []):
                wa_id = m.get("from", "")
                kind = m.get("type")
                text, choice = "", ""
                if kind == "text":
                    text = m.get("text", {}).get("body", "")
                elif kind == "interactive":
                    inter = m.get("interactive", {})
                    reply = inter.get("button_reply") or inter.get("list_reply") or {}
                    choice, text = reply.get("id", ""), reply.get("title", "")
                elif kind == "button":  # quick-reply button of a template message
                    text = m.get("button", {}).get("text", "")
                    choice = m.get("button", {}).get("payload", "")
                else:
                    # images, audio, stickers, locations...: answer with the menu via an empty text
                    text = ""
                out.append(Incoming(wa_id=wa_id, text=text, choice_id=choice,
                                    profile_name=names.get(wa_id, ""), message_id=m.get("id", "")))
    return out


def to_payload(to: str, msg: Outgoing) -> dict:
    base = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to}
    if isinstance(msg, Text):
        return {**base, "type": "text", "text": {"body": _cut(msg.body, TEXT_MAX), "preview_url": True}}
    if isinstance(msg, ListMenu):
        rows = [{"id": o.id, "title": _cut(o.title, ROW_TITLE_MAX),
                 **({"description": _cut(o.description, ROW_DESC_MAX)} if o.description else {})}
                for o in msg.options[:LIST_MAX_ROWS]]
        return {**base, "type": "interactive", "interactive": {
            "type": "list",
            "body": {"text": _cut(msg.body, BODY_MAX)},
            "action": {"button": _cut(msg.button, BUTTON_TEXT_MAX),
                       "sections": [{"title": _cut(msg.section_title, ROW_TITLE_MAX), "rows": rows}]}}}
    if isinstance(msg, Buttons):
        buttons = [{"type": "reply", "reply": {"id": o.id, "title": _cut(o.title, BUTTON_TEXT_MAX)}}
                   for o in msg.options[:REPLY_BUTTONS_MAX]]
        return {**base, "type": "interactive", "interactive": {
            "type": "button", "body": {"text": _cut(msg.body, BODY_MAX)}, "action": {"buttons": buttons}}}
    raise TypeError(f"unsupported message: {msg!r}")


class WhatsAppClient:
    def __init__(self, access_token: str, phone_number_id: str, api_version: str = "v25.0",
                 http: httpx.AsyncClient | None = None) -> None:
        self.url = f"https://graph.facebook.com/{api_version}/{phone_number_id}/messages"
        self.headers = {"Authorization": f"Bearer {access_token}"}
        self.http = http or httpx.AsyncClient(timeout=15)

    async def send(self, to: str, msg: Outgoing) -> bool:
        r = await self.http.post(self.url, headers=self.headers, json=to_payload(to, msg))
        if r.status_code >= 400:
            log.error("WhatsApp send failed (%s): %s", r.status_code, r.text[:500])
            return False
        return True

    async def subscribe_app(self, waba_id: str) -> str:
        """Subscribe this app to the WhatsApp Business Account so Meta delivers its webhooks to us."""
        base = self.url.rsplit("/", 2)[0]  # https://graph.facebook.com/<ver>
        r = await self.http.post(f"{base}/{waba_id}/subscribed_apps", headers=self.headers)
        return f"{r.status_code} {r.text[:300]}"

    async def mark_read(self, message_id: str) -> None:
        if message_id:
            await self.http.post(self.url, headers=self.headers,
                                 json={"messaging_product": "whatsapp", "status": "read", "message_id": message_id})
