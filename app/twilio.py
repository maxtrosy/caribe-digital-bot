"""Twilio WhatsApp (sandbox or approved sender): parse incoming webhooks, check signatures, answer with TwiML.

Twilio's sandbox needs no Meta business verification, so it is the quickest way to demo the bot.
It only sends plain text, so menus are rendered as numbered text (the engine already accepts numbers).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
from xml.sax.saxutils import escape

from .messages import TEXT_MAX, Buttons, Incoming, ListMenu, Outgoing, Text

# reply-button ids -> what the user can type instead (the engine maps these in the menu state)
_BUTTON_KEYS = {"muestra": "3", "humano": "4", "menu": "0"}


def verify_twilio_signature(auth_token: str, url: str, params: dict[str, str], header: str | None) -> bool:
    """X-Twilio-Signature = base64(HMAC-SHA1(auth_token, url + sorted key/value pairs))."""
    if not auth_token or not header:
        return False
    data = url + "".join(k + params[k] for k in sorted(params))
    expected = base64.b64encode(hmac.new(auth_token.encode(), data.encode(), hashlib.sha1).digest()).decode()
    return hmac.compare_digest(expected, header)


def parse_form(form: dict[str, str]) -> Incoming | None:
    sender = form.get("From", "")
    if not sender.startswith("whatsapp:"):
        return None
    return Incoming(wa_id=sender.removeprefix("whatsapp:").lstrip("+"), text=form.get("Body", ""),
                    choice_id=form.get("ButtonPayload", ""), profile_name=form.get("ProfileName", ""),
                    message_id=form.get("MessageSid", ""))


def render_text(msg: Outgoing) -> str:
    if isinstance(msg, Text):
        return msg.body
    if isinstance(msg, ListMenu):
        return msg.body  # the engine already puts the numbered options in the body
    if isinstance(msg, Buttons):
        hints = [f"*{_BUTTON_KEYS[o.id]}* {o.title}" for o in msg.options if o.id in _BUTTON_KEYS]
        return msg.body + ("\n\n👉 " + "  ·  ".join(hints) if hints else "")
    raise TypeError(f"unsupported message: {msg!r}")


def twiml(messages: list[Outgoing]) -> str:
    body = "".join(f"<Message>{escape(render_text(m)[:TEXT_MAX])}</Message>" for m in messages)
    return f'<?xml version="1.0" encoding="UTF-8"?><Response>{body}</Response>'
