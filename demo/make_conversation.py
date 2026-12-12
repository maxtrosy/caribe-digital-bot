"""Run the real bot engine through a scripted chat and save it for the demo video."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.engine import Engine  # noqa: E402
from app.messages import Buttons, Incoming, ListMenu, Text  # noqa: E402
from app.store import Store  # noqa: E402

SCRIPT = [  # (what the customer does, typed text or tapped option title, option id)
    ("type", "Hola", ""),
    ("tap", "Servicios y precios", "servicios"),
    ("tap", "Muestra gratis", "muestra"),
    ("type", "Panadería La Esquina", ""),
    ("tap", "Panadería / repostería", "panaderia"),
    ("tap", "Bot de WhatsApp", "bot"),
]

engine = Engine.from_file(ROOT / "content" / "caribe_digital.json", Store(":memory:"))
events, t = [], 1000.0
for kind, text, choice in SCRIPT:
    t += 30
    events.append({"from": "user", "kind": kind, "text": text, "choice": choice})
    res = engine.handle(Incoming("573000000000", text=text, choice_id=choice, profile_name="Carlos Pérez"), now=t)
    for m in res.replies:
        if isinstance(m, Text):
            events.append({"from": "bot", "type": "text", "body": m.body})
        elif isinstance(m, ListMenu):
            events.append({"from": "bot", "type": "list", "body": m.body, "button": m.button,
                           "options": [{"id": o.id, "title": o.title, "description": o.description} for o in m.options]})
        elif isinstance(m, Buttons):
            events.append({"from": "bot", "type": "buttons", "body": m.body,
                           "options": [{"id": o.id, "title": o.title} for o in m.options]})
    if res.lead:
        events.append({"from": "system", "type": "lead", "lead": res.lead})
(Path(__file__).parent / "conversation.json").write_text(json.dumps(events, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(events), "events")
