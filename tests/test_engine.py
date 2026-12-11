from pathlib import Path

import pytest

from app.engine import Engine
from app.messages import Buttons, Incoming, ListMenu, Text
from app.store import Store

CONTENT = Path(__file__).resolve().parent.parent / "content" / "caribe_digital.json"
WA = "573001112233"


@pytest.fixture
def bot():
    store = Store(":memory:")
    return Engine.from_file(CONTENT, store, human_pause_hours=12, session_reset_hours=24), store


def say(engine, text="", choice="", now=1_000.0, name="Ana Pérez"):
    return engine.handle(Incoming(WA, text=text, choice_id=choice, profile_name=name), now=now)


def test_first_message_gets_welcome_with_name_and_menu(bot):
    engine, _ = bot
    res = say(engine, "hola")
    assert isinstance(res.replies[0], Text) and "Ana" in res.replies[0].body
    assert isinstance(res.replies[-1], ListMenu)
    assert [o.id for o in res.replies[-1].options] == ["servicios", "ejemplos", "muestra", "humano"]


def test_first_message_with_a_number_answers_it_directly(bot):
    engine, _ = bot
    res = say(engine, "1")
    assert "Bienvenido" in res.replies[0].body
    assert "Servicios y precios" in res.replies[1].body


@pytest.mark.parametrize("typed,expected", [("1", "Servicios"), ("cuanto cuesta una pagina?", "Servicios"),
                                            ("2", "trabajos"), ("ejemplos", "trabajos")])
def test_menu_by_number_or_keyword(bot, typed, expected):
    engine, _ = bot
    say(engine, "hola")
    res = say(engine, typed, now=1_010)
    assert expected in res.replies[0].body
    assert isinstance(res.replies[-1], Buttons)


def test_tapped_list_row_is_understood(bot):
    engine, _ = bot
    say(engine, "hola")
    res = say(engine, text="Servicios y precios", choice="servicios", now=1_010)
    assert "$120.000" in res.replies[0].body


def test_unknown_text_gets_fallback_and_menu(bot):
    engine, _ = bot
    say(engine, "hola")
    res = say(engine, "asdfgh", now=1_010)
    assert res.replies[0].body.startswith("No entendí")
    assert isinstance(res.replies[1], ListMenu)


def test_full_lead_flow_saves_lead(bot):
    engine, store = bot
    say(engine, "hola")
    assert "negocio" in say(engine, "3", now=1_001).replies[0].body
    res = say(engine, "Panadería La Esquina", now=1_002)
    assert isinstance(res.replies[0], ListMenu) and "Panadería La Esquina" in res.replies[0].body
    res = say(engine, text="Panadería / repostería", choice="panaderia", now=1_003)
    assert isinstance(res.replies[0], ListMenu)
    res = say(engine, "2", now=1_004)  # "Catálogo de WhatsApp" by number
    assert res.lead == {"wa_id": WA, "profile_name": "Ana Pérez", "business": "Panadería La Esquina",
                        "business_type": "Panadería / repostería", "need": "Catálogo de WhatsApp"}
    assert "Listo" in res.replies[0].body
    assert store.leads()[0]["business"] == "Panadería La Esquina"
    # back to the menu afterwards
    assert "Servicios" in say(engine, "1", now=1_005).replies[0].body


def test_free_text_business_type_is_accepted(bot):
    engine, _ = bot
    say(engine, "hola")
    say(engine, "muestra gratis", now=1_001)
    say(engine, "Lavandería Sol", now=1_002)
    say(engine, "lavandería", now=1_003)
    res = say(engine, "no sé, asesórame", now=1_004)
    assert res.lead["business_type"] == "lavandería"
    assert res.lead["need"] == "No sé, asesórame"


def test_handoff_pauses_bot_until_menu_or_timeout(bot):
    engine, _ = bot
    say(engine, "hola")
    res = say(engine, "4", now=1_001)
    assert res.handoff and "Zahir" in res.replies[0].body
    assert say(engine, "hola, ¿me ayudas con una web?", now=1_100).replies == []  # owner is answering
    assert say(engine, "hola", now=1_200).replies == []  # greetings do not wake the bot during a handoff
    res = say(engine, "menú", now=1_300)  # explicit "menú" resumes the bot
    assert isinstance(res.replies[0], ListMenu)


def test_handoff_expires(bot):
    engine, _ = bot
    say(engine, "hola")
    say(engine, "hablar con una persona", now=1_001)
    res = say(engine, "1", now=1_001 + 13 * 3600)
    assert "Servicios" in res.replies[0].body


def test_session_resets_after_long_silence(bot):
    engine, _ = bot
    say(engine, "hola")
    say(engine, "3", now=1_001)  # started the lead flow...
    res = say(engine, "buenas", now=1_001 + 25 * 3600)  # ...and came back two days later
    assert "Bienvenido" in res.replies[0].body


def test_image_or_audio_without_text_gets_menu(bot):
    engine, _ = bot
    say(engine, "hola")
    res = say(engine, "", now=1_010)
    assert isinstance(res.replies[-1], ListMenu)
