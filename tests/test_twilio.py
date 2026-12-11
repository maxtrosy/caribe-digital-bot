import base64
import hashlib
import hmac

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.messages import Buttons, Option
from app.store import Store
from app.twilio import parse_form, render_text, verify_twilio_signature

TOKEN = "twilio-test-token"
BASE = "https://bot.example.com"


def sign(url: str, params: dict) -> str:
    data = url + "".join(k + params[k] for k in sorted(params))
    return base64.b64encode(hmac.new(TOKEN.encode(), data.encode(), hashlib.sha1).digest()).decode()


def client():
    app = create_app(Settings(twilio_auth_token=TOKEN, public_url=BASE), store=Store(":memory:"))
    return TestClient(app)


def form(body: str, sid: str) -> dict:
    return {"From": "whatsapp:+573001112233", "To": "whatsapp:+14155238886", "Body": body,
            "ProfileName": "Ana", "MessageSid": sid}


def post(c, params):
    return c.post("/twilio", data=params, headers={"X-Twilio-Signature": sign(BASE + "/twilio", params)})


def test_menu_comes_back_as_twiml_text():
    c = client()
    r = post(c, form("hola", "SM1"))
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/xml")
    assert r.text.count("<Message>") == 2 and "Ana" in r.text and "1️⃣ Servicios" in r.text


def test_number_choice_and_duplicate_ignored():
    c = client()
    post(c, form("hola", "SM1"))
    r = post(c, form("1", "SM2"))
    assert "$120.000" in r.text and "*3* Muestra gratis" in r.text
    assert "<Message>" not in post(c, form("1", "SM2")).text  # Twilio retry of the same SID


def test_bad_signature_rejected():
    c = client()
    p = form("hola", "SM1")
    assert c.post("/twilio", data=p, headers={"X-Twilio-Signature": "nope"}).status_code == 403
    assert c.post("/twilio", data=p).status_code == 403


def test_helpers():
    assert parse_form({"From": "sms:+1"}) is None
    inc = parse_form(form("hola", "SM9"))
    assert inc.wa_id == "573001112233" and inc.profile_name == "Ana"
    assert verify_twilio_signature(TOKEN, BASE, {"a": "1"}, sign(BASE, {"a": "1"}))
    assert not verify_twilio_signature("", BASE, {}, "x")
    txt = render_text(Buttons("¿Algo más?", [Option("muestra", "Muestra gratis"), Option("menu", "Ver menú")]))
    assert txt.endswith("*3* Muestra gratis  ·  *0* Ver menú")
