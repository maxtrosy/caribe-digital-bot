"""Conversation engine: a small state machine driven by the content JSON.

States:
    new        -> first contact (or session expired): send welcome + menu
    menu       -> waiting for a menu choice
    lead_name  -> "muestra gratis" flow, asking the business name
    lead_type  -> asking the business type
    lead_need  -> asking which service interests them, then the lead is saved
    human      -> bot paused so the owner can answer by hand
"""

from __future__ import annotations

import json
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .messages import Buttons, Incoming, ListMenu, Option, Outgoing, Text
from .store import Session, Store

MENU_WORDS = {"menu", "inicio", "0", "volver", "opciones"}  # always bring the menu back, even mid-handoff
GREETINGS = {"hola", "buenas", "buenos dias", "buenas tardes", "buenas noches", "empezar", "start", "info",
             "informacion"}  # show the menu only when the bot is not paused for a human

KEYWORDS = {
    "servicios": ("precio", "servicio", "cuanto", "cuesta", "valor", "tarifa", "paquete"),
    "ejemplos": ("ejemplo", "trabajo", "portafolio", "demo"),
    "muestra": ("muestra", "gratis", "prueba", "cotiza"),
    "humano": ("humano", "persona", "asesor", "zahir", "hablar", "llamar"),
}


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.strip().lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(text.replace("!", " ").replace("?", " ").replace(".", " ").replace(",", " ").split())


@dataclass
class Result:
    replies: list[Outgoing] = field(default_factory=list)
    lead: dict | None = None
    handoff: bool = False


