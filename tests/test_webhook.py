import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.messages import Buttons, ListMenu, Option, Text
from app.store import Store
from app.whatsapp import parse_webhook, to_payload, verify_signature

SECRET = "test-secret"


class FakeClient:
    def __init__(self):
        self.sent, self.read = [], []

    async def send(self, to, msg):
        self.sent.append((to, msg))
        return True

    async def mark_read(self, message_id):
        self.read.append(message_id)


def make(owner=""):
    settings = Settings(app_secret=SECRET, verify_token="tok", owner_wa_id=owner)
    fake = FakeClient()
    app = create_app(settings, client=fake, store=Store(":memory:"))
    return TestClient(app), fake


def signed(body: dict) -> tuple[bytes, dict]:
    raw = json.dumps(body).encode()
    sig = "sha256=" + hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()
    return raw, {"X-Hub-Signature-256": sig, "Content-Type": "application/json"}


def text_event(wa_id="573001112233", body="hola", mid="wamid.1", name="Ana"):
    return {"object": "whatsapp_business_account", "entry": [{"id": "1", "changes": [{"field": "messages", "value": {
        "messaging_product": "whatsapp",
        "contacts": [{"wa_id": wa_id, "profile": {"name": name}}],
        "messages": [{"from": wa_id, "id": mid, "timestamp": "1", "type": "text", "text": {"body": body}}]}}]}]}


def test_verification_handshake():
    client, _ = make()
    ok = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "tok", "hub.challenge": "42"})
    assert ok.status_code == 200 and ok.text == "42"
    bad = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "42"})
    assert bad.status_code == 403


def test_rejects_unsigned_or_badly_signed_posts():
    client, fake = make()
    raw, _ = signed(text_event())
    assert client.post("/webhook", content=raw).status_code == 401
    assert client.post("/webhook", content=raw, headers={"X-Hub-Signature-256": "sha256=deadbeef"}).status_code == 401
    assert fake.sent == []


def test_message_is_answered_and_duplicates_ignored():
    client, fake = make()
    raw, headers = signed(text_event())
    assert client.post("/webhook", content=raw, headers=headers).status_code == 200
    assert fake.read == ["wamid.1"]
    first_batch = len(fake.sent)
    assert first_batch >= 2 and isinstance(fake.sent[0][1], Text) and "Ana" in fake.sent[0][1].body
    client.post("/webhook", content=raw, headers=headers)  # Meta retry of the same message id
    assert len(fake.sent) == first_batch


def test_owner_messages_do_not_trigger_the_bot():
    client, fake = make(owner="573009998877")
    raw, headers = signed(text_event(wa_id="573009998877"))
    client.post("/webhook", content=raw, headers=headers)
    assert fake.sent == []


def test_lead_notifies_owner():
    client, fake = make(owner="573009998877")
    for i, body in enumerate(["hola", "3", "Barbería Bigotes", "4", "1"]):
        raw, headers = signed(text_event(body=body, mid=f"wamid.{i}"))
        client.post("/webhook", content=raw, headers=headers)
    to_owner = [m.body for to, m in fake.sent if to == "573009998877"]
    assert to_owner and "Barbería Bigotes" in to_owner[0] and "Barbería / belleza" in to_owner[0]


def test_parse_interactive_and_status_events():
    payload = {"entry": [{"changes": [{"value": {
        "contacts": [{"wa_id": "57300", "profile": {"name": "Luis"}}],
        "messages": [{"from": "57300", "id": "m1", "type": "interactive",
                      "interactive": {"type": "list_reply", "list_reply": {"id": "servicios", "title": "Servicios"}}}],
        "statuses": [{"id": "m0", "status": "delivered"}]}}]}]}
    (inc,) = parse_webhook(payload)
    assert inc.choice_id == "servicios" and inc.profile_name == "Luis"
    assert parse_webhook({"entry": [{"changes": [{"value": {"statuses": [{"status": "read"}]}}]}]}) == []


def test_payloads_respect_whatsapp_limits():
    lst = to_payload("57300", ListMenu("body", "Un botón demasiado largo para WhatsApp",
                                       [Option(str(i), "Título de opción muy muy largo", "d" * 100) for i in range(12)]))
    action = lst["interactive"]["action"]
    assert len(action["button"]) <= 20
    rows = action["sections"][0]["rows"]
    assert len(rows) == 10 and all(len(r["title"]) <= 24 and len(r["description"]) <= 72 for r in rows)
    btn = to_payload("57300", Buttons("b", [Option(str(i), "Botón con título largo") for i in range(5)]))
    assert len(btn["interactive"]["action"]["buttons"]) == 3


def test_signature_helper():
    raw = b'{"a":1}'
    good = "sha256=" + hmac.new(b"k", raw, hashlib.sha256).hexdigest()
    assert verify_signature("k", raw, good)
    assert not verify_signature("", raw, good)
    assert not verify_signature("k", raw + b" ", good)
