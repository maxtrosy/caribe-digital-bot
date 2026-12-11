"""Chat with the bot in the terminal, no Meta account needed.

    python -m app.simulate                 # uses content/caribe_digital.json
    python -m app.simulate --name Ana      # pretend the WhatsApp profile name is Ana

Type a message, a number, or the option id shown in [brackets] to "tap" it. Ctrl+C to quit.
"""

from __future__ import annotations

import argparse
import sys

from .config import load_settings
from .engine import Engine
from .messages import Buttons, Incoming, ListMenu, Outgoing, Text
from .store import Store


def render(msg: Outgoing) -> str:
    if isinstance(msg, Text):
        return msg.body
    if isinstance(msg, ListMenu):
        rows = "\n".join(f"   [{o.id}] {o.title}" + (f" — {o.description}" if o.description else "")
                         for o in msg.options)
        return f"{msg.body}\n  ▼ ({msg.button})\n{rows}"
    if isinstance(msg, Buttons):
        return msg.body + "\n" + "  ".join(f"[{o.id}] {o.title}" for o in msg.options)
    return repr(msg)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="Cliente de prueba")
    ap.add_argument("--wa-id", default="573000000000")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    store = Store(":memory:")
    settings = load_settings()
    engine = Engine.from_file(settings.content_file, store)
    ids: set[str] = set()
    print("💬 Simulador del bot. Escribe como si fueras un cliente (Ctrl+C para salir).\n")
    try:
        while True:
            typed = input("👤 Tú: ").strip()
            inc = (Incoming(args.wa_id, text="", choice_id=typed, profile_name=args.name) if typed in ids
                   else Incoming(args.wa_id, text=typed, profile_name=args.name))
            res = engine.handle(inc)
            ids = set()
            if not res.replies:
                print("🤖 (bot en pausa: aquí respondería Zahir)\n")
            for m in res.replies:
                print("🤖 Bot:\n" + render(m) + "\n")
                if isinstance(m, (ListMenu, Buttons)):
                    ids |= {o.id for o in m.options}
            if res.lead:
                print(f"📥 [Prospecto guardado: {res.lead}]\n")
            if res.handoff:
                print("📣 [Se avisaría a Zahir por WhatsApp]\n")
    except (KeyboardInterrupt, EOFError):
        print("\nChao 👋")


if __name__ == "__main__":
    main()