class Engine:
    def __init__(self, content: dict, store: Store, human_pause_hours: float = 12.0,
                 session_reset_hours: float = 24.0) -> None:
        self.c = content
        self.store = store
        self.human_pause = human_pause_hours * 3600
        self.session_reset = session_reset_hours * 3600

    @classmethod
    def from_file(cls, path: Path, store: Store, **kw) -> "Engine":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")), store, **kw)

    # ------------------------------------------------------------------ public
    def handle(self, inc: Incoming, now: float | None = None) -> Result:
        now = time.time() if now is None else now
        s = self.store.get_session(inc.wa_id)
        res = self._step(s, inc, now)
        self.store.save_session(s, now)
        return res

    # ----------------------------------------------------------------- helpers
    def _menu(self) -> list[Outgoing]:
        opts = [Option(m["id"], m["title"], m.get("description", "")) for m in self.c["menu_items"]]
        return [ListMenu(body=self.c["menu_prompt"] + "\n\n" + self.c["menu_text_fallback"],
                         button=self.c["menu_button"], options=opts, section_title="Menú")]

    def _welcome(self, inc: Incoming) -> list[Outgoing]:
        first = inc.profile_name.split()[0] if inc.profile_name.strip() else ""
        return [Text(self.c["welcome"].replace("{name}", f", {first}" if first else ""))] + self._menu()

    def _next_buttons(self) -> Buttons:
        return Buttons(body=self.c["after_answer"], options=[
            Option("muestra", "Muestra gratis"), Option("humano", "Hablar con " + self.c["owner_name"]),
            Option("menu", "Ver menú")])

    def _services(self) -> list[Outgoing]:
        lines = [self.c["services_header"], ""]
        lines += [f"• *{s['name']}*: {s['price']}\n   _{s['detail']}_" for s in self.c["services"]]
        lines += ["", self.c["services_footer"]]
        return [Text("\n".join(lines)), self._next_buttons()]

    def _examples(self) -> list[Outgoing]:
        lines = [self.c["examples_header"], ""]
        lines += [f"• {e['title']}\n   {e['url']}" for e in self.c["examples"]]
        lines += ["", self.c["examples_footer"]]
        return [Text("\n".join(lines)), self._next_buttons()]

    @staticmethod
    def _pick(inc: Incoming, items: list[dict]) -> dict | None:
        """Match a tapped option id, a number ("2"), or the option title typed by hand."""
        ids = {i["id"]: i for i in items}
        if inc.choice_id in ids:
            return ids[inc.choice_id]
        t = normalize(inc.text)
        if t.isdigit() and 1 <= int(t) <= len(items):
            return items[int(t) - 1]
        for i in items:
            if t and (t == normalize(i["title"]) or t == i["id"]):
                return i
        return None

    def _menu_choice(self, inc: Incoming) -> str | None:
        item = self._pick(inc, self.c["menu_items"])
        if item:
            return item["id"]
        if inc.choice_id in KEYWORDS:  # reply buttons reuse the menu ids
            return inc.choice_id
        t = normalize(inc.text)
        for key, words in KEYWORDS.items():
            if any(w in t for w in words):
                return key
        return None

    # -------------------------------------------------------------- the machine
    def _step(self, s: Session, inc: Incoming, now: float) -> Result:
        text = normalize(inc.text)

        # long silence -> start over (but never interrupt a human conversation still in its pause window)
        if s.state != "new" and s.updated_at and now - s.updated_at > self.session_reset and now >= s.human_until:
            s.state, s.data = "new", {}

        # "menú" / greeting / the "Ver menú" button always bring the menu back (and end a human pause)
        paused = s.state == "human" and now < s.human_until
        if inc.choice_id == "menu" or text in MENU_WORDS or (text in GREETINGS and not paused):
            was_new = s.state == "new"
            s.state, s.data, s.human_until = "menu", {}, 0.0
            return Result(self._welcome(inc) if was_new else self._menu())

        if s.state == "human":
            if now < s.human_until:
                return Result()  # stay quiet: the owner is answering
            s.state = "menu"

        if s.state == "new":
            s.state = "menu"
            choice = self._menu_choice(inc)
            if not choice:
                return Result(self._welcome(inc))
            res = self._do_menu(s, choice, now)
            res.replies = self._welcome(inc)[:1] + res.replies
            return res

        if s.state == "menu":
            choice = self._menu_choice(inc)
            if not choice:
                return Result([Text(self.c["fallback"])] + self._menu())
            return self._do_menu(s, choice, now)

        if s.state == "lead_name":
            name = inc.text.strip()
            if not name:
                return Result([Text(self.c["lead_ask_name"])])
            s.data["business"] = name[:80]
            s.state = "lead_type"
            return Result([self._list(self.c["lead_ask_type"].replace("{business}", s.data["business"]),
                                      self.c["lead_type_button"], self.c["business_types"], "Tipo de negocio")])

        if s.state == "lead_type":
            item = self._pick(inc, self.c["business_types"])
            s.data["business_type"] = item["title"] if item else (inc.text.strip()[:60] or "Otro")
            s.state = "lead_need"
            return Result([self._list(self.c["lead_ask_need"], self.c["lead_need_button"], self.c["needs"], "Servicio")])

        if s.state == "lead_need":
            item = self._pick(inc, self.c["needs"])
            s.data["need"] = item["title"] if item else (inc.text.strip()[:80] or "No especificado")
            lead = {"wa_id": inc.wa_id, "profile_name": inc.profile_name, **s.data}
            self.store.add_lead(inc.wa_id, inc.profile_name, s.data.get("business", ""),
                                s.data.get("business_type", ""), s.data["need"])
            done = self.c["lead_done"].replace("{business}", s.data.get("business", "tu negocio"))
            s.state, s.data = "menu", {}
            return Result([Text(done)], lead=lead)

        # unknown state (e.g. content changed): recover gracefully
        s.state = "menu"
        return Result(self._menu())

    def _do_menu(self, s: Session, choice: str, now: float) -> Result:
        if choice == "servicios":
            return Result(self._services())
        if choice == "ejemplos":
            return Result(self._examples())
        if choice == "muestra":
            s.state, s.data = "lead_name", {}
            return Result([Text(self.c["lead_ask_name"])])
        if choice == "humano":
            s.state, s.human_until = "human", now + self.human_pause
            return Result([Text(self.c["handoff"].replace("{hours}", self.c.get("hours_text", "")))], handoff=True)
        return Result(self._menu())

    @staticmethod
    def _list(body: str, button: str, items: list[dict], section: str) -> ListMenu:
        numbered = "\n".join(f"{n}. {i['title']}" for n, i in enumerate(items, 1))
        return ListMenu(body=f"{body}\n\n{numbered}", button=button,
                        options=[Option(i["id"], i["title"], i.get("description", "")) for i in items],
                        section_title=section)
